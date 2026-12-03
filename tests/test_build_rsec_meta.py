"""Tests for the RSEC bio.tools metadata builder."""

import importlib
import json
from typing import Any

import pytest

sh_build_rsec = importlib.import_module("shelley.scripts.build_rsec_meta")


@pytest.mark.parametrize(
    ("publications", "expect"),
    [
        (
            [{"pmid": "111", "metadata": {"citationCount": 12}}],
            12,
        ),
        (
            [
                {"pmid": "111", "metadata": {"citationCount": 10}},
                {"doi": "10.1000/xyz", "metadata": {"citationCount": 25}},
            ],
            35,
        ),
        (
            [
                {
                    "pmid": "12345",
                    "doi": "10.1000/ABC",
                    "metadata": {"citationCount": 50},
                },
                {
                    "pmid": "12345",
                    "doi": " 10.1000/abc ",
                    "metadata": {"citationCount": 50},
                },
            ],
            50,
        ),
        (
            [{"pmcid": "PMC123", "metadata": {"citationCount": "42"}}],
            42,
        ),
        (
            [
                {"metadata": {"citationCount": 5}},
                {"metadata": {"citationCount": 7}},
            ],
            12,
        ),
    ],
)
def test_parse_citation_count_sums_valid_publications(
    publications: Any, expect: int
) -> None:
    got = sh_build_rsec._parse_citation_count(publications)
    assert got == expect


@pytest.mark.parametrize(
    "publications",
    [
        None,
        [],
        "invalid",
        {"metadata": {"citationCount": 10}},
        [None, "bad"],
        [{"pmid": "1", "metadata": None}],
        [{"pmid": "1"}],
        [{"pmid": "1", "metadata": {}}],
        [{"pmid": "1", "metadata": {"citationCount": "N/A"}}],
        [{"pmid": "1", "metadata": {"citationCount": -5}}],
        [{"pmid": "1", "metadata": {"citationCount": True}}],
    ],
)
def test_not_parse_citation_count_for_missing_or_invalid(publications: Any) -> None:
    got = sh_build_rsec._parse_citation_count(publications)
    assert got == 0


@pytest.mark.parametrize(
    ("payload", "expect"),
    [
        (
            {
                "biotoolsID": "salmon",
                "name": "Salmon",
                "publication": [
                    {"pmid": "28263959", "metadata": {"citationCount": 10842}}
                ],
            },
            10842,
        ),
        (
            {
                "biotoolsID": "minimal",
                "name": "Minimal",
            },
            0,
        ),
    ],
)
def test_parse_biotools_json_includes_citation_count(
    tmp_path, payload: dict[str, Any], expect: int
) -> None:
    json_path = tmp_path / "tool.biotools.json"
    json_path.write_text(json.dumps(payload), encoding="utf-8")

    got = sh_build_rsec.parse_biotools_json(json_path)

    assert got is not None
    assert got["citation_count"] == expect


def test_assess_coverage_counts_positive_citation_count() -> None:
    entries = [
        {"name": "A", "citation_count": 10},
        {"name": "B", "citation_count": 0},
    ]

    got = sh_build_rsec.assess_coverage(entries)["citation_count"]
    expect = 50.0
    assert got == expect


def test_not_assess_coverage_counts_zero_citation_count() -> None:
    entries = [
        {"name": "A", "citation_count": 0},
        {"name": "B", "citation_count": 0},
    ]

    got = sh_build_rsec.assess_coverage(entries)["citation_count"]
    expect = 0.0
    assert got == expect


@pytest.mark.parametrize(
    ("languages", "expect"),
    [
        (["R", "C++", "r"], ["R", "C++"]),
        ([" Python ", "R", "  python  "], ["Python", "R"]),
        ("Python", ["Python"]),
        ("  R  ", ["R"]),
        (["", "   ", "Perl", None, 123], ["Perl"]),
    ],
)
def test_parse_languages_normalises_valid_inputs(
    languages: Any, expect: list[str]
) -> None:
    got = sh_build_rsec._parse_languages(languages)
    assert got == expect


@pytest.mark.parametrize(
    "languages",
    [
        None,
        [],
        "",
        "   ",
        ["", "   "],
        123,
        {"language": "R"},
    ],
)
def test_not_parse_languages_for_missing_or_invalid(languages: Any) -> None:
    got = sh_build_rsec._parse_languages(languages)
    assert got == []


@pytest.mark.parametrize(
    ("payload", "expect"),
    [
        (
            {
                "biotoolsID": "seurat",
                "name": "Seurat",
                "language": ["R", "r"],
            },
            ["R"],
        ),
        (
            {
                "biotoolsID": "minimal",
                "name": "Minimal",
            },
            [],
        ),
    ],
)
def test_parse_biotools_json_includes_language(
    tmp_path, payload: dict[str, Any], expect: list[str]
) -> None:
    json_path = tmp_path / "tool.biotools.json"
    json_path.write_text(json.dumps(payload), encoding="utf-8")

    got = sh_build_rsec.parse_biotools_json(json_path)

    assert got is not None
    assert got["language"] == expect


def test_assess_coverage_counts_nonempty_language() -> None:
    entries = [
        {"name": "A", "language": ["R"]},
        {"name": "B", "language": []},
    ]

    got = sh_build_rsec.assess_coverage(entries)["language"]
    expect = 50.0
    assert got == expect


def test_not_assess_coverage_counts_empty_language() -> None:
    entries = [
        {"name": "A", "language": []},
        {"name": "B", "language": []},
    ]

    got = sh_build_rsec.assess_coverage(entries)["language"]
    expect = 0.0
    assert got == expect


@pytest.mark.parametrize(
    ("tool_types", "expect"),
    [
        (["Command-line tool", "Library"], ["Command-line tool", "Library"]),
        (["Database portal"], ["Database portal"]),
        (
            ["Command-line tool", "command-line tool", " Library "],
            ["Command-line tool", "Library"],
        ),
        ("Web application", ["Web application"]),
        (["", "  ", "Plug-in", None, 42], ["Plug-in"]),
    ],
)
def test_parse_tool_types_normalises_valid_inputs(
    tool_types: Any, expect: list[str]
) -> None:
    got = sh_build_rsec._parse_tool_types(tool_types)
    assert got == expect


@pytest.mark.parametrize(
    "tool_types",
    [
        None,
        [],
        "",
        "   ",
        ["", "   "],
        123,
        {"toolType": "Library"},
    ],
)
def test_not_parse_tool_types_for_missing_or_invalid(tool_types: Any) -> None:
    got = sh_build_rsec._parse_tool_types(tool_types)
    assert got == []


@pytest.mark.parametrize(
    ("payload", "expect"),
    [
        (
            {
                "biotoolsID": "salmon",
                "name": "Salmon",
                "toolType": ["Command-line tool", "command-line tool"],
            },
            ["Command-line tool"],
        ),
        (
            {
                "biotoolsID": "minimal",
                "name": "Minimal",
            },
            [],
        ),
    ],
)
def test_parse_biotools_json_includes_tool_type(
    tmp_path, payload: dict[str, Any], expect: list[str]
) -> None:
    json_path = tmp_path / "tool.biotools.json"
    json_path.write_text(json.dumps(payload), encoding="utf-8")

    got = sh_build_rsec.parse_biotools_json(json_path)

    assert got is not None
    assert got["tool_type"] == expect


def test_assess_coverage_counts_nonempty_tool_type() -> None:
    entries = [
        {"name": "A", "tool_type": ["Command-line tool"]},
        {"name": "B", "tool_type": []},
    ]

    got = sh_build_rsec.assess_coverage(entries)["tool_type"]
    expect = 50.0
    assert got == expect


def test_not_assess_coverage_counts_empty_tool_type() -> None:
    entries = [
        {"name": "A", "tool_type": []},
        {"name": "B", "tool_type": []},
    ]

    got = sh_build_rsec.assess_coverage(entries)["tool_type"]
    expect = 0.0
    assert got == expect


@pytest.mark.parametrize(
    ("collections", "expect"),
    [
        (["BioConductor", "CRAN"], ["BioConductor", "CRAN"]),
        (
            ["BioConductor", "bioconductor", " Galaxy "],
            ["BioConductor", "Galaxy"],
        ),
        ("BioContainers", ["BioContainers"]),
        (["", "  ", "CRAN", None, 42], ["CRAN"]),
    ],
)
def test_parse_collections_normalises_valid_inputs(
    collections: Any, expect: list[str]
) -> None:
    got = sh_build_rsec._parse_collections(collections)
    assert got == expect


@pytest.mark.parametrize(
    "collections",
    [
        None,
        [],
        "",
        "   ",
        ["", "   "],
        123,
        {"collectionID": "CRAN"},
    ],
)
def test_not_parse_collections_for_missing_or_invalid(collections: Any) -> None:
    got = sh_build_rsec._parse_collections(collections)
    assert got == []


@pytest.mark.parametrize(
    ("payload", "expect"),
    [
        (
            {
                "biotoolsID": "seurat",
                "name": "Seurat",
                "collectionID": ["BioConductor", "bioconductor", "CRAN"],
            },
            ["BioConductor", "CRAN"],
        ),
        (
            {
                "biotoolsID": "minimal",
                "name": "Minimal",
            },
            [],
        ),
    ],
)
def test_parse_biotools_json_includes_collection_id(
    tmp_path, payload: dict[str, Any], expect: list[str]
) -> None:
    json_path = tmp_path / "tool.biotools.json"
    json_path.write_text(json.dumps(payload), encoding="utf-8")

    got = sh_build_rsec.parse_biotools_json(json_path)

    assert got is not None
    assert got["collection_id"] == expect


def test_assess_coverage_counts_nonempty_collection_id() -> None:
    entries = [
        {"name": "A", "collection_id": ["BioConductor"]},
        {"name": "B", "collection_id": []},
    ]

    got = sh_build_rsec.assess_coverage(entries)["collection_id"]
    expect = 50.0
    assert got == expect


def test_not_assess_coverage_counts_empty_collection_id() -> None:
    entries = [
        {"name": "A", "collection_id": []},
        {"name": "B", "collection_id": []},
    ]

    got = sh_build_rsec.assess_coverage(entries)["collection_id"]
    expect = 0.0
    assert got == expect
