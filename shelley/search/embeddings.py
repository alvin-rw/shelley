"""Optional hybrid semantic + lexical search (``shelley[embeddings]``).

All ``numpy`` and ``fastembed`` imports are strictly lazy so standard ``shelley``
commands incur zero import-time overhead and zero ML dependency requirements.
"""

from __future__ import annotations

import importlib.util
import logging
import math
import os
import struct
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from shelley.search.sqlite_source import (
    _SELECT_COLUMNS,
    SearchHit,
    SqliteSearchIndex,
    _row_to_hit,
)

log = logging.getLogger(__name__)

EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
EMBEDDING_DIM = 384
SYSTEM_MODEL_CACHE_DIR = Path("/opt/uv/shelley-models")

RRF_K = 25
LEXICAL_WEIGHT = 1.0
SEMANTIC_WEIGHT = 1.0
CITATION_BETA = 0.30
VERSION_GAMMA = 0.35
CANDIDATE_POOL = 250
SEMANTIC_MIN_SIMILARITY = 0.45


def embeddings_available() -> bool:
    """Return True if optional ``numpy`` and ``fastembed`` packages are installed."""
    return (
        importlib.util.find_spec("numpy") is not None
        and importlib.util.find_spec("fastembed") is not None
    )


def _has_onnx_weights(directory: Path) -> bool:
    return directory.is_dir() and any(directory.rglob("*.onnx"))


def resolve_model_cache(system_dir: Path | None = None) -> tuple[Path, bool]:
    """Resolve ``(cache_dir, local_files_only)`` without touching ``/tmp``.

    Resolution order:
    1. ``SHELLEY_MODEL_CACHE_DIR`` env var (if set and non-empty).
    2. ``/opt/uv/shelley-models`` (used with ``local_files_only=True`` only when
       ``.onnx`` weights are already present).
    3. ``~/.cache/shelley/fastembed`` with ``local_files_only=False``.
    """
    env_dir = os.environ.get("SHELLEY_MODEL_CACHE_DIR", "").strip()
    if env_dir:
        path = Path(env_dir)
        return path, _has_onnx_weights(path)

    sys_dir = system_dir if system_dir is not None else SYSTEM_MODEL_CACHE_DIR
    if _has_onnx_weights(sys_dir):
        return sys_dir, True

    user_dir = Path.home() / ".cache" / "shelley" / "fastembed"
    return user_dir, _has_onnx_weights(user_dir)


def warm_models(cache_dir: Path | None = None) -> Path:
    """Pre-download ONNX model weights into ``cache_dir`` with world-readable perms."""
    if not embeddings_available():
        raise RuntimeError(
            "Optional semantic search dependencies are not installed. "
            'Install with: uv tool install "shelley[embeddings] @ '
            'git+https://github.com/Sydney-Informatics-Hub/shelley"'
        )

    from fastembed import TextEmbedding

    target = cache_dir if cache_dir is not None else resolve_model_cache()[0]
    target.mkdir(parents=True, exist_ok=True)
    model = TextEmbedding(
        EMBEDDING_MODEL,
        cache_dir=str(target),
        local_files_only=False,
        threads=2,
    )
    list(model.embed(["warmup"]))

    for root, dirs, files in os.walk(target):
        try:
            os.chmod(root, 0o755)
        except OSError:
            pass
        for d in dirs:
            try:
                os.chmod(Path(root) / d, 0o755)
            except OSError:
                pass
        for f in files:
            try:
                os.chmod(Path(root) / f, 0o644)
            except OSError:
                pass
    return target


def _normalise_vector(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm <= 0.0:
        return vec
    return [x / norm for x in vec]


def _unpack_float16_blob(blob: bytes) -> list[float]:
    dim = len(blob) // 2
    return list(struct.unpack(f"<{dim}e", blob))


class HybridSearchEngine:
    """Hybrid RRF (BM25 + cosine similarity + citation/version adoption boost) with lexical fallback."""

    def __init__(
        self,
        lexical: SqliteSearchIndex | None = None,
        *,
        db_path: Path | None = None,
        embed_fn: Callable[[str], list[float]] | None = None,
        lexical_weight: float = LEXICAL_WEIGHT,
        semantic_weight: float = SEMANTIC_WEIGHT,
        min_similarity: float = SEMANTIC_MIN_SIMILARITY,
    ) -> None:
        self.lexical = (
            lexical if lexical is not None else SqliteSearchIndex(db_path=db_path)
        )
        self._embed_fn = embed_fn
        self.lexical_weight = lexical_weight
        self.semantic_weight = semantic_weight
        self.min_similarity = min_similarity
        self._model: Any = None
        self._vectors_loaded = False
        self._rowids: list[int] = []
        self._cvmfs_ids: list[str] = []
        self._matrix: Any = None
        self._vectors_py: list[list[float]] = []
        self.last_mode: str = "lexical"

    @property
    def db_path(self) -> Path:
        """Path to the underlying SQLite search index."""
        return self.lexical.db_path

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        self.lexical.close()

    def lookup_tool(self, name: str) -> SearchHit | None:
        """Delegate exact/variant tool lookup to the SQLite index."""
        return self.lexical.lookup_tool(name)

    def suggest(
        self, name: str, limit: int = 8, cutoff: float = 0.6
    ) -> tuple[tuple[str, str], ...]:
        """Delegate close-match suggestions to the SQLite index."""
        return self.lexical.suggest(name, limit=limit, cutoff=cutoff)

    def _load_vectors(self) -> bool:
        if self._vectors_loaded:
            return bool(self._rowids)

        self._vectors_loaded = True
        conn = self.lexical._connect()
        rows = conn.execute(
            "SELECT rowid, cvmfs_id, embedding FROM tools "
            "WHERE embedding IS NOT NULL ORDER BY rowid"
        ).fetchall()
        if not rows:
            return False

        self._rowids = [int(r["rowid"]) for r in rows]
        self._cvmfs_ids = [str(r["cvmfs_id"]) for r in rows]
        if importlib.util.find_spec("numpy") is not None:
            import numpy as np

            blobs = [bytes(r["embedding"]) for r in rows]
            dim = len(blobs[0]) // 2
            mat = np.frombuffer(b"".join(blobs), dtype=np.float16).reshape(
                len(blobs), dim
            )
            self._matrix = mat.astype(np.float32)
        else:
            self._vectors_py = [
                _unpack_float16_blob(bytes(r["embedding"])) for r in rows
            ]
        return True

    def _embed_query(self, raw_query: str) -> list[float]:
        if self._embed_fn is not None:
            return _normalise_vector([float(x) for x in self._embed_fn(raw_query)])

        if self._model is None:
            from fastembed import TextEmbedding

            cache_dir, local_files_only = resolve_model_cache()
            self._model = TextEmbedding(
                EMBEDDING_MODEL,
                cache_dir=str(cache_dir),
                local_files_only=local_files_only,
                threads=2,
            )

        if hasattr(self._model, "query_embed"):
            vec = next(iter(self._model.query_embed([raw_query])))
        else:
            vec = next(iter(self._model.embed([raw_query])))
        return _normalise_vector([float(x) for x in vec])

    def _semantic_candidates(self, query_vec: list[float]) -> list[tuple[int, float]]:
        if self._matrix is not None:
            import numpy as np

            q = np.asarray(query_vec, dtype=np.float32)
            sims = self._matrix @ q
            scored = [
                (self._rowids[i], self._cvmfs_ids[i], float(sims[i]))
                for i in range(len(self._rowids))
                if float(sims[i]) >= self.min_similarity
            ]
        else:
            scored = []
            for rowid, cvmfs_id, vec in zip(
                self._rowids, self._cvmfs_ids, self._vectors_py, strict=True
            ):
                sim = sum(a * b for a, b in zip(vec, query_vec, strict=True))
                if sim >= self.min_similarity:
                    scored.append((rowid, cvmfs_id, sim))

        scored.sort(key=lambda item: (-round(item[2], 6), item[1]))
        return [(rowid, sim) for rowid, _, sim in scored[:CANDIDATE_POOL]]

    def _fetch_hits_by_rowid(self, rowids: list[int]) -> dict[int, SearchHit]:
        if not rowids:
            return {}
        conn = self.lexical._connect()
        placeholders = ",".join("?" for _ in rowids)
        rows = conn.execute(
            f"SELECT {_SELECT_COLUMNS} FROM tools t WHERE t.rowid IN ({placeholders})",
            rowids,
        ).fetchall()
        return {int(r["rowid"]): _row_to_hit(r) for r in rows}

    def search(self, query: str, limit: int | None = 5) -> list[SearchHit]:
        """Run hybrid RRF search, falling back to lexical mode when unavailable."""
        raw_query = query.strip()
        if not raw_query:
            self.last_mode = "lexical"
            return []

        if self._embed_fn is None and not embeddings_available():
            self.last_mode = "lexical"
            return self.lexical.search(query, limit=limit)

        if not self._load_vectors():
            self.last_mode = "lexical"
            return self.lexical.search(query, limit=limit)

        try:
            query_vec = self._embed_query(raw_query)
        except Exception as exc:
            log.warning(
                "Semantic query embedding failed (%s); falling back to lexical.", exc
            )
            self.last_mode = "lexical"
            return self.lexical.search(query, limit=limit)

        lexical_hits = self.lexical.search(
            query, limit=CANDIDATE_POOL, apply_popularity=False
        )
        bm25_ranks: dict[int, int] = {
            hit.rowid: rank for rank, hit in enumerate(lexical_hits, start=1)
        }
        hits_by_rowid: dict[int, SearchHit] = {hit.rowid: hit for hit in lexical_hits}

        semantic_ranked = self._semantic_candidates(query_vec)
        vec_ranks: dict[int, int] = {
            rowid: rank for rank, (rowid, _) in enumerate(semantic_ranked, start=1)
        }

        missing_rowids = [rowid for rowid in vec_ranks if rowid not in hits_by_rowid]
        if missing_rowids:
            hits_by_rowid.update(self._fetch_hits_by_rowid(missing_rowids))

        fused: list[SearchHit] = []
        for rowid, hit in hits_by_rowid.items():
            r_bm25 = bm25_ranks.get(rowid)
            r_vec = vec_ranks.get(rowid)
            base_rrf = (
                self.lexical_weight / (RRF_K + r_bm25) if r_bm25 is not None else 0.0
            ) + (
                self.semantic_weight / (RRF_K + r_vec) if r_vec is not None else 0.0
            )
            citations = max(0, hit.citation_count)
            versions = max(0, hit.version_count)
            adoption_boost = (
                1.0
                + CITATION_BETA * math.log10(1 + citations)
                + VERSION_GAMMA * math.log10(1 + versions)
            )
            score = base_rrf * adoption_boost
            fused.append(replace(hit, score=score))

        fused.sort(key=lambda h: (-round(h.score, 6), h.cvmfs_id))
        self.last_mode = "hybrid"
        return fused[:limit] if limit is not None else fused
