"""Unit tests for the data-source helpers (OpenAlex ordering, combining databases).

The ordering tests need nothing beyond the standard library. The merge tests
call ``biblium.merge`` and are skipped when Biblium (>= 2.19.1) is not
installed. Neither group needs Orange or Qt.
"""
import importlib.util
import os

import pytest

# Loaded directly from its file so the test runs without Orange/Qt installed:
# importing the ``orangebib`` package would pull in the widget stack.
_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "orangebib", "sources.py")
_spec = importlib.util.spec_from_file_location("orangebib_sources", _PATH)
sources = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sources)


# ---------------------------------------------------------------- ordering --

def test_sort_keys_cover_the_six_orderings():
    assert sources.sort_keys() == ["most_cited", "least_cited", "newest",
                                   "oldest", "relevance", "random"]
    assert all(sources.sort_label(k) for k in sources.sort_keys())


@pytest.mark.parametrize("key, expected", [
    ("most_cited", "cited_by_count:desc"),
    ("least_cited", "cited_by_count:asc"),
    ("newest", "publication_date:desc"),
    ("oldest", "publication_date:asc"),
    ("relevance", "relevance_score:desc"),
    ("random", "random"),
])
def test_sort_value_single_criterion(key, expected):
    assert sources.sort_value(key, has_search=True) == expected


def test_relevance_without_search_falls_back_to_most_cited():
    assert sources.sort_value("relevance", has_search=False) == "cited_by_count:desc"
    assert sources.sort_value(None, has_search=False) == "cited_by_count:desc"


def test_default_sort_keeps_the_previous_behaviour_for_keyword_queries():
    # Before the option existed, a keyword query was returned in OpenAlex's
    # default order for searches, which is relevance.
    assert sources.sort_value(None, has_search=True) == "relevance_score:desc"
    assert sources.sort_value("", "", has_search=True) == "relevance_score:desc"


def test_secondary_criterion_is_appended():
    assert (sources.sort_value("most_cited", "newest")
            == "cited_by_count:desc,publication_date:desc")
    assert (sources.sort_value("relevance", "most_cited", has_search=True)
            == "relevance_score:desc,cited_by_count:desc")


def test_secondary_criterion_is_ignored_when_meaningless():
    # same field as the primary criterion
    assert sources.sort_value("most_cited", "least_cited") == "cited_by_count:desc"
    assert sources.sort_value("newest", "oldest") == "publication_date:desc"
    # random sampling has no ties to break
    assert sources.sort_value("random", "newest") == "random"
    assert sources.sort_value("newest", "random") == "publication_date:desc"
    # empty / placeholder
    assert sources.sort_value("newest", "") == "publication_date:desc"
    assert sources.sort_value("newest", sources.NO_SECONDARY) == "publication_date:desc"
    # relevance fallback must not duplicate the citation field
    assert (sources.sort_value("relevance", "most_cited", has_search=False)
            == "cited_by_count:desc")


def test_raw_openalex_value_is_passed_through():
    assert sources.sort_value("fwci:desc") == "fwci:desc"


def test_secondary_keys_exclude_relevance_and_random():
    keys = sources.secondary_keys()
    assert "relevance" not in keys and "random" not in keys
    assert set(keys) == {"most_cited", "least_cited", "newest", "oldest"}


def test_page_params_sorted_query_uses_cursor():
    first = sources.page_params("cited_by_count:desc", 500, 0, None, 1)
    assert first == {"sort": "cited_by_count:desc", "per_page": 200, "cursor": "*"}
    last = sources.page_params("cited_by_count:desc", 500, 400, "abc", 3)
    assert last == {"sort": "cited_by_count:desc", "per_page": 100, "cursor": "abc"}


def test_page_params_random_uses_sample_seed_and_constant_page_size():
    p1 = sources.page_params("random", 250, 0, "*", 1)
    p2 = sources.page_params("random", 250, 200, "*", 2)
    assert p1 == {"sample": 250, "seed": 42, "per_page": 200, "page": 1}
    # The page size must not shrink on the last page: numbered pages are
    # offsets of per_page records, so a smaller size would repeat records.
    assert p2 == {"sample": 250, "seed": 42, "per_page": 200, "page": 2}
    assert "cursor" not in p1 and "sort" not in p1


def test_page_params_random_respects_the_openalex_sample_limit():
    assert sources.page_params("random", 50_000, 0, None, 1)["sample"] == sources.MAX_SAMPLE


def test_describe_sort():
    assert sources.describe_sort("random") == "random sample (seeded)"
    assert (sources.describe_sort("cited_by_count:desc,publication_date:desc")
            == "most cited first, then newest first")


def test_ordering_tables_match_biblium():
    oa = pytest.importorskip("biblium.openalex_api")
    if not hasattr(oa, "SORT_OPTIONS"):
        pytest.skip("Biblium older than 2.19.1")
    assert sources.SORT_OPTIONS == dict(oa.SORT_OPTIONS)
    assert sources.SORT_LABELS == dict(oa.SORT_LABELS)
    for key in sources.sort_keys():
        for has_search in (True, False):
            assert (sources.sort_value(key, has_search=has_search)
                    == oa.resolve_sort(key, has_search=has_search))


# ----------------------------------------------------------------- API key --

def test_openalex_key_prefers_the_explicit_value(monkeypatch):
    monkeypatch.setenv(sources.OPENALEX_KEY_ENV, "from-env")
    assert sources.openalex_key("  typed  ") == "typed"
    assert sources.openalex_key("") == "from-env"
    assert sources.openalex_key(None) == "from-env"


def test_openalex_key_falls_back_to_the_stored_key(monkeypatch):
    monkeypatch.delenv(sources.OPENALEX_KEY_ENV, raising=False)
    monkeypatch.setattr(sources, "stored_openalex_key", lambda: "stored")
    assert sources.openalex_key("") == "stored"
    monkeypatch.setattr(sources, "stored_openalex_key", lambda: "")
    assert sources.openalex_key("") == ""


def test_openalex_key_travels_in_a_header_not_in_the_url():
    assert sources.openalex_headers("abc") == {"Authorization": "Bearer abc"}
    assert sources.openalex_headers("") == {}
    assert sources.openalex_headers(None) == {}
    # nothing key-related among the query parameters
    for value in ("cited_by_count:desc", "random"):
        params = sources.page_params(value, 100, 0, None, 1)
        assert "api_key" not in params and "mailto" not in params


def test_openalex_auth_error_messages():
    assert sources.openalex_auth_error(200, False) is None
    assert sources.openalex_auth_error(429, True) is None
    missing = sources.openalex_auth_error(401, False)
    assert "requires a free API key" in missing and sources.OPENALEX_KEY_URL in missing
    rejected = sources.openalex_auth_error(403, True)
    assert "rejected the API key" in rejected


# ---------------------------------------------------------------- datasets --

def _work(i):
    return {"id": f"https://openalex.org/W{i}", "doi": f"https://doi.org/10.1/{i}",
            "title": f"Title {i}", "display_name": f"Title {i}",
            "publication_year": 2020, "cited_by_count": 100 - i, "type": "article",
            "authorships": [{"author": {"display_name": f"Author {i}"}}]}


def test_dataset_catalogue_lists_domains_and_datasets():
    pytest.importorskip("biblium.datasets")
    catalogue = sources.dataset_catalogue()
    assert len(catalogue) >= 40
    names = [e["name"] for e in catalogue]
    assert len(names) == len(set(names))
    assert {"name", "domain", "title", "description", "kind", "n", "available"} <= set(catalogue[0])
    domains = sources.dataset_domains()
    assert "Public administration" in domains and "Information science" in domains
    assert domains == list(dict.fromkeys(e["domain"] for e in catalogue))


def test_dataset_download_goes_to_the_cache_and_is_reused(tmp_path, monkeypatch):
    datasets = pytest.importorskip("biblium.datasets")
    monkeypatch.setenv(sources.DATASET_DIR_ENV, str(tmp_path / "cache"))
    # Biblium may ship every dataset; point it at an empty folder so that the
    # test exercises the download whatever the installed release bundles.
    monkeypatch.setattr(datasets, "DATA_DIR", str(tmp_path / "not-bundled"))
    name = next(iter(datasets.DATASETS))
    assert sources.dataset_file(name) is None
    urls = []

    def fetch_json(url):
        urls.append(url)
        return {"results": [_work(i) for i in range(5)], "meta": {"next_cursor": None}}

    path = sources.download_dataset(name, fetch_json=fetch_json)
    assert os.path.dirname(path) == str(tmp_path / "cache")
    assert sources.dataset_file(name) == path
    assert len(urls) == 1 and "api.openalex.org/works" in urls[0]
    assert "api_key" not in urls[0]                 # the key never goes into the URL
    pd = pytest.importorskip("pandas")
    assert len(pd.read_csv(path)) == 5
    entry = next(e for e in sources.dataset_catalogue() if e["name"] == name)
    assert entry["available"] is True
    # a second request does not download again
    again = sources.download_dataset(name, fetch_json=lambda url: 1 / 0)
    assert again == path


def test_dataset_download_rejects_unknown_names(tmp_path, monkeypatch):
    pytest.importorskip("biblium.datasets")
    monkeypatch.setenv(sources.DATASET_DIR_ENV, str(tmp_path))
    with pytest.raises(KeyError):
        sources.download_dataset("no_such_dataset", fetch_json=lambda url: {})


def test_dataset_download_reports_an_empty_answer(tmp_path, monkeypatch):
    datasets = pytest.importorskip("biblium.datasets")
    monkeypatch.setenv(sources.DATASET_DIR_ENV, str(tmp_path))
    # Biblium may ship every dataset; point it at an empty folder so that the
    # test exercises the download whatever the installed release bundles.
    monkeypatch.setattr(datasets, "DATA_DIR", str(tmp_path / "not-bundled"))
    name = next(iter(datasets.DATASETS))
    assert sources.dataset_file(name) is None
    with pytest.raises(Exception):
        sources.download_dataset(
            name, fetch_json=lambda url: {"results": [], "meta": {}})
    assert sources.dataset_file(name) is None


# ----------------------------------------------------------------- version --

def test_version_tuple():
    assert sources.version_tuple("2.19.1") == (2, 19, 1)
    assert sources.version_tuple("2.19.1rc1") == (2, 19, 1)
    assert sources.version_tuple("2.19") == (2, 19)
    assert sources.version_tuple(None) == ()


def test_biblium_is_current():
    assert sources.biblium_is_current("2.19.1")
    assert sources.biblium_is_current("2.20.0")
    assert sources.biblium_is_current("3.0")
    assert not sources.biblium_is_current("2.19.0")
    assert not sources.biblium_is_current("2.16.1")
    assert not sources.biblium_is_current("")


# ------------------------------------------------------------------- merge --

@pytest.mark.parametrize("name, expected", [
    ("scopus.csv", "Scopus"),
    ("Scopus_export (3).csv", "Scopus"),
    ("savedrecs.txt", "Web of Science"),
    ("wos dataset.txt", "Web of Science"),
    ("records.txt", "Web of Science"),
    ("open alex dataset.csv", "OpenAlex"),
    ("works-2026-10-30.csv", "OpenAlex"),
    ("pubmed-covid-set.nbib", "PubMed"),
    ("Dimensions-Publication-2026.xlsx", "Dimensions"),
    ("lens-export.csv", "Lens.org"),
    ("my data.csv", None),
])
def test_guess_database(name, expected):
    assert sources.guess_database(os.path.join("some", "folder", name)) == expected
    if expected is not None:
        assert expected in sources.MERGE_DATABASES


def test_combine_needs_two_sources():
    with pytest.raises(ValueError):
        sources.combine_sources([("a.csv", "scopus")])


def test_combine_needs_a_database_for_every_source():
    with pytest.raises(ValueError):
        sources.combine_sources([("a.csv", "scopus"), ("b.csv", "")])


def _frames():
    pd = pytest.importorskip("pandas")
    scopus = pd.DataFrame({
        "Title": ["Alpha study", "Beta study", "Gamma study"],
        "DOI": ["10.1/a", "10.1/b", None],
        "Year": [2020, 2021, 2022],
        "Cited by": [10, 5, 1],
        "Author Keywords": ["x; y", "y", "z"],
        "EID": ["e1", "e2", "e3"],
    })
    wos = pd.DataFrame({
        "Title": ["Alpha study", "Delta study", "Gamma  Study!"],
        "DOI": ["https://doi.org/10.1/A", "10.1/d", None],
        "Year": [2020, 2019, 2022],
        "Cited by": [12, 7, 2],
        "Author Keywords": ["y; w", "v", "z"],
        "UT": ["w1", "w2", "w3"],
    })
    return scopus, wos


def test_combine_by_doi_union():
    pytest.importorskip("biblium.merge")
    scopus, wos = _frames()
    merged, report = sources.combine_sources(
        [(scopus, "Scopus"), (wos, "Web of Science")], key="doi", columns="union")
    # 10.1/a is shared (DOI spelling and case are normalised); the two records
    # without DOI cannot be matched by DOI and are both kept.
    assert len(merged) == 5
    assert report["n_input"] == {"scopus": 3, "wos": 3}
    assert report["n_removed"] == 1
    shared = merged[merged["DOI"] == "10.1/a"].iloc[0]
    assert shared["Source DB"] == "scopus; wos"
    assert shared["N sources"] == 2
    assert shared["Cited by"] == 12            # maximum over the sources
    assert shared["Cited by (scopus)"] == 10   # per-source counts are kept
    assert shared["Cited by (wos)"] == 12
    assert shared["Author Keywords"] == "x; y; w"   # union, in order
    assert {"EID", "UT"} <= set(merged.columns)     # union of columns


def test_combine_by_doi_then_title_matches_records_without_doi():
    pytest.importorskip("biblium.merge")
    scopus, wos = _frames()
    merged, report = sources.combine_sources(
        [(scopus, "scopus"), (wos, "wos")], key="doi_title")
    assert len(merged) == 4
    assert report["n_removed"] == 2
    assert report["n_without_key"] == 0


def test_combine_intersection_keeps_only_shared_columns():
    pytest.importorskip("biblium.merge")
    scopus, wos = _frames()
    merged, report = sources.combine_sources(
        [(scopus, "scopus"), (wos, "wos")], columns="intersection")
    assert "EID" not in merged.columns and "UT" not in merged.columns
    assert {"Title", "DOI", "Year", "Cited by", "Author Keywords"} <= set(merged.columns)
    assert set(report["columns_dropped"]) == {"EID", "UT"}


def test_merge_summary():
    pytest.importorskip("biblium.merge")
    scopus, wos = _frames()
    _, report = sources.combine_sources(
        [(scopus, "scopus"), (wos, "wos")], columns="intersection")
    text = sources.merge_summary(report)
    assert "6 records from 2 sources" in text
    assert "5 unique" in text and "1 duplicates merged" in text
    assert "2 records had no matching key" in text
    assert "2 source-specific columns dropped" in text


def test_combine_bundled_sample_files():
    """End to end on the three sample exports shipped with Biblium."""
    biblium = pytest.importorskip("biblium")
    pytest.importorskip("biblium.merge")
    data = os.path.join(os.path.dirname(biblium.__file__), "data")
    files = [(os.path.join(data, "scopus dataset.csv"), "Scopus"),
             (os.path.join(data, "wos dataset.txt"), "Web of Science"),
             (os.path.join(data, "open alex dataset.csv"), "OpenAlex")]
    if not all(os.path.exists(f) for f, _ in files):
        pytest.skip("Biblium sample files not found")
    merged, report = sources.combine_sources(files, key="doi", columns="union")
    assert report["n_input_total"] == sum(report["n_input"].values())
    assert report["n_output"] == len(merged) == report["n_input_total"] - report["n_removed"]
    assert report["n_removed"] > 0
    assert int(report["overlap"]["Records"].sum()) == len(merged)
    assert merged["Merge key"].is_unique
    narrow, _ = sources.combine_sources(files, key="doi", columns="intersection")
    assert len(narrow) == len(merged)
    assert set(narrow.columns) < set(merged.columns)


# ------------------------------------------------------- standard columns --

def test_web_of_science_columns_get_their_standard_names():
    pd = pytest.importorskip("pandas")
    df = pd.DataFrame({"Authors or Inventors": ["Lang, XN; Li, L"],
                       "Abstract / BHTD Critical Abstract": ["text"],
                       "Title": ["t"]})
    out, added = sources.add_standard_columns(df)
    assert set(added) == {"Authors", "Abstract"}
    assert out["Authors"][0] == "Lang, XN; Li, L" and out["Abstract"][0] == "text"
    assert "Authors or Inventors" in out.columns          # the original stays


def test_existing_standard_columns_are_left_alone():
    pd = pytest.importorskip("pandas")
    df = pd.DataFrame({"Authors": ["A"], "Author full names": ["B"]})
    out, added = sources.add_standard_columns(df)
    assert added == [] and out["Authors"][0] == "A"


# ---------------------------------------------------- reference details --

class _Answer:
    def __init__(self, status, payload=None):
        self.status_code = status
        self._payload = payload or {}

    def json(self):
        return self._payload


def test_reference_details_are_fetched_with_the_key(monkeypatch):
    monkeypatch.setenv(sources.OPENALEX_KEY_ENV, "k")
    calls = []

    def get(url, headers=None, timeout=None):
        calls.append((url, headers))
        return _Answer(200, {"results": [{
            "id": "https://openalex.org/W1", "publication_year": 2001,
            "primary_location": {"source": {"display_name": "Scientometrics"}},
            "primary_topic": {"display_name": "Bibliometrics",
                              "field": {"display_name": "Social Sciences"}},
            "authorships": [{"institutions": [{"country_code": "SI"}]}]}]})

    out = sources.fetch_reference_details(["https://openalex.org/W1", "W2", "x"], get=get)
    assert out == {"W1": {"year": 2001, "source": "Scientometrics",
                          "field": "Social Sciences", "topic": "Bibliometrics",
                          "country": "SI"}}
    assert calls[0][1] == {"Authorization": "Bearer k"}
    assert "W1|W2" in calls[0][0]


def test_a_refused_reference_request_is_reported_not_swallowed(monkeypatch):
    monkeypatch.delenv(sources.OPENALEX_KEY_ENV, raising=False)
    monkeypatch.setattr(sources, "stored_openalex_key", lambda: "")
    with pytest.raises(RuntimeError):
        sources.fetch_reference_details(["W1"], get=lambda *a, **k: _Answer(401))


# ------------------------------------------------------------------- PDFs --

@pytest.mark.parametrize("authors, expected", [
    ("Lang, XN; Li, L", "Lang"), ("Lang X.; Li L.", "Lang"),
    ("van Raan A.F.J.; Moed H.", "van Raan"), ("Xiaona Lang|Lu Li", "Lang"),
    ("", ""), (None, ""),
])
def test_first_author_surname(authors, expected):
    assert sources.first_author_surname(authors) == expected


def test_pdf_file_name_is_safe_and_unique():
    used = set()
    a = sources.pdf_file_name("Lang, XN; Li, L", 2023.0, 'Effect of "X": a/b review?', used)
    assert a == "Lang_2023_Effect of X a b review.pdf"
    b = sources.pdf_file_name("Lang, XN", 2023, 'Effect of "X": a/b review?', used)
    assert b == "Lang_2023_Effect of X a b review (2).pdf"
    assert sources.pdf_file_name(None, None, None) == "document.pdf"
    assert len(sources.pdf_file_name("A", 2020, "t" * 500)) <= 114


class _File:
    def __init__(self, status, content=b""):
        self.status_code = status
        self.content = content


def test_only_real_pdfs_are_saved(tmp_path):
    folder = str(tmp_path)
    answers = {"good": _File(200, b"%PDF-1.7 ..."), "page": _File(200, b"<html>log in</html>"),
               "gone": _File(404)}
    items = [{"url": "good", "author": "Lang, X", "year": 2023, "title": "One"},
             {"url": "page", "author": "Li, L", "year": 2022, "title": "Two"},
             {"url": "gone", "author": "Feng, X", "year": 2021, "title": "Three"},
             {"url": "", "author": "No, L", "year": 2020, "title": "Four"}]
    seen = []
    out = sources.download_pdfs(items, folder, progress=lambda i, n: seen.append((i, n)),
                                get=lambda url, **kw: answers[url])
    assert [o["status"] for o in out] == ["saved", "the link does not lead to a PDF file",
                                          "HTTP 404", "no PDF link"]
    assert out[0]["file"] == "Lang_2023_One.pdf" and os.listdir(folder) == ["Lang_2023_One.pdf"]
    assert seen[-1] == (4, 4)
    again = sources.download_pdfs(items[:1], folder, get=lambda url, **kw: answers[url])
    assert again[0]["status"] == "already there"


# --------------------------------------------------------------- synonyms --

def test_synonyms_are_read_from_a_text_file(tmp_path):
    path = os.path.join(str(tmp_path), "syn.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write("# my synonyms\nmachine learning = ML\ne-government;egovernment\n\nbroken line\nx=\n")
    assert sources.read_synonyms(path) == [("machine learning", "ML"),
                                           ("e-government", "egovernment")]


def test_synonyms_are_read_from_a_csv_file_with_a_header(tmp_path):
    pytest.importorskip("pandas")
    path = os.path.join(str(tmp_path), "syn.csv")
    with open(path, "w", encoding="utf-8") as f:
        f.write("old,new\nbibliometric analysis,bibliometrics\nAI,artificial intelligence\n")
    assert sources.read_synonyms(path) == [("bibliometric analysis", "bibliometrics"),
                                           ("AI", "artificial intelligence")]


def test_loaded_synonyms_are_added_without_repeating_terms():
    text = sources.merge_synonyms_text("AI = artificial intelligence",
                                       [("ai", "something else"), ("ML", "machine learning")])
    assert text == "AI = artificial intelligence\nML = machine learning"


def test_several_files_of_one_database_count_as_one_source():
    pytest.importorskip("biblium.merge")
    scopus, wos = _frames()
    part1, part2 = scopus.iloc[:2].copy(), scopus.iloc[1:].copy()   # "Beta study" in both
    merged, report = sources.combine_sources(
        [(part1, "Scopus"), (part2, "Scopus"), (wos, "Web of Science")], key="doi_title")
    assert report["n_input"] == {"scopus": 4, "wos": 3}
    assert len(merged) == 4                      # the same documents as with one file
    assert set(merged["Source DB"]) <= {"scopus", "wos", "scopus; wos"}


def test_two_files_of_one_database_alone_can_be_combined():
    pytest.importorskip("biblium.merge")
    scopus, _ = _frames()
    merged, report = sources.combine_sources(
        [(scopus.iloc[:2].copy(), "scopus"), (scopus.iloc[1:].copy(), "scopus")], key="doi_title")
    assert len(merged) == 3 and report["n_removed"] == 1


def test_pdf_urls_of_work_and_fallback_links(tmp_path):
    work = {"best_oa_location": {"pdf_url": "https://a/1.pdf"},
            "primary_location": {"pdf_url": None},
            "locations": [{"pdf_url": "https://a/1.pdf"}, {"pdf_url": "https://b/2.pdf"}, None]}
    assert sources.pdf_urls_of_work(work) == ["https://a/1.pdf", "https://b/2.pdf"]

    class Answer:
        def __init__(self, status, content=b"", data=None):
            self.status_code, self.content, self._data = status, content, data

        def json(self):
            return self._data

    def get(url, **kw):
        if "unpaywall" in url:
            return Answer(200, data={"best_oa_location": {"url_for_pdf": "https://c/3.pdf"},
                                     "oa_locations": [{"url_for_pdf": "https://c/3.pdf"}]})
        if url == "https://c/3.pdf":
            return Answer(200, b"%PDF-1.7 data")
        return Answer(200, b"<html>log in</html>")

    assert sources.unpaywall_pdf_urls("10.1/x", "me@example.org", get=get) == ["https://c/3.pdf"]
    assert sources.unpaywall_pdf_urls("10.1/x", "", get=get) == []
    items = [{"url": "https://a/1.pdf", "urls": ["https://b/2.pdf"], "doi": "10.1/x",
              "email": "me@example.org", "author": "Novak", "year": 2020, "title": "T"},
             {"url": "https://a/1.pdf", "author": "Kos", "year": 2021, "title": "U"}]
    out = sources.download_pdfs(items, str(tmp_path / "pdfs"), get=get)
    assert out[0]["status"] == "saved" and out[0]["file"].endswith(".pdf")
    assert out[1]["file"] == "" and "PDF" in out[1]["status"]


def test_openalex_work_ids_from_any_notation():
    f = sources.openalex_work_ids
    assert f("https://openalex.org/W2741809807|https://openalex.org/W1234567") == ["W2741809807", "W1234567"]
    assert f("w2741809807; W1234567; w2741809807") == ["W2741809807", "W1234567"]
    assert f("['https://openalex.org/W11111', 'https://openalex.org/W22222']") == ["W11111", "W22222"]
    assert f(None) == [] and f("Smith 2020, WoS, Web12") == []


def test_reference_details_report_and_retry():
    class Answer:
        def __init__(self, status, results=None):
            self.status_code, self._results = status, results or []

        def json(self):
            return {"results": self._results}

    calls = []

    def get(url, **kw):
        calls.append(url)
        if len(calls) == 1:
            return Answer(429)
        return Answer(200, [{"id": "https://openalex.org/W11111", "publication_year": 2020}])

    import time as _time
    old = _time.sleep
    _time.sleep = lambda s: None
    try:
        report = {}
        out = sources.fetch_reference_details(["w11111", "https://openalex.org/W22222"],
                                              api_key="k", get=get, report=report)
    finally:
        _time.sleep = old
    assert list(out) == ["W11111"] and len(calls) == 2
    assert report["asked"] == 2 and report["received"] == 1 and report["key"] is True
