---
name: tuning-search
description: >-
  Workflow, invariants, and downstream impact checklist for modifying, tuning,
  debugging, or refactoring shelley search and shelley find (lexical FTS5 BM25,
  semantic embeddings, Hybrid RRF, tool lookup/suggestions, index building, and
  benchmark_search.py). Use whenever changing ranking formulas, weights,
  synonyms, stopwords, similarity thresholds, query embedding, find resolution,
  or index metadata, or when diagnosing why a tool ranks or resolves poorly.
---

# Tuning & Modifying `shelley search` and `shelley find`

Follow this 4-phase procedure whenever changing Shelley's `search` or `find`
logic.

## Core Invariants

1. **Single source of truth:** Production modules (`shelley/search/sqlite_source.py`,
   `shelley/search/embeddings.py`, `shelley/scripts/build_search_index.py`,
   `shelley/services.py`) own all ranking formulas, frozen config dataclasses
   (`LexicalConfig`, `HybridConfig`), lookup rules, and composable stages
   (`SqliteSearchIndex.search()`, `HybridSearchEngine.rank_semantic()`,
   `fuse_rrf()`). `shelley/scripts/benchmark_search.py` invokes those production
   primitives directly — never duplicate ranking math in the benchmark script.
2. **Zero ML dependencies on the standard path:** Keep `numpy` and `fastembed`
   strictly lazy-imported. Standard `shelley` installs (and default CI in
   `.github/workflows/ci.yml`) run without `shelley[embeddings]` and must keep
   `<50 ms` lexical search and clean fallback.
3. **100% determinism:** Break ties consistently by `(-round(score, 6), cvmfs_id)`
   across lexical, semantic, and hybrid stages (never by SQLite `rowid` or
   unrounded float32 jitter).
4. **No double-counting popularity:** Hybrid mode runs lexical candidate
   generation with `apply_popularity=False` and applies the multiplicative
   citation/version adoption boost once in `fuse_rrf()`. Lexical-only mode
   applies its additive popularity boost once.

---

## Workflow

### Phase 1 — Diagnose & Implement the Search / Find Code Change

1. **If tuning ranking quality**, capture a baseline before editing (and check
   each missed target's `failure_reason` rather than guessing weights):
   ```bash
   # Full Hybrid + Lexical + Semantic baseline (when shelley[embeddings] is installed):
   uv run python -m shelley.scripts.benchmark_search --out /tmp/bench_before.json

   # Lexical-only baseline:
   uv run python -m shelley.scripts.benchmark_search --no-semantic --out /tmp/bench_lex_before.json
   ```

   | `failure_reason` | Bottleneck Layer | Primary File |
   | :--- | :--- | :--- |
   | `NOT_IN_INDEX` | Container ↔ RSEC matching / missing metadata | `shelley/scripts/build_search_index.py` |
   | `LEX_ZERO_MATCH` | Query normalisation / synonyms / stopwords | `shelley/search/sqlite_source.py` |
   | `LEX_OUTSIDE_POOL` | BM25 column weights / `coverage_exp` / pool size | `shelley/search/sqlite_source.py` |
   | `SEM_OUTSIDE_POOL` | `query_embed()` / `min_similarity` / `_embedding_text()` | `shelley/search/embeddings.py` / `build_search_index.py` |
   | `BOTH_OUTSIDE_POOL` | Sparse upstream RSEC metadata or terminology mismatch | `rsec_meta.json.gz` / synonyms / `_embedding_text()` |
   | `OUTRANKED_IN_RRF` | RRF `rrf_k`, modality weights, or adoption boost weights | `shelley/search/embeddings.py` |

   *(Tip: test parameter hypotheses via `benchmark_search.py --sweep` or CLI
   overrides before changing `LexicalConfig` / `HybridConfig` defaults.)*

2. **Implement the requested change** in the primary production search/find code
   (`shelley/search/sqlite_source.py`, `shelley/search/embeddings.py`,
   `shelley/services.py`, `shelley/galaxy/catalogue.py`, or
   `shelley/scripts/build_search_index.py`).

---

### Phase 2 — Audit Downstream Impact

Immediately after editing the core search/find code, read
[impact-checklist.md](./references/impact-checklist.md) and check all **7
downstream categories** against your change:

1. **Benchmark Harness** (`shelley/scripts/benchmark_search.py`)
2. **Index Builders & Inspection Scripts** (`build_search_index.py`, `build_rsec_meta.py`, `build_galaxy_cache.py`, `assess_coverage.py`, `assess_regression_tools.py`)
3. **Bundled Data Artifacts** (`shelley/data/search_index.db`, `rsec_meta.json.gz`, `galaxy_singularity_cache.json.gz`)
4. **Services, CLI, Interactive REPL & Shared Helpers** (`services.py`, `client/discovery.py`, `commands/interactive.py`, `galaxy/catalogue.py`, `tags.py`, `results.py`, `utils/{args,commands,constants,render}.py`, `search/{base,rsec}.py`)
5. **Test Suite** (`tests/test_search_index.py`, `tests/test_search_relevance.py`, `tests/test_benchmark_search.py`, `tests/test_build_rsec_meta.py`, `tests/build_core/test_discovery*.py`, `tests/build_core/test_galaxy_catalogue.py`, `tests/build_core/test_tags.py`, `tests/test_interactive.py`)
6. **Documentation & Docstrings** (`docs/how-to/benchmark-and-tune-search.md`, `docs/explanation/search-design.md`, `docs/how-to/find-and-search.md`, `docs/reference/cli.md`, `docs/reference/data-sources.md`, `docs/how-to/maintain-corpus.md`, `docs/how-to/install.md`, `docs/tutorials/getting-started.md`, `README.md`, and module docstrings)
7. **Packaging & CI Workflows** (`pyproject.toml`, `.github/workflows/refresh-data.yml`, `.github/scripts/compare_data.py`, `.github/workflows/ci.yml`)

---

### Phase 3 — Report Affected Items & Ask the User Before Proceeding

- If **any** downstream item in Phase 2 needs updating (and the user did not
  already explicitly request those downstream updates in their prompt):
  1. **Do not modify the downstream files yet.**
  2. Present a concise summary of **(a)** the core search/find code change you
     made and **(b)** the specific downstream files/artifacts that now need
     updating (and why), noting that unaffected categories require no changes.
  3. **Ask the user** whether they want you to implement those downstream
     updates (use `ask_question` when letting them choose among multiple
     independent groups such as *Benchmark*, *Rebuild DB*, *Tests*, and *Docs*,
     or ask directly in plain text when it is a single yes/no).
- If **nothing** downstream is affected, state that you checked the impact list
  and no downstream updates are required, then proceed directly to verification.

---

### Phase 4 — Apply Approved Downstream Updates & Verify

Once the user confirms which downstream updates to apply:

1. **Before writing or editing any test**, read
   `.agents/skills/writing-tests/SKILL.md` (flat `@pytest.mark.parametrize`
   functions, `sh_*` module aliases, literal `got`/`expect`, paired
   positive/negative tests, offline-safe without `shelley[embeddings]`).
2. **Apply the approved updates** across benchmark, builders/DB, CLI, tests,
   docs, and CI.
3. **Verify behavioral invariants** when ranking changed:
   - Re-run `benchmark_search.py` and compare Mean Recall@5, MRR, NDCG@5, and
     Passing Queries against `/tmp/bench_before.json`.
   - Confirm keyword narrowing (`"genomics quality"`), gibberish `"No Results"`
     (`"zzznonexistentgibberish"` → `[]` in both Hybrid and Lexical modes),
     lexical-only fallback warning (`Mode: lexical`), and production ↔ benchmark
     parity.
4. **Run quality gates:**
   ```bash
   uv run pytest -q
   uv run ruff check .
   uv run ruff format --check .
   uv run mypy shelley
   ```
   Leave `git` / `jj` commits to the user unless explicitly asked.
