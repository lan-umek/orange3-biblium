"""Unit tests for the Collaboration Network computation.

The computation lives in module-level functions of ``owcollaboration.py`` that
need only pandas, so the module is loaded directly from its file and the tests
run without Orange or Qt installed.
"""
import importlib.util
import os

import pandas as pd

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "orangebib", "widgets", "owcollaboration.py")
_spec = importlib.util.spec_from_file_location("orangebib_owcollaboration", _PATH)
collab = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(collab)


def _df():
    return pd.DataFrame({
        "Authors": ["A, X.; B, Y.", "A, X.", "A, X.; B, Y.; C, Z."],
        "Affiliations": [
            "Faculty of Public Administration, University of Ljubljana, Ljubljana, Slovenia; "
            "Dept. of Statistics, University of Vienna, Vienna, Austria",
            "University of Ljubljana, Ljubljana, Slovenia",
            "University of Ljubljana, Ljubljana, Slovenia; MIT, Cambridge, MA, USA; "
            "Elsevier, Inc., New York, United States",
        ],
    })


def test_affiliation_parsing():
    aff = "Faculty of Public Administration, University of Ljubljana, Ljubljana, Slovenia"
    assert collab.institution_from_affiliation(aff) == "University of Ljubljana"
    assert collab.country_from_affiliation(aff) == "Slovenia"
    assert collab.country_from_affiliation("MIT, Cambridge, MA, USA") == "United States"
    assert collab.institution_from_affiliation("Elsevier, Inc., New York, United States") == "Elsevier"


def test_countries_parsed_from_affiliations():
    units, source = collab.units_per_document(_df(), "countries", None)
    assert "parsed" in source
    assert units == [{"Slovenia", "Austria"}, {"Slovenia"}, {"Slovenia", "United States"}]


def test_country_column_is_preferred():
    df = _df()
    df["Countries of Authors"] = ["Slovenia; Austria", "Slovenia", "Slovenia; USA"]
    units, source = collab.units_per_document(df, "countries", None)
    assert source == "column 'Countries of Authors'"
    assert units[2] == {"Slovenia", "United States"}


def test_indicators_and_edges():
    units, _ = collab.units_per_document(_df(), "countries", None)
    nodes, edges = collab.collaboration_network(units, "countries", top_n=10)
    row = nodes.set_index("Node").loc["Slovenia"]
    assert row["Documents"] == 3
    assert row["SCP (single-country)"] == 1
    assert row["MCP (multi-country)"] == 2
    assert row["Partners"] == 2
    assert row["Total link strength"] == 2
    assert set(map(tuple, edges[["Source", "Target"]].values)) == {
        ("Austria", "Slovenia"), ("Slovenia", "United States")}
    assert edges["Weight"].tolist() == [1, 1]


def test_authors_and_thresholds():
    units, _ = collab.units_per_document(_df(), "authors", None)
    nodes, edges = collab.collaboration_network(units, "authors", top_n=10, min_weight=2)
    assert nodes.iloc[0]["Node"] == "A, X."
    assert nodes.set_index("Node").loc["A, X.", "Single-authored"] == 1
    assert edges.values.tolist() == [["A, X.", "B, Y.", 2]]
    nodes, edges = collab.collaboration_network(units, "authors", top_n=1)
    assert len(nodes) == 1 and edges.empty


def test_empty_and_missing_columns():
    nodes, edges = collab.collaboration_network([], "countries")
    assert nodes.empty and edges.empty
    assert collab.units_per_document(pd.DataFrame({"X": [1]}), "authors", None) == ([], "")
    assert collab.units_per_document(pd.DataFrame(), "countries", None) == ([], "")
