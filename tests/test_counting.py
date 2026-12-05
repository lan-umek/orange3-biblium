"""Unit tests for the counting helpers (``orangebib/counting.py``).

The module needs only pandas, so it is loaded directly from its file and the
tests run without Orange or Qt installed.
"""
import importlib.util
import math
import os

import pandas as pd
import pytest

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "orangebib", "counting.py")
_spec = importlib.util.spec_from_file_location("orangebib_counting", _PATH)
counting = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(counting)


# ------------------------------------------------------------- keywords --

def test_all_keywords_is_the_union_of_author_and_index_keywords():
    df = pd.DataFrame({"Author Keywords": ["a; B", None, "x"],
                       "Index Keywords": ["b; c", "d", "undefined"]})
    assert list(counting.combine_keywords(df)) == ["a; B; c", "d", "x"]


def test_all_keywords_with_one_kind_only():
    df = pd.DataFrame({"Index Keywords": ["b; c", None]})
    assert list(counting.combine_keywords(df)) == ["b; c", ""]


def test_all_keywords_without_any_keywords_is_none():
    assert counting.combine_keywords(pd.DataFrame({"Title": ["t"]})) is None


@pytest.mark.parametrize("value", ["undefined", "Undefined.", "", None, "nan", "N/A",
                                   "[No title captured]"])
def test_placeholders_are_recognised(value):
    assert counting.is_placeholder(value)


def test_real_values_are_not_placeholders():
    assert not counting.is_placeholder("Garfield E., 1972, Science")


# ---------------------------------------------------------------- growth --

def test_growth_compares_the_last_three_years_with_the_three_before():
    table, periods = counting.entity_growth(
        [["a", "b"], ["a"], ["a"], ["b"]], [2020, 2023, 2024, 2019])
    assert periods == (2019, 2021, 2022, 2024)
    assert table["a"] == (1, 2, 100.0)
    assert table["b"] == (2, 0, -100.0)


def test_growth_is_nan_without_documents_in_the_earlier_period():
    table, _ = counting.entity_growth([["new"]], [2024])
    assert table["new"][:2] == (0, 1) and math.isnan(table["new"][2])


def test_growth_needs_years():
    with pytest.raises(ValueError):
        counting.entity_growth([["a"]], [None])


# ----------------------------------------------------------------- years --

def test_years_are_read_from_numbers_text_and_orange_time_values():
    years = counting.to_years([2015, "2016.0", "2017-03-01", 1420070400.0, None, "x"])
    assert list(years[:4]) == [2015.0, 2016.0, 2017.0, 2015.0]
    assert years[4:].isna().all()


# ---------------------------------------------------------------- labels --

@pytest.mark.parametrize("label, expected", [
    ("Article", "article"), ("Conference Paper", "article"),
    ("Article; Proceedings Paper", "article"), ("Book Chapter", "book-chapter"),
    ("Review", "review"), ("Weird Type", "weird type"), (None, None),
])
def test_document_types_are_mapped_to_openalex_types(label, expected):
    assert counting.normalize_doctype(label) == expected


@pytest.mark.parametrize("value, expected", [
    (True, "Open access"), ("False", "Closed access"),
    ("All Open Access; Gold Open Access", "Open access"), ("green", "Open access"),
    ("closed", "Closed access"), ("", None), (None, None),
])
def test_open_access_is_read_in_all_its_spellings(value, expected):
    assert counting.normalize_open_access(value) == expected


@pytest.mark.parametrize("label, expected", [
    ("SDG 3", 3), ("SDG03", 3), ("https://metadata.un.org/sdg/16", 16),
    ("Good health and well-being", 3), ("Life in Land", 15),
    ("SDG 2005", None), ("something else", None),
])
def test_sdg_number(label, expected):
    assert counting.sdg_number(label) == expected


def test_sdg_counts_from_one_column_per_goal():
    df = pd.DataFrame({"SDG01": [1, 0, 1], "SDG 3": ["1", "0", "0"], "Title": list("abc")})
    assert counting.sdg_counts(df) == {"SDG 1": 2, "SDG 3": 1}


def test_sdg_counts_from_a_list_column():
    df = pd.DataFrame({"oa_sdgs": ["Quality education; Climate action", "Climate action", None]})
    assert counting.sdg_counts(df) == {"SDG 4": 1, "SDG 13": 2}


def test_sdg_counts_without_sdg_information_is_none():
    assert counting.sdg_counts(pd.DataFrame({"Title": ["t"]})) is None


# ----------------------------------------------- entities -> documents --

def _docs():
    return pd.DataFrame({
        "Title": ["one", "two", "three", "four"],
        "Authors": ["Lang, X; Li, L", "Li, L", "Feng, X", None],
        "Author Keywords": ["bibliometrics; wound", "Li, L", "citespace", "wound"],
        "Source title": ["J A", "J B", "J A", "J C"],
        "Year": [2020, 2021, 2021.0, 2022],
    })


def test_entity_column_is_found_from_the_kind_of_entity():
    assert counting.find_entity_column(_docs(), ["Li, L"], "Author") == "Authors"
    assert counting.find_entity_column(_docs(), ["wound"], "Keyword") == "Author Keywords"
    assert counting.find_entity_column(_docs(), ["J A"], "Source") == "Source title"


def test_entity_column_is_found_without_a_hint_by_looking_at_the_values():
    assert counting.find_entity_column(_docs(), ["J A", "J C"], "Item") == "Source title"
    assert counting.find_entity_column(_docs(), ["nobody"], "Item") is None


def test_documents_of_selected_entities():
    docs = _docs()
    assert counting.rows_with_entities(docs["Authors"], ["li, l"]) == [0, 1]
    assert counting.rows_with_entities(docs["Author Keywords"], ["wound", "citespace"]) == [0, 2, 3]
    assert counting.rows_with_entities(docs["Year"], ["2021"]) == [1, 2]


def test_country_collaboration():
    values = ["Slovenia", "Slovenia; Austria", "Austria|Slovenia|Italy", None, "Italy; Italy", ""]
    countries, pairs = counting.country_collaboration(values)
    by = countries.set_index("Country")
    assert by.loc["Slovenia", "SCP"] == 1 and by.loc["Slovenia", "MCP"] == 2
    assert by.loc["Italy", "SCP"] == 1 and by.loc["Italy", "MCP"] == 1
    assert by.loc["Austria", "MCP share"] == 1.0
    top = pairs.iloc[0]
    assert (top["Country 1"], top["Country 2"], top["Documents"]) == ("Austria", "Slovenia", 2)
    assert counting.split_countries("Italy; italy") == ["Italy"]


def test_kruskal_wallis_known_value():
    res = counting.kruskal_wallis([[1, 2, 3], [4, 5, 6], [7, 8, 9]])
    assert abs(res["H"] - 7.2) < 1e-9 and res["df"] == 2
    if not math.isnan(res["p"]):
        assert abs(res["p"] - 0.02732) < 1e-4
    assert counting.kruskal_wallis([[5, 5], [5, 5]])["p"] == 1.0
    assert math.isnan(counting.kruskal_wallis([[1, 2, 3]])["H"])


def test_group_tests():
    df = pd.DataFrame({
        "Field": ["A", "A", "A", "B", "B", "B", "C; A", "C", "C", ""],
        "Cited by": [1, 2, 3, 10, 11, 12, 30, 31, 32, 5],
        "Title": list("abcdefghij"),
    })
    out = counting.group_tests(df, "Field")
    assert list(out["Variable"]) == ["Cited by"]
    assert out.loc[0, "Highest median"].startswith("C")
    assert out.attrs["overlapping_documents"] == 1


def test_network_entity_columns():
    df = pd.DataFrame({
        "Year": [2020, 2021, 2022, 2020],
        "Source title": ["J A", "J B", "J A", "J C"],
        "Authors": ["A; B", "C", "D; E; F", "G; H"],
        "Author Keywords": ["x; y", "y; z", "", "x"],
        "Title": ["one; two", "three", "four", "five"],
        "Author(s) ID": ["1; 2", "3", "4; 5; 6", "7; 8"],
        "oa_fields": ["Medicine|Biology", "Physics", "Medicine|Physics", "Biology"],
        "Cited by": [1, 2, 3, 4],
        "Countries of Authors": ["SI; AT", "SI", "DE; SI", "IT"],
        "oa_institution_countries": ["SI|AT", "SI", "DE|SI", "IT"],
    })
    assert counting.network_entity_columns(df) == [
        "Author Keywords", "Authors", "oa_fields", "Countries of Authors",
        "oa_institution_countries"]
    assert counting.network_entity_columns(pd.DataFrame({"oa_cited_by_count": ["1;2", "3;4"]})) == []


def test_add_timeseries_columns_from_enriched_data():
    df = pd.DataFrame({
        "Title": ["a", "b", "c"],
        "oa_counts_by_year": ['[{"year": 2024, "cited_by_count": 5}, {"year": 2023, "cited_by_count": 2}]',
                              "", "[{'year': 2022, 'cited_by_count': 1}]"],
        "oa_publication_year": [2010, 2011, 2012],
        "oa_cited_by_count": [40, 0, 3],
    })
    out, n = counting.add_timeseries_columns(df)
    assert n == 2
    assert out.loc[0, "counts_by_year.year"] == "2024|2023" and out.loc[0, "Citations by Year"] == "5|2"
    assert pd.isna(out.loc[1, "counts_by_year.year"])
    assert list(out["Year"]) == [2010, 2011, 2012] and list(out["Cited by"]) == [40, 0, 3]


def test_add_timeseries_columns_repairs_separators():
    df = pd.DataFrame({"counts_by_year.year": ["2024; 2023", "2022.0|2021.0"],
                       "Citations by Year": ["5; 2", "1|0"], "Year": [2000, 2001], "Cited by": [9, 9]})
    out, n = counting.add_timeseries_columns(df)
    assert n == 2 and list(out["counts_by_year.year"]) == ["2024|2023", "2022|2021"]
    assert counting.add_timeseries_columns(pd.DataFrame({"Title": ["x"]}))[1] == 0
