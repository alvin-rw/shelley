"""Tests for shelley.scripts.build_search_index (schema, 4-pass matching, CLI)."""

import gzip
import json
import sqlite3
import sys
from pathlib import Path

import pytest

from shelley.scripts import build_search_index as sh_build_index

RSEC_ENTRIES = [
    {
        "id": "gatk",
        "name": "GATK",
        "biotools_id": "GATK",
        "description": "Genome Analysis Toolkit",
        "homepage": "https://gatk.broadinstitute.org",
        "license": "BSD-3-Clause",
        "edam-operations": ["Variant calling"],
        "edam-topics": ["Genomics"],
        "edam-inputs": ["BAM"],
        "edam-outputs": ["VCF"],
        "citation_count": 15000,
        "language": ["Java"],
        "tool_type": ["Command-line tool"],
        "collection_id": [],
    },
    {
        "id": "salmon",
        "name": "Salmon",
        "biotools_id": "salmon",
        "description": "Transcript quantification from RNA-seq",
        "homepage": "https://combine-lab.github.io/salmon",
        "license": "GPL-3.0",
        "edam-operations": ["RNA-Seq quantification", "Gene expression analysis"],
        "edam-topics": ["RNA-Seq", "Transcriptomics"],
        "edam-inputs": ["FASTQ"],
        "edam-outputs": ["TSV"],
        "citation_count": 6039,
        "language": ["C++"],
        "tool_type": ["Command-line tool"],
        "collection_id": ["Galaxy"],
    },
    {
        "id": "t_coffee",
        "name": "T-Coffee (underscore)",
        "biotools_id": "t_coffee",
        "description": "Multiple sequence alignment",
        "homepage": "http://tcoffee.org",
        "license": "GPL-2.0",
        "edam-operations": ["Multiple sequence alignment"],
        "edam-topics": ["Sequence analysis"],
        "edam-inputs": [],
        "edam-outputs": [],
        "citation_count": 100,
        "language": ["C"],
        "tool_type": ["Command-line tool"],
        "collection_id": [],
    },
    {
        "id": "t-coffee",
        "name": "T-Coffee (hyphen)",
        "biotools_id": "t-coffee",
        "description": "Multiple sequence alignment",
        "homepage": "http://tcoffee.org",
        "license": "GPL-2.0",
        "edam-operations": ["Multiple sequence alignment"],
        "edam-topics": ["Sequence analysis"],
        "edam-inputs": [],
        "edam-outputs": [],
        "citation_count": 200,
        "language": ["C"],
        "tool_type": ["Command-line tool"],
        "collection_id": [],
    },
    {
        "id": "integron-finder",
        "name": "Integron Finder",
        "biotools_id": "integron-finder",
        "description": "Find integrons in bacterial genomes",
        "homepage": "https://github.com/gem-pasteur/Integron_Finder",
        "license": "GPL-3.0",
        "edam-operations": ["Gene prediction"],
        "edam-topics": ["Microbiology"],
        "edam-inputs": [],
        "edam-outputs": [],
        "citation_count": 500,
        "language": ["Python"],
        "tool_type": ["Command-line tool"],
        "collection_id": [],
    },
    {
        "id": "seurat",
        "name": "Seurat",
        "biotools_id": "seurat",
        "description": "Single-cell RNA-seq analysis",
        "homepage": "https://satijalab.org/seurat/",
        "license": "MIT",
        "edam-operations": ["Clustering"],
        "edam-topics": ["Transcriptomics"],
        "edam-inputs": [],
        "edam-outputs": [],
        "citation_count": 9000,
        "language": ["R"],
        "tool_type": ["Library"],
        "collection_id": ["CRAN"],
    },
    {
        "id": "singler",
        "name": "SingleR",
        "biotools_id": "singler",
        "description": "Reference-based single-cell RNA-seq annotation",
        "homepage": "https://bioconductor.org/packages/SingleR",
        "license": "GPL-3.0",
        "edam-operations": ["Cell type annotation"],
        "edam-topics": ["Transcriptomics"],
        "edam-inputs": [],
        "edam-outputs": [],
        "citation_count": 2500,
        "language": ["R"],
        "tool_type": ["Library"],
        "collection_id": ["BioConductor"],
    },
    {
        "id": "bioperl",
        "name": "BioPerl",
        "biotools_id": "bioperl",
        "description": "Perl tools for bioinformatics",
        "homepage": "https://bioperl.org",
        "license": "Perl",
        "edam-operations": ["Sequence analysis"],
        "edam-topics": ["Bioinformatics"],
        "edam-inputs": [],
        "edam-outputs": [],
        "citation_count": 1200,
        "language": ["Perl"],
        "tool_type": ["Library"],
        "collection_id": [],
    },
    {
        "id": "eggnog",
        "name": "eggNOG",
        "biotools_id": "eggnog",
        "description": "Orthologous groups database",
        "homepage": "http://eggnogdb.embl.de",
        "license": "",
        "edam-operations": [],
        "edam-topics": [],
        "edam-inputs": [],
        "edam-outputs": [],
        "citation_count": 4000,
        "language": [],
        "tool_type": ["Database portal"],
        "collection_id": [],
    },
    {
        "id": "gdtools",
        "name": "gdtools",
        "biotools_id": "gdtools",
        "description": "Genome diff utilities",
        "homepage": "https://example.org/gdtools",
        "license": "",
        "edam-operations": [],
        "edam-topics": [],
        "edam-inputs": [],
        "edam-outputs": [],
        "citation_count": 50,
        "language": ["Perl"],
        "tool_type": ["Command-line tool"],
        "collection_id": [],
    },
    {
        "id": "car",
        "name": "CAR",
        "biotools_id": "car",
        "description": "Some short-named tool",
        "homepage": "https://example.org/car",
        "license": "",
        "edam-operations": [],
        "edam-topics": [],
        "edam-inputs": [],
        "edam-outputs": [],
        "citation_count": 10,
        "language": [],
        "tool_type": [],
        "collection_id": [],
    },
    {
        "id": "cgi",
        "name": "CGI",
        "biotools_id": "cgi",
        "description": "Cancer Genome Interpreter",
        "homepage": "https://www.cancergenomeinterpreter.org",
        "license": "",
        "edam-operations": [],
        "edam-topics": [],
        "edam-inputs": [],
        "edam-outputs": [],
        "citation_count": 300,
        "language": [],
        "tool_type": ["Web application"],
        "collection_id": [],
    },
]

GALAXY_ENTRIES = [
    {"tool_name": "gatk", "tag": "3.8--0", "mtime": 10.0},
    {"tool_name": "gatk4", "tag": "4.5.0.0--0", "mtime": 20.0},
    {"tool_name": "salmon", "tag": "1.10.0--0", "mtime": 10.0},
    {"tool_name": "salmon", "tag": "1.10.0--1", "mtime": 15.0},
    {"tool_name": "salmon", "tag": "1.10.2--0", "mtime": 25.0},
    {"tool_name": "t_coffee", "tag": "11.0.8--0", "mtime": 5.0},
    {"tool_name": "t-coffee", "tag": "13.46.0--0", "mtime": 6.0},
    {"tool_name": "integron_finder", "tag": "2.0.6--0", "mtime": 7.0},
    {"tool_name": "r-seurat", "tag": "5.0.1--0", "mtime": 8.0},
    {"tool_name": "bioconductor-singler", "tag": "2.4.0--0", "mtime": 9.0},
    {"tool_name": "perl-bioperl", "tag": "1.7.8--0", "mtime": 10.0},
    {"tool_name": "r-eggnog", "tag": "1.0--0", "mtime": 11.0},
    {"tool_name": "r-gdtools", "tag": "0.3.7--0", "mtime": 12.0},
    {"tool_name": "r-car", "tag": "3.1--0", "mtime": 13.0},
    {"tool_name": "perl-cgi", "tag": "4.59--0", "mtime": 14.0},
    {"tool_name": "bin", "tag": None, "mtime": 1.0},
]


@pytest.fixture
def built_db(tmp_path: Path) -> Path:
    rsec_path = tmp_path / "rsec_meta.json.gz"
    galaxy_path = tmp_path / "galaxy_singularity_cache.json.gz"
    db_path = tmp_path / "search_index.db"

    with gzip.open(rsec_path, "wt", encoding="utf-8") as f:
        json.dump({"source_commit": "abc123", "entries": RSEC_ENTRIES}, f)
    with gzip.open(galaxy_path, "wt", encoding="utf-8") as f:
        json.dump(
            {"generated_at": "2026-12-04T00:00:00Z", "entries": GALAXY_ENTRIES}, f
        )

    sh_build_index.build_index(
        rsec_path, galaxy_path, db_path, generate_embeddings=False
    )
    return db_path


def test_build_index_writes_index_meta(built_db: Path) -> None:
    conn = sqlite3.connect(built_db)
    got = dict(conn.execute("SELECT key, value FROM index_meta").fetchall())
    conn.close()

    assert got["schema_version"] == "1"
    assert got["rsec_source_commit"] == "abc123"
    assert got["galaxy_generated_at"] == "2026-12-04T00:00:00Z"
    assert got["tool_count"] == "8"
    assert got["embedding_model"] == ""
    assert got["embedding_dim"] == "0"


@pytest.mark.parametrize(
    ("cvmfs_id", "expect_biotools_id"),
    [
        ("gatk4", "gatk"),
        ("salmon", "salmon"),
        ("t_coffee", "t_coffee"),
        ("t-coffee", "t-coffee"),
        ("integron_finder", "integron-finder"),
        ("r-seurat", "seurat"),
        ("bioconductor-singler", "singler"),
        ("perl-bioperl", "bioperl"),
    ],
)
def test_build_index_matches_expected_tools(
    built_db: Path, cvmfs_id: str, expect_biotools_id: str
) -> None:
    conn = sqlite3.connect(built_db)
    row = conn.execute(
        "SELECT biotools_id FROM tools WHERE cvmfs_id = ?", (cvmfs_id,)
    ).fetchone()
    conn.close()

    assert row is not None
    assert row[0] == expect_biotools_id


@pytest.mark.parametrize(
    "cvmfs_id",
    [
        "gatk",
        "r-eggnog",
        "r-gdtools",
        "r-car",
        "perl-cgi",
        "bin",
    ],
)
def test_not_build_index_includes_rejected_or_superseded_tools(
    built_db: Path, cvmfs_id: str
) -> None:
    conn = sqlite3.connect(built_db)
    got = conn.execute("SELECT 1 FROM tools WHERE cvmfs_id = ?", (cvmfs_id,)).fetchone()
    conn.close()

    assert got is None


def test_build_index_populates_tool_fields_and_fts5(built_db: Path) -> None:
    conn = sqlite3.connect(built_db)
    got = conn.execute(
        """
        SELECT version_count, citation_count, edam_operations, embedding
        FROM tools
        WHERE cvmfs_id = 'salmon'
        """
    ).fetchone()
    fts_hits = conn.execute(
        "SELECT t.cvmfs_id FROM tools_fts f JOIN tools t ON t.rowid = f.rowid "
        "WHERE tools_fts MATCH '\"salmon\"'"
    ).fetchall()
    conn.close()

    assert got == (2, 6039, "RNA-Seq quantification; Gene expression analysis", None)
    assert fts_hits == [("salmon",)]


def test_cli_require_embeddings_exits_when_unavailable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(sh_build_index, "_embeddings_available", lambda: False)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "shelley-build-index",
            "--require-embeddings",
            "--out",
            str(tmp_path / "search_index.db"),
        ],
    )

    with pytest.raises(SystemExit) as exc:
        sh_build_index.main()
    assert exc.value.code == 1
