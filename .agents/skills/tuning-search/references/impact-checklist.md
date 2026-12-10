# Search & Find Downstream Impact Checklist

Audit every category below after changing `shelley search` or `shelley find` logic. Flag an item **only** when its trigger condition applies to the code change you just made.

---

## 1. Benchmark Harness

| File | What Lives Here | Needs Updating When… |
| :--- | :--- | :--- |
| `shelley/scripts/benchmark_search.py` | `RankParams`, `LoadedCorpus`, `rank_lexical`, `rank_semantic`, `rank_hybrid`, `evaluate_query`, `classify_target_miss`, `run_sweep`, `DEFAULT_SUITE`, CLI flags | A field is added/renamed/removed on `LexicalConfig` or `HybridConfig`; candidate pooling, `min_similarity`, `apply_popularity`, or `_resolve_target` changes; a new failure mode is possible; or CLI flags/defaults change. *(Never duplicate SQL/BM25, cosine, or RRF math here — call production primitives.)* |

---

## 2. Index Builders & Corpus Inspection Scripts

| File | What Lives Here | Needs Updating When… |
| :--- | :--- | :--- |
| `shelley/scripts/build_search_index.py` | SQLite schema (`index_meta`, `tools`, `tools_fts`), `_group_cvmfs_entries` (`version_count`), 4-pass CVMFS↔RSEC matching (`CANONICAL_CVMFS_ALIASES`, `LEGACY_SUPERSEDED`, `_is_valid_r_match`), `_embedding_text`, `_compute_embeddings` | New columns or FTS5 fields/tokenizers are needed; `version_count` rules change; container↔bio.tools matching aliases/heuristics change; or the embedded text template / embedding model changes. |
| `shelley/scripts/build_rsec_meta.py` | Upstream `*.biotools.json` parser (`citation_count`, `language`, `tool_type`, `collection_id`, EDAM fields) and `ASSESSED_FIELDS` | Search or index matching needs a new or differently parsed RSEC bio.tools field. |
| `shelley/scripts/build_galaxy_cache.py` | CVMFS `/all` scanner and `tool_names` list builder | Container discovery, tag splitting, or `tool_names` filtering changes. |
| `shelley/scripts/assess_coverage.py` | `RSEC_FIELDS` and `report_index()` (`index_meta` printer) | Columns in `rsec_meta.json.gz` or keys in `search_index.db`'s `index_meta` table change. |
| `shelley/scripts/assess_regression_tools.py` | 15-tool regression matrix cross-check against RSEC/Toolfinder | RSEC lookup/normalisation rules or the canonical regression tool set changes. |

---

## 3. Bundled Data Artifacts

| Artifact | How It Is Rebuilt | Needs Rebuilding When… |
| :--- | :--- | :--- |
| `shelley/data/search_index.db` | `uv run --extra embeddings shelley-build-index --require-embeddings` (or `uv run shelley-build-index` without vectors) | Anything in `build_search_index.py` changes (schema, FTS5 columns/tokenizer, 4-pass matching, `version_count`, `_embedding_text`, `EMBEDDING_MODEL`), or either `.json.gz` upstream artifact was regenerated. |
| `shelley/data/rsec_meta.json.gz` | `uv run shelley-build-rsec` (requires network) | `build_rsec_meta.py` parsing logic or schema changes. |
| `shelley/data/galaxy_singularity_cache.json.gz` | `uv run shelley-build-galaxy` (requires CVMFS mount) | `build_galaxy_cache.py` schema or `tool_names` filtering changes. |

---

## 4. Services, CLI, REPL & Shared Helpers

| File | What Lives Here | Needs Updating When… |
| :--- | :--- | :--- |
| `shelley/services.py` | `get_default_search_index()`, `last_search_mode()`, `search()`, `find()`, `_meta_from_hit()` | `SearchHit` fields, `search()` / `find()` signatures or return shapes, custom-catalogue filtering, alias/prefix resolution, or fallback/suggestion logic changes. |
| `shelley/client/discovery.py` | `run_search()`, `run_find()`, `_render_find()` | Search flags, mode/warning messages, `"No Results"` / `"Corpus Not Found"` panels, or `find` metadata/version/install panels change. *(Remember to escape Rich brackets like `shelley\[embeddings]`.)* |
| `shelley/commands/interactive.py` | Interactive REPL loop dispatching `find` and `search` | Input splitting, REPL command flags, or shared session behaviour changes. |
| `shelley/galaxy/catalogue.py` & `shelley/tags.py` | `GalaxyCatalogue` (`builds`, `tool_ids`, `resolve`, `installed`) and `Tag` (`version`, `is_release`, ordering) | Version extraction, `is_release` rules, hyphen/underscore lookup variants, or `tool_names` loading changes. |
| `shelley/results.py` | `FindResult`, `ToolMeta`, `VersionRow` | `find` needs to expose additional metadata or result fields to the CLI. |
| `shelley/utils/args.py` & `shelley/utils/commands.py` | `parse_limit()`, `parse_verbose()`, `CORE_COMMANDS` help table | CLI flags or default result limits (`default=5`) change on `search` or `find` (`parse_*` must raise `ValueError`, never `SystemExit`, so `shelley interactive` doesn't crash). |
| `shelley/utils/render.py` | `render_tool_table()`, `print_find_hint()`, `paginate()` | Result table columns, truncation, pagination size, or footer hints (`Source` / `Mode`) change. |
| `shelley/utils/constants.py` | `STOP_WORDS` | Query stopword filtering changes (shared by `SqliteSearchIndex` and legacy `MetadataSource`). |
| `shelley/search/base.py` & `shelley/search/rsec.py` | Legacy `MetadataSource` / `RsecSource` kept for test injection | `services.search` / `services.find` custom-source contract or production-engine notes change. |

---

## 5. Test Suite (Read `.agents/skills/writing-tests/SKILL.md` Before Editing)

| File | Coverage Area | Needs Updating When… |
| :--- | :--- | :--- |
| `tests/test_search_index.py` | Index builder, 4-pass matching, `normalise_query`, `build_fts_clauses`, `LexicalConfig`, `HybridConfig`, `SqliteSearchIndex`, `HybridSearchEngine`, `rank_semantic`, `fuse_rrf`, model cache resolution | Any lexical, semantic, RRF, synonym, config, cache, or index-build rule changes. |
| `tests/test_search_relevance.py` | Determinism, keyword narrowing, `<50 ms` lexical latency, lexical & bundled hybrid recall | Ranking formulas, weights, synonyms, or thresholds change top-5 recall or ordering on benchmark queries. |
| `tests/test_benchmark_search.py` | `RankParams` ↔ `HybridConfig`/`LexicalConfig` parity, `evaluate_query`, `classify_target_miss`, `run_sweep`, spec loading, CLI flags | `LexicalConfig`, `HybridConfig`, or `benchmark_search.py` changes. |
| `tests/build_core/test_discovery.py` & `test_discovery_render.py` | `services.search`, `services.find`, `parse_limit`, `run_search` / `run_find` output, warnings, and panels | `services.py`, `discovery.py`, `args.py`, or `render.py` changes, or bidirectional `find` / suggestion behaviour changes. |
| `tests/build_core/test_galaxy_catalogue.py`, `test_tags.py`, `conftest.py` | `GalaxyCatalogue`, `Tag.is_release` / `Tag.version`, `galaxy_snapshot` fixture | Tag parsing, `is_release`, or `galaxy_singularity_cache` schema changes. |
| `tests/test_build_rsec_meta.py` | RSEC `*.biotools.json` field parsers | `build_rsec_meta.py` changes. |
| `tests/test_interactive.py` | REPL command parsing and dispatch | `interactive.py` or command argument handling changes. |

---

## 6. Documentation & Docstrings (Code Is the Single Source of Truth)

| File | What to Check | Needs Updating When… |
| :--- | :--- | :--- |
| `docs/how-to/benchmark-and-tune-search.md` | Pipeline diagram, formulas, synonym list, worked examples, **Summary of Tunable Defaults** table, `Diagnosis` table, **Complete CLI Flag Reference** | Any search formula, default weight/threshold/pool, synonym group, or `benchmark_search.py` flag/output changes. |
| `docs/explanation/search-design.md` | Architectural rationale, 4-pass matching rules, lexical & hybrid formulas, config/stage primitives | Matching passes, FTS5 setup, synonyms, formulas, defaults, or engine architecture changes. |
| `docs/how-to/find-and-search.md` | User-facing `find` and `search` examples, mode behaviour, query tips | User-visible `find` lookup rules, `search` flags/defaults, mode warnings, or query guidance changes. |
| `docs/reference/cli.md` | Formal CLI reference for `find`, `search`, and `interactive` | Flags, defaults (`-n 5`), lookup resolution rules, or output descriptions change. |
| `docs/reference/data-sources.md` | Schemas for `rsec_meta.json.gz`, `galaxy_singularity_cache.json.gz`, and `search_index.db` | Fields/tables in any of the three data artifacts change, or regression-tool notes (e.g. `seurat` → `r-seurat`) change. |
| `docs/how-to/maintain-corpus.md` | Commands for `shelley-build-rsec`, `shelley-build-galaxy`, `shelley-build-index`, `assess_coverage.py` | Builder CLI flags or rebuild procedures change. |
| `docs/how-to/install.md` | Standard `shelley` vs `shelley[embeddings]` installation instructions | Optional `embeddings` dependencies, model caching paths, or default search tier changes. |
| `docs/tutorials/getting-started.md` & `README.md` | Introductory `find` / `search` examples and descriptions | High-level CLI invocation, default top-5 behaviour, or mode behaviour changes. |
| Module docstrings | `shelley/search/{sqlite_source,embeddings,base,rsec}.py` and `shelley/scripts/*.py` | Class roles, default engines, or script flags change. |

---

## 7. Packaging & CI Workflows

| File | What Lives Here | Needs Updating When… |
| :--- | :--- | :--- |
| `pyproject.toml` | Core `dependencies`, `[project.optional-dependencies] embeddings`, `[project.scripts]`, `[[tool.mypy.overrides]]` | Dependencies, console scripts (`shelley-build-*`), or optional third-party imports change. |
| `.github/workflows/refresh-data.yml` & `.github/scripts/compare_data.py` | Scheduled regeneration of `rsec_meta.json.gz`, `galaxy_singularity_cache.json.gz`, and `search_index.db` | Builder CLI flags, artifact paths, or SQLite entry-counting queries change. |
| `.github/workflows/ci.yml` | Lint + test matrix (`uv sync --extra dev` **without** `embeddings`) | Remember: all default unit tests must pass offline without `numpy` or `fastembed` installed (skip or mock live ONNX tests cleanly). |
