# Search design

Why search is designed the way it is. For field schemas and coverage numbers, see [docs/reference/data-sources.md](../reference/data-sources.md).

## Pre-built SQLite FTS5 index (`search_index.db`)

`shelley search` and `shelley find` read from a pre-built, read-only SQLite database (`shelley/data/search_index.db`) constructed locally by `shelley-build-index` from `rsec_meta.json.gz` and `galaxy_singularity_cache.json.gz`:

- **Zero runtime JSON decompression for search**: queries open `search_index.db` with `mode=ro` using stdlib `sqlite3` (`<20 ms` cold CLI queries).
- **CVMFS-only results**: every indexed row corresponds to a tagged container in `galaxy_singularity_cache.json.gz`, so every `cvmfs_id` returned by `shelley search` can be passed directly to `shelley find <id>` and `shelley build <id>`.

## 4-pass CVMFS ↔ RSEC matching

`build_search_index.py` joins CVMFS containers to bio.tools entries in strict priority order:

1. **Pass 0 — Curated major-version aliases**: maps `gatk` → `gatk4` and `macs` → `macs3` while excluding superseded legacy containers (`gatk` 3.8).
2. **Pass A1 — Exact lowercase ID match**: preserves distinct `-` vs `_` containers (`t_coffee` vs `t-coffee`).
3. **Pass A2 — Separator-normalised ID match**: matches remaining hyphen/underscore variants (`integron_finder` ↔ `integron-finder`).
4. **Pass B — Validated BioConda prefix strip**: handles `bioconductor-*`, `r-*`, `perl-bio-*`, and `perl-bioperl` only. `r-*` matches are validated against RSEC `tool_type`, `language`, and `collection_id` (plus homepage/description heuristics when both are empty) to block false positives from web portals (`r-eggnog`), Perl tools (`r-gdtools`), or generic packages (`r-car`).

## Why `edam-inputs` and `edam-outputs` are excluded from FTS5

`edam-inputs` and `edam-outputs` are stored in `tools` for display in `shelley find`, but excluded from `tools_fts` because their coverage across RSEC is sparse (~10–12%).

## Query sanitization, synonyms & coordination-weighted BM25

`SqliteSearchIndex` (`shelley/search/sqlite_source.py`) processes queries in three steps:

1. **Normalise & strip stopwords**: lowercases, strips non-word punctuation (preserving hyphens), removes `STOP_WORDS`, and falls back to raw tokens if every token was a stopword.
2. **Syntax-safe FTS5 clauses & synonym OR-groups**: double-quotes every literal term/phrase so special characters (`rna-seq`, `c++`, `NOT`, `NEAR`) never trigger FTS5 syntax errors, while preserving Porter stemming (`tokenize='porter unicode61'`). Common bioinformatics forms (`rnaseq`/`rna-seq`, `scrnaseq`, `single-cell`, `bacterial`/`bacteria`, `call`/`calling`/`caller`, `phylogenetics`/`phylogeny`, `annotate`/`annotation`) expand to compact OR-groups.
3. **Coordination-weighted BM25 + citation tie-breaking**: counts how many query clauses $m(d)$ out of $M$ matched each tool, computes weighted BM25 over `(name, cvmfs_id, edam_operations, edam_topics, description)`, and scores:

   $$\text{score}(d) = \left(\frac{m(d)}{M}\right)^{1.6} \cdot \left(\text{bm25\_norm}(d) + 0.07 \cdot \log_{10}(1 + \text{citation\_count}(d))\right)$$

   Results are sorted deterministically by `(-round(score, 6), cvmfs_id)` and truncated to top `5` by default (`-n N` / `--limit N`).
