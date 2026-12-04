# How to find and search for tools

This guide covers the two read-only commands: `find` and `search`.

## Find a tool by name — `find`

Use `find` when you know the tool's name.

```bash
shelley find fastqc
shelley find STAR          # case-insensitive
shelley find bwa-mem2      # hyphens and underscores handled automatically
shelley find seurat        # resolves bio.tools ID to CVMFS r-seurat
shelley find singler       # resolves display name to bioconductor-singler
```

**Returns:**
- Tool description, homepage, and EDAM operations
- A table of the most recent container versions with buildable status and install state
- An install prompt with the `shelley build` command

If no exact match is found, shelley suggests close alternatives.

### List every build — `find -v`

By default `find` shows only the five most recent versions, in the order `build` uses:
the top row is what `shelley build <tool>` installs. Add `-v` (or `--verbose`) to list
every build instead, newest first and paginated:

```bash
shelley find samtools -v
shelley find bwa --verbose
```

This lists one row per build (a version may have several `--hash` builds) with its date,
whether it is installed (✓), and the full `/cvmfs/...` image path. Use it when you need
to pin an exact build for reproducibility. `-vv` is accepted and means the same as `-v`.

> **Note:** `find` is case-insensitive. `shelley find Arriba` and `shelley find arriba` return the same result.

## Search by function — `search`

Use `search` when you know what you want to do but not which tool does it.

```bash
shelley search "quality control"
shelley search "variant calling" -n 10
shelley search "genome assembly"
shelley search "adapter trimming" --limit 20
```

**Returns:** The top 5 ranked CVMFS-available tools by default (adjust with `-n N` / `--limit N`), using the installable `cvmfs_id` (e.g. `r-seurat`, `gatk4`, `bioconductor-singler`, `salmon`) so every result works directly in `shelley find <id>` and `shelley build <id>`.

### Tips for better results

`shelley search` uses coordination-weighted BM25 ranking with bioinformatics synonym expansion and Europe PMC citation tie-breaking: **adding specific keywords narrows and sharpens the top results** rather than expanding them.

| Avoid | Better |
|---|---|
| `"check if my fastq data is good"` | `"genomics quality"` |
| `"tool that finds where mutations are"` | `"variant calling"` |
| `"assembling a genome from scratch"` | `"bacterial genome assembly"` |
| `"single cell"` | `"scrnaseq clustering"` |

### Notes

- **Multi-concept queries rank higher:** tools matching all query concepts outrank tools matching only one (e.g. `"genomics quality"` ranks `multiqc` and `quast` above tools matching only `"quality"`).
- **Deterministic ranking:** identical queries always return the same tools in the same order.
- **Metadata is incomplete for some tools.** If `find` returns no description, check the tool's homepage directly or try `search` with related terms.

For the design rationale, see [docs/explanation/search-design.md](../explanation/search-design.md).
