---
name: tuning-search
description: >-
  Workflow and invariants for improving, tuning, debugging, or refactoring
  shelley search (lexical FTS5 BM25, semantic embeddings, Hybrid RRF, index
  building, and search benchmarking). Use whenever changing ranking formulas,
  weights, synonyms, similarity thresholds, query embedding, index metadata, or
  benchmark_search.py, or when diagnosing why a tool ranks poorly.
---

# Tuning & Improving `shelley search`

Follow this runbook whenever modifying Shelley's search engine, index builder,
or benchmark script.

## Core Invariants

1. **Single source of truth:** Production search (`shelley/search/sqlite_source.py`,
   `shelley/search/embeddings.py`, `shelley/scripts/build_search_index.py`) owns
   all ranking formulas, frozen config dataclasses (`LexicalConfig`,
   `HybridConfig`), tie-breaking rules, and composable stages
   (`SqliteSearchIndex.search()`, `HybridSearchEngine.rank_semantic()`,
   `fuse_rrf()`). `shelley/scripts/benchmark_search.py` invokes those production
   primitives directly and derives all defaults from `HybridConfig()` /
   `LexicalConfig()`.
2. **Zero ML dependencies on the standard path:** `numpy` and `fastembed` stay
   strictly lazy-imported inside `shelley/search/embeddings.py` and
   `shelley/scripts/build_search_index.py`. Standard `shelley` installs must
   keep `<50 ms` cold lexical search and graceful lexical-only fallback.
3. **100% determinism:** Break ties consistently by `(-round(score, 6), cvmfs_id)`
   across lexical, semantic, and hybrid stages (never by SQLite `rowid` or
   unrounded float32 jitter).
4. **No double-counting popularity:** Hybrid mode runs lexical candidate
   generation with `apply_popularity=False` and applies the multiplicative
   citation/version adoption boost once at RRF fusion. Lexical-only mode applies
   its popularity boost once.
5. **Code is the single source of truth for docs:** Whenever formulas, weights,
   synonyms, thresholds, or CLI outputs change, update repo docs and docstrings
   in the same change.

---

## Step-by-Step Workflow

### 1. Capture a baseline before editing

Run the benchmark suite before touching any code so every change is measured
against a concrete baseline:

```bash
# Full Hybrid + Lexical + Semantic baseline (requires shelley[embeddings]):
uv run python -m shelley.scripts.benchmark_search --out /tmp/bench_before.json

# Lexical-only baseline (standard install):
uv run python -m shelley.scripts.benchmark_search --no-semantic --out /tmp/bench_lex_before.json
```

### 2. Diagnose misses before tweaking weights

Inspect each target's `failure_reason` in the benchmark output and fix the
actual bottleneck layer:

| `failure_reason` | Root Cause | Where to Fix |
| :--- | :--- | :--- |
| `NOT_IN_INDEX` | Container didn't match RSEC during index build | `shelley/scripts/build_search_index.py` (4-pass matching / aliases / R validation) |
| `LEX_ZERO_MATCH` | Query tokens didn't match FTS5 terms | `shelley/search/sqlite_source.py` (`normalise_query`, `_SYNONYM_GROUPS`, `STOP_WORDS`) |
| `LEX_OUTSIDE_POOL` | Matched FTS5, ranked below `CANDIDATE_POOL` | `sqlite_source.py` (BM25 weights, `coverage_exp`) or `CANDIDATE_POOL` |
| `SEM_OUTSIDE_POOL` | Cosine `< SEMANTIC_MIN_SIMILARITY` or below pool | `embeddings.py` (`query_embed`, `SEMANTIC_MIN_SIMILARITY`) or `_embedding_text()` in `build_search_index.py` |
| `BOTH_OUTSIDE_POOL` | Missed both pools | Check metadata quality (`rsec_meta.json.gz`), synonyms, and `_embedding_text()` |
| `OUTRANKED_IN_RRF` | In candidate pool(s), beaten in final top-5 | `embeddings.py` (`RRF_K`, `LEXICAL_WEIGHT`, `SEMANTIC_WEIGHT`, `CITATION_BETA`, `VERSION_GAMMA`) |

### 3. Test hypotheses via `benchmark_search.py` overrides first

Explore parameter changes without mutating production code first:

```bash
# Parameter grid sweep over RRF k, citation beta, weights, and candidate pool:
uv run python -m shelley.scripts.benchmark_search --sweep

# Single hypothesis override:
uv run python -m shelley.scripts.benchmark_search \
  --rrf-k 25 --citation-beta 0.30 --version-gamma 0.35 --min-similarity 0.45

# Inspect a single ad-hoc query:
uv run python -m shelley.scripts.benchmark_search \
  --query "align rnaseq reads" --targets "star,salmon,kallisto,bowtie2,hisat2"
```

### 4. Apply changes in production and keep benchmark in sync

Update every affected layer together:

- **Index / metadata** (`shelley/scripts/build_search_index.py`, `build_rsec_meta.py`):
  - If schema, `version_count`, matching passes, or `_embedding_text()` changed,
    rebuild `shelley/data/search_index.db` via:
    `uv run shelley-build-index --require-embeddings`
- **Lexical engine** (`shelley/search/sqlite_source.py`):
  - Keep `LexicalConfig` defaults (`bm25_weights`, `coverage_exp`,
    `citation_weight`, `version_weight`) and `_SYNONYM_GROUPS` clean and
    well-tested.
- **Hybrid engine** (`shelley/search/embeddings.py`):
  - Keep tunable parameters on `HybridConfig` (with module-constant aliases) and
    keep `rank_semantic()` + `fuse_rrf()` composable for both production and
    benchmark sweeps.
- **Benchmark parity** (`shelley/scripts/benchmark_search.py`):
  - Never re-implement SQL/BM25, vector loading, cosine scoring, or RRF math in
    `benchmark_search.py` — delegate to `SqliteSearchIndex.search()`,
    `HybridSearchEngine.rank_semantic()`, and `fuse_rrf()`.
  - If you add a new field to `LexicalConfig` or `HybridConfig`, wire it into
    `RankParams`, `to_lexical_config()` / `to_hybrid_config()`, and CLI flags.
- **CLI surface** (`shelley/services.py`, `shelley/client/discovery.py`, `shelley/utils/render.py`):
  - Keep mode reporting (`Mode: hybrid` / `Mode: lexical`), lexical fallback
    warnings, and Rich markup escaping (e.g. `shelley\[embeddings]`) intact.

### 5. Re-benchmark and check behavioral edge cases

1. Re-run the benchmark and compare **Mean Recall@5**, **Mean MRR**, **Mean NDCG@5**,
   and **Queries Passing** against `/tmp/bench_before.json`.
2. Verify all four behavioral invariants:
   - **Keyword narrowing:** multi-concept queries (`"genomics quality"`) rank
     all-concept matches above single-concept matches.
   - **Zero-match / gibberish handling:** nonsense queries
     (`"zzznonexistentgibberish"`) return `[]` (`"No Results"`) in **both**
     Hybrid and Lexical modes.
   - **Lexical-only fallback:** works without `shelley[embeddings]`, warns the
     user, and shows `Mode: lexical`.
   - **Production ↔ benchmark parity:** with default parameters,
     `HybridSearchEngine.search(q, limit=5)` and `benchmark_search` produce
     identical top-5 `cvmfs_id`s and scores.

### 6. Update tests (house style)

Read `.agents/skills/writing-tests/SKILL.md` before writing tests. Update or
extend:

- `tests/test_search_index.py` — unit tests for index building, FTS clauses,
  lexical/hybrid scoring, thresholds, tie-breaking, and `query_embed()`.
- `tests/test_search_relevance.py` — determinism, keyword narrowing, latency,
  and recall checks.
- `tests/test_benchmark_search.py` — benchmark mechanics and production parity.
- `tests/build_core/test_discovery.py` — `services.search`, `last_search_mode`,
  and CLI rendering/warnings.

### 7. Sync documentation & docstrings

Whenever ranking logic, constants, synonyms, or CLI output changes, update:

- `docs/explanation/search-design.md`
- `docs/how-to/find-and-search.md`
- `docs/reference/cli.md`
- `docs/reference/data-sources.md`
- `docs/how-to/install.md`
- Docstrings in `shelley/search/sqlite_source.py`, `shelley/search/embeddings.py`,
  and `shelley/scripts/benchmark_search.py`

### 8. Run quality gates

```bash
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv run mypy shelley
```

All four gates must pass before finishing. Leave git/jj commits to the user
unless they explicitly ask you to create or split commits (and when splitting
commits, keep each logical layer paired with its own tests).
