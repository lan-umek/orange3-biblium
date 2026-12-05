# -*- coding: utf-8 -*-
"""
Data-source helpers for Orange3-Biblium.
========================================

Qt-free logic behind two features of the *Bibliographic Data* widget that
follow Biblium 2.19.1:

- **Result ordering for OpenAlex queries** (``sort_value``, ``page_params``).
  When only a subset of the matching records is downloaded, the ordering
  decides *which* records are returned: most cited, least cited, newest,
  oldest, by search relevance, or a seeded random sample. An optional
  secondary criterion breaks ties.
- **OpenAlex API key** (``openalex_key``, ``openalex_headers``). OpenAlex has
  required a free API key for all requests since 13 February 2026 and ignores
  the former ``mailto`` parameter. The key is read from the widget, from the
  ``OPENALEX_API_KEY`` environment variable or from the system credential
  store, and is sent as a request header so that it never appears in a URL,
  an error message or a saved workflow.
- **Domain datasets** (``dataset_catalogue``, ``dataset_file``,
  ``download_dataset``). Biblium 2.19.1 carries a catalogue of small OpenAlex
  samples (about 200 records each) for many disciplines and journals. A
  dataset shipped with Biblium is used as it is; any other is downloaded from
  OpenAlex on first use and kept in the user's home folder, so it is fetched
  only once.
- **Combining exports from several databases** (``combine_sources``), a thin
  wrapper over ``biblium.merge.combine_databases``: records are matched by
  DOI, by normalised title, or by DOI with title fallback; duplicates are
  merged; the result keeps either all columns (union) or only the columns
  shared by every source (intersection).

The module depends only on pandas (and on Biblium for the merge), holds no
Orange or Qt state, and is covered by ``tests/test_sources.py``.
"""
from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

#: Oldest Biblium release that provides ``biblium.merge`` and the OpenAlex
#: ordering helpers; also the minimum declared in ``setup.py``.
MIN_BIBLIUM = "2.19.1"

# -----------------------------------------------------------------------------
# OpenAlex result ordering
# -----------------------------------------------------------------------------

# Fallback copies of the Biblium tables, used only when Biblium is missing or
# older than 2.19.1, so the widget still orders results the same way.
_SORT_OPTIONS: Dict[str, str] = {
    "most_cited": "cited_by_count:desc",
    "least_cited": "cited_by_count:asc",
    "newest": "publication_date:desc",
    "oldest": "publication_date:asc",
    "relevance": "relevance_score:desc",
    "random": "random",
}
_SORT_LABELS: Dict[str, str] = {
    "most_cited": "Most cited first",
    "least_cited": "Least cited first",
    "newest": "Newest first",
    "oldest": "Oldest first",
    "relevance": "Relevance (search string)",
    "random": "Random sample",
}
_MAX_SAMPLE = 10_000

try:  # single source of truth is Biblium
    from biblium.openalex_api import (  # noqa: PLC0415
        MAX_SAMPLE, SORT_LABELS, SORT_OPTIONS,
    )
    SORT_OPTIONS = dict(SORT_OPTIONS)
    SORT_LABELS = dict(SORT_LABELS)
except Exception:  # noqa: BLE001 - Biblium absent or older than 2.19.1
    SORT_OPTIONS, SORT_LABELS, MAX_SAMPLE = dict(_SORT_OPTIONS), dict(_SORT_LABELS), _MAX_SAMPLE

#: Ordering used when a stored workflow has no ordering setting. With a search
#: string this is what OpenAlex returned before the option existed.
DEFAULT_SORT = "relevance"
#: Label of the "no secondary criterion" entry.
NO_SECONDARY = "(none)"


def sort_keys() -> List[str]:
    """Ordering keys in display order."""
    return list(SORT_OPTIONS)


def sort_label(key: str) -> str:
    return SORT_LABELS.get(key, key)


def secondary_keys() -> List[str]:
    """Keys usable as a tie-breaker (everything except relevance and random)."""
    return [k for k in SORT_OPTIONS if k not in ("relevance", "random")]


def _field(value: str) -> str:
    return value.split(":", 1)[0]


def sort_value(primary: Optional[str], secondary: Optional[str] = None,
               has_search: bool = True) -> str:
    """Return the OpenAlex ``sort`` value for the chosen ordering.

    ``primary`` and ``secondary`` are ``SORT_OPTIONS`` keys (a raw OpenAlex
    value such as ``"fwci:desc"`` is passed through). ``"random"`` is returned
    as is and means seeded random sampling. Relevance needs a search string;
    without one it falls back to most cited first, as in Biblium. A secondary
    criterion on a different field is appended after a comma; it is ignored
    for random sampling and when it repeats the primary field.
    """
    key = (primary or DEFAULT_SORT).strip()
    value = SORT_OPTIONS.get(key, key)
    if value == "random":
        return "random"
    if value.startswith("relevance_score") and not has_search:
        value = SORT_OPTIONS["most_cited"]
    if secondary and secondary != NO_SECONDARY:
        second = SORT_OPTIONS.get(secondary.strip(), secondary.strip())
        if (second != "random"
                and not (second.startswith("relevance_score") and not has_search)
                and _field(second) not in {_field(v) for v in value.split(",")}):
            value = f"{value},{second}"
    return value


def page_params(value: str, n_wanted: int, got: int, cursor: Optional[str],
                page: int, per_page: int = 200, seed: int = 42) -> Dict[str, Any]:
    """Request parameters for the next page of results.

    Sorted queries use cursor pagination. Random sampling uses OpenAlex
    ``sample`` with a fixed ``seed`` and numbered pages, because ``sample``
    cannot be combined with a cursor; the seed makes the sample repeatable.
    """
    if value == "random":
        # Numbered pages are offsets of ``per_page`` records, so the page size
        # must stay constant; the caller discards any surplus on the last page.
        return {"sample": min(n_wanted, MAX_SAMPLE), "seed": seed,
                "per_page": per_page, "page": page}
    size = max(1, min(per_page, n_wanted - got))
    return {"sort": value, "per_page": size, "cursor": cursor or "*"}


def describe_sort(value: str) -> str:
    """Short human-readable description of a ``sort_value`` result."""
    if value == "random":
        return "random sample (seeded)"
    names = {v: SORT_LABELS.get(k, k).lower() for k, v in SORT_OPTIONS.items()}
    return ", then ".join(names.get(part, part) for part in value.split(","))


# -----------------------------------------------------------------------------
# OpenAlex API key
# -----------------------------------------------------------------------------

OPENALEX_KEY_ENV = "OPENALEX_API_KEY"
OPENALEX_KEY_URL = "https://openalex.org/settings/api"
OPENALEX_KEY_HINT = (
    "OpenAlex requires a free API key (since February 2026). Create an "
    f"account at openalex.org, copy the key from {OPENALEX_KEY_URL} and "
    "enter it in the 'OpenAlex API key' field."
)
_CREDENTIAL_SERVICE = "OpenAlex"


def stored_openalex_key() -> str:
    """Key kept in the system credential store (through Orange), or ''."""
    try:
        from Orange.widgets.credentials import CredentialManager  # noqa: PLC0415
        return (CredentialManager(_CREDENTIAL_SERVICE).api_key or "").strip()
    except Exception:  # noqa: BLE001 - no Orange, no keyring backend, ...
        return ""


def store_openalex_key(key: str) -> bool:
    """Save (or, for an empty key, remove) the key in the credential store.

    The key is kept outside Orange's widget settings on purpose: settings are
    written into workflow files, which are routinely shared.
    """
    try:
        from Orange.widgets.credentials import CredentialManager  # noqa: PLC0415
        manager = CredentialManager(_CREDENTIAL_SERVICE)
        key = (key or "").strip()
        if key:
            manager.api_key = key
        else:
            try:
                del manager.api_key
            except Exception:  # noqa: BLE001 - nothing was stored
                pass
        return True
    except Exception:  # noqa: BLE001
        return False


def openalex_key(explicit: Optional[str] = None) -> str:
    """The key to use: the one given, else the environment variable, else
    the stored one. Returns '' when none is available."""
    key = (explicit or "").strip()
    if key:
        return key
    key = os.environ.get(OPENALEX_KEY_ENV, "").strip()
    return key or stored_openalex_key()


def openalex_headers(key: Optional[str]) -> Dict[str, str]:
    """Request headers carrying the key (empty when there is no key)."""
    key = (key or "").strip()
    return {"Authorization": f"Bearer {key}"} if key else {}


def openalex_auth_error(status_code: int, has_key: bool) -> Optional[str]:
    """Message for an authentication failure, or None for other statuses."""
    if status_code not in (401, 403):
        return None
    if has_key:
        return (f"OpenAlex rejected the API key (HTTP {status_code}). Check "
                f"the key at {OPENALEX_KEY_URL}; the free plan also has a "
                "daily usage limit.")
    return f"HTTP {status_code}: {OPENALEX_KEY_HINT}"


#: Standard column -> names under which some databases deliver the same field.
#: Web of Science, for one, arrives without "Authors" and "Abstract": Biblium
#: names its AU field "Authors or Inventors" and AB "Abstract / BHTD Critical
#: Abstract", and widgets that look for the standard names find nothing.
STANDARD_COLUMN_ALIASES: Dict[str, List[str]] = {
    "Authors": ["Authors or Inventors", "Author full names", "Author Full Names", "AU", "AF"],
    "Abstract": ["Abstract / BHTD Critical Abstract", "AB"],
    "Title": ["Article Title", "TI"],
    "Source title": ["Source Title", "SO"],
    "Year": ["Publication Year", "PY"],
    "Cited by": ["Times Cited Count", "Times Cited, All Databases", "TC"],
    "Author Keywords": ["Author Keywords; Descriptors", "DE"],
    "Index Keywords": ["Keywords; Identifying Codes", "Keywords Plus", "ID"],
    "References": ["Cited References", "CR"],
    "Document Type": ["DT"],
}


def add_standard_columns(df):
    """Add the standard column names a table lacks, as copies of the columns
    that hold the same field under another name. Existing columns are left
    untouched. Returns the (same) table and the list of columns added."""
    added = []
    if df is None:
        return df, added
    for standard, aliases in STANDARD_COLUMN_ALIASES.items():
        if standard in df.columns:
            continue
        for alias in aliases:
            if alias in df.columns and df[alias].notna().any():
                df[standard] = df[alias]
                added.append(standard)
                break
    return df, added


def parse_reference_work(work: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    """Id and the details Biblium's reference-diversity analysis needs
    (year, source, field, topic, country) from one OpenAlex work record."""
    work_id = str(work.get("id") or "").rsplit("/", 1)[-1]
    loc = work.get("primary_location") or {}
    source = (loc.get("source") or {}).get("display_name") or ""
    topic = work.get("primary_topic") or {}
    field = (topic.get("field") or {}).get("display_name") or ""
    country = ""
    for auth in work.get("authorships") or []:
        insts = auth.get("institutions") or []
        if insts and insts[0].get("country_code"):
            country = insts[0]["country_code"]
            break
    return work_id, {"year": work.get("publication_year") or 0, "source": source,
                     "field": field, "topic": topic.get("display_name") or "",
                     "country": country}


def openalex_work_ids(value) -> List[str]:
    """OpenAlex work identifiers found in a cell, as W123 (capital W, no
    address), in order and without repeats. Works whatever separates them:
    '|', ';', ',', or a list written out with brackets and quotes."""
    import re
    if value is None or (isinstance(value, float) and value != value):
        return []
    if isinstance(value, (list, tuple, set)):
        value = " ".join(str(v) for v in value)
    out: List[str] = []
    seen = set()
    for m in re.finditer(r"(?<![A-Za-z0-9])[Ww](\d+)(?![A-Za-z0-9])", str(value)):
        work = "W" + m.group(1)
        if work not in seen:
            seen.add(work)
            out.append(work)
    return out


def fetch_reference_details(reference_ids, max_refs: int = 100, verbose: bool = False,
                            api_key: Optional[str] = None, get=None,
                            report: Optional[Dict[str, Any]] = None
                            ) -> Dict[str, Dict[str, Any]]:
    """Details of referenced works from OpenAlex, sent with the API key.

    A replacement for ``biblium.reference_diversity.fetch_reference_details_openalex``
    (same arguments and result), which sends no key and therefore gets no
    answer since OpenAlex made the key compulsory. A refused request raises
    RuntimeError with an explanation instead of returning nothing.
    """
    import time
    if get is None:
        import requests
        get = requests.get
    key = openalex_key(api_key)
    ids: List[str] = []
    for r in list(reference_ids)[:max_refs]:
        ids += openalex_work_ids(r)
    ids = list(dict.fromkeys(ids))
    out: Dict[str, Dict[str, Any]] = {}
    if report is not None:
        report["asked"] = report.get("asked", 0) + len(ids)
        report.setdefault("failed", {})
        report["key"] = bool(key)
    for i in range(0, len(ids), 50):
        batch = ids[i:i + 50]
        url = ("https://api.openalex.org/works?filter=openalex_id:" + "|".join(batch)
               + f"&per-page={len(batch)}"
               + "&select=id,publication_year,primary_location,primary_topic,authorships")
        response = None
        for attempt in range(3):            # wait and retry when asked to slow down
            response = get(url, headers=openalex_headers(key), timeout=30)
            if response.status_code != 429:
                break
            time.sleep(2 * (attempt + 1))
        auth_error = openalex_auth_error(response.status_code, bool(key))
        if auth_error:
            raise RuntimeError(auth_error)
        if response.status_code == 200:
            for work in response.json().get("results", []):
                work_id, details = parse_reference_work(work)
                if work_id:
                    out[work_id] = details
        elif report is not None:
            code = f"HTTP {response.status_code}"
            report["failed"][code] = report["failed"].get(code, 0) + 1
        time.sleep(0.1)
    if report is not None:
        report["received"] = report.get("received", 0) + len(out)
    return out


# -----------------------------------------------------------------------------
# Stopword categories
# -----------------------------------------------------------------------------

def read_stopword_categories(path: str) -> Dict[str, List[str]]:
    """Categories of the sheet "specific" of a Biblium stopwords file, as
    {category: [words]} in the order of the file; {} when the file has no
    such sheet. The first column holds the category, the second the word
    (columns named Category and Stopword/Word/Term are recognised)."""
    import pandas as pd
    try:
        sheet = pd.read_excel(path, sheet_name="specific")
    except Exception:  # noqa: BLE001 - no such file or sheet
        return {}
    if sheet.shape[1] < 2:
        return {}
    cat_col = "Category" if "Category" in sheet.columns else sheet.columns[0]
    word_col = next((c for c in ("Stopword", "Word", "Term") if c in sheet.columns), None)
    if word_col is None:
        word_col = next(c for c in sheet.columns if c != cat_col)
    out: Dict[str, List[str]] = {}
    for cat, word in zip(sheet[cat_col], sheet[word_col]):
        if pd.isna(cat) or pd.isna(word):
            continue
        out.setdefault(str(cat).strip(), []).append(str(word).strip().lower())
    return out


# -----------------------------------------------------------------------------
# Synonyms from a file
# -----------------------------------------------------------------------------

def read_synonyms(path: str) -> List[Tuple[str, str]]:
    """Pairs (term, replacement) from a file prepared by the user.

    A spreadsheet (.xlsx, .xls) or a .csv file has the term in its first
    column and the replacement in the second; a header row is recognised by
    the words old/new, term/replacement, from/to, keyword/synonym and
    skipped. Any other file is read as text with one pair per line,
    ``term=replacement`` (also ``term;replacement`` or a tab between them).
    Empty lines, lines starting with # and incomplete pairs are ignored.
    """
    header_words = {"old", "new", "term", "replacement", "from", "to", "keyword",
                    "synonym", "original", "replace", "variant", "canonical"}
    pairs: List[Tuple[str, str]] = []
    low = path.lower()
    if low.endswith((".xlsx", ".xls", ".csv")):
        import pandas as pd
        if low.endswith(".csv"):
            table = pd.read_csv(path, header=None, dtype=str, sep=None, engine="python")
        else:
            table = pd.read_excel(path, header=None, dtype=str)
        rows = [(r[0], r[1]) for r in table.itertuples(index=False) if len(r) >= 2]
    else:
        rows = []
        with open(path, encoding="utf-8-sig") as handle:
            for line in handle:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                for sep in ("=", "\t", ";"):
                    if sep in line:
                        old, new = line.split(sep, 1)
                        rows.append((old, new))
                        break
    for i, (old, new) in enumerate(rows):
        old = "" if old is None else str(old).strip()
        new = "" if new is None else str(new).strip()
        if not old or not new or old.lower() == "nan" or new.lower() == "nan":
            continue
        if i == 0 and old.lower() in header_words and new.lower() in header_words:
            continue
        pairs.append((old, new))
    return pairs


def merge_synonyms_text(text: str, pairs: Sequence[Tuple[str, str]]) -> str:
    """The synonyms box (one ``term=replacement`` per line) with ``pairs``
    added; a term that is already there keeps its line."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    have = {ln.split("=", 1)[0].strip().lower() for ln in lines if "=" in ln}
    for old, new in pairs:
        if old.lower() not in have:
            lines.append(f"{old} = {new}")
            have.add(old.lower())
    return "\n".join(lines)


# -----------------------------------------------------------------------------
# Open-access PDFs
# -----------------------------------------------------------------------------

def first_author_surname(authors) -> str:
    """Surname of the first author of an author field ("Lang, XN; Li, L",
    "Lang X.; Li L.", "Xiaona Lang|Lu Li"); '' when there is none."""
    if authors is None:
        return ""
    text = str(authors).strip()
    if not text or text.lower() in ("nan", "none"):
        return ""
    for sep in ("||", "|", ";"):
        if sep in text:
            text = text.split(sep)[0].strip()
            break
    if "," in text:                      # "Lang, XN"
        return text.split(",")[0].strip()
    parts = text.split()
    if len(parts) > 1 and (len(parts[-1].replace(".", "")) <= 3 and parts[-1].replace(".", "").isupper()):
        return " ".join(parts[:-1])      # "Lang X." / "van Raan A.F.J."
    return parts[-1] if parts else ""    # "Xiaona Lang"


def pdf_file_name(author, year, title, used=None, max_length: int = 110) -> str:
    """File name "Surname_Year_Title.pdf" that is valid on Windows, macOS and
    Linux and not yet in ``used`` (a set of lower-case names, updated here)."""
    def clean(text):
        text = re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", str(text or ""))
        return re.sub(r"\s+", " ", text).strip(" .")

    surname = clean(first_author_surname(author))
    try:
        year_text = str(int(float(year)))
    except (TypeError, ValueError):
        year_text = ""
    parts = [p for p in (surname, year_text, clean(title)) if p]
    stem = ("_".join(parts) or "document")[:max_length].rstrip(" ._")
    name, n = f"{stem}.pdf", 1
    if used is not None:
        while name.lower() in used:
            n += 1
            name = f"{stem} ({n}).pdf"
        used.add(name.lower())
    return name


def download_pdf(url: str, path: str, get=None, timeout: int = 60) -> Tuple[bool, str]:
    """Save the PDF at ``url`` to ``path``. Returns (True, "") or (False, why).
    A page that is not a PDF (a landing page, a log-in form) is not saved."""
    if not url:
        return False, "no PDF link"
    if get is None:
        import requests
        get = requests.get
    try:
        response = get(url, timeout=timeout,
                       headers={"User-Agent": "Orange3-Biblium (open-access PDF download)"})
    except Exception as exc:  # noqa: BLE001
        return False, f"{type(exc).__name__}"
    if response.status_code != 200:
        return False, f"HTTP {response.status_code}"
    content = response.content or b""
    if not content[:1024].lstrip().startswith(b"%PDF"):
        return False, "the link does not lead to a PDF file"
    with open(path, "wb") as handle:
        handle.write(content)
    return True, ""


def pdf_urls_of_work(work: Dict[str, Any]) -> List[str]:
    """All PDF links OpenAlex lists for a work, the best open-access copy
    first, without repeats."""
    urls: List[str] = []
    places = [work.get("best_oa_location"), work.get("primary_location")]
    places += list(work.get("locations") or [])
    for place in places:
        url = (place or {}).get("pdf_url")
        if url and url not in urls:
            urls.append(url)
    return urls


def unpaywall_pdf_urls(doi: str, email: str, get=None, timeout: int = 30) -> List[str]:
    """PDF links Unpaywall lists for a DOI ([] when it knows none or cannot be
    reached). Unpaywall is free and asks only for an e-mail address."""
    doi = str(doi or "").strip()
    email = str(email or "").strip()
    if not doi or "@" not in email:
        return []
    if get is None:
        import requests
        get = requests.get
    try:
        response = get(f"https://api.unpaywall.org/v2/{doi}", params={"email": email},
                       timeout=timeout)
        if response.status_code != 200:
            return []
        data = response.json() or {}
    except Exception:  # noqa: BLE001
        return []
    urls: List[str] = []
    for place in [data.get("best_oa_location")] + list(data.get("oa_locations") or []):
        url = (place or {}).get("url_for_pdf")
        if url and url not in urls:
            urls.append(url)
    return urls


def download_pdfs(items, folder: str, progress=None, stop=None, get=None) -> List[Dict[str, Any]]:
    """Download open-access PDFs into ``folder``.

    ``items`` are dicts with "url" and, for the file name, "author", "year"
    and "title". Returns one dict per item with "file" (name, '' on failure)
    and "status" ("saved", "already there" or the reason of the failure).
    Files that exist are not downloaded again.
    """
    os.makedirs(folder, exist_ok=True)
    used = set()
    out = []
    items = list(items)
    for i, item in enumerate(items):
        if stop is not None and stop():
            break
        name = pdf_file_name(item.get("author"), item.get("year"), item.get("title"), used)
        path = os.path.join(folder, name)
        if os.path.exists(path) and os.path.getsize(path) > 0:
            out.append({"file": name, "status": "already there"})
        else:
            # the best link first, then the other open-access copies, then
            # (with an e-mail address) the copies Unpaywall knows about
            urls = [u for u in [item.get("url")] + list(item.get("urls") or []) if u]
            ok, why = False, "no PDF link"
            tried = set()
            for url in urls:
                if url in tried:
                    continue
                tried.add(url)
                ok, why = download_pdf(url, path, get=get)
                if ok:
                    break
            if not ok and item.get("doi") and item.get("email"):
                for url in unpaywall_pdf_urls(item["doi"], item["email"], get=get):
                    if url in tried:
                        continue
                    tried.add(url)
                    ok, why = download_pdf(url, path, get=get)
                    if ok:
                        break
            out.append({"file": name if ok else "", "status": "saved" if ok else why})
        if progress is not None:
            progress(i + 1, len(items))
    return out


# -----------------------------------------------------------------------------
# Domain datasets (the catalogue of biblium.datasets)
# -----------------------------------------------------------------------------

DATASET_DIR_ENV = "ORANGEBIB_DATASET_DIR"


def dataset_cache_dir() -> str:
    """Folder for downloaded datasets (not created by this call).

    Downloads go to the user's home folder rather than into the installed
    Biblium package, which is often read-only and is replaced on upgrade.
    """
    return os.environ.get(DATASET_DIR_ENV) or os.path.join(
        os.path.expanduser("~"), ".orange3-biblium", "datasets")


def _dataset_module():
    try:
        from biblium import datasets  # noqa: PLC0415
        return datasets if hasattr(datasets, "DATASETS") else None
    except Exception:  # noqa: BLE001 - Biblium absent or older than 2.19.1
        return None


def dataset_file(name: str) -> Optional[str]:
    """Path of a dataset that is already on this computer, or None."""
    module = _dataset_module()
    folders = [dataset_cache_dir()]
    if module is not None:
        folders.insert(0, module.DATA_DIR)
    for folder in folders:
        for ext in (".csv.gz", ".csv"):
            path = os.path.join(folder, name + ext)
            if os.path.exists(path):
                return path
    return None


def dataset_catalogue() -> List[Dict[str, Any]]:
    """The catalogue as a list of dicts, in catalogue order.

    Keys: ``name``, ``domain``, ``title``, ``description``, ``kind``
    ("topic" or "journal"), ``n`` (records) and ``available`` (True when the
    file is already on this computer). Empty when Biblium has no catalogue.
    """
    module = _dataset_module()
    if module is None:
        return []
    return [{"name": s.name, "domain": s.domain, "title": s.title,
             "description": s.description, "kind": s.kind, "n": s.n,
             "available": dataset_file(s.name) is not None}
            for s in module.DATASETS.values()]


def dataset_domains() -> List[str]:
    """Domains of the catalogue, in catalogue order."""
    seen: List[str] = []
    for entry in dataset_catalogue():
        if entry["domain"] not in seen:
            seen.append(entry["domain"])
    return seen


def download_dataset(name: str, api_key: Optional[str] = None,
                     fetch_json=None) -> str:
    """Download a catalogue dataset from OpenAlex into the cache; return its path.

    The query, ordering and file layout are Biblium's own
    (``biblium.datasets.fetch_dataset``); only the HTTP request is made here,
    so that the OpenAlex API key is sent. ``fetch_json(url)`` can be supplied
    for tests.
    """
    module = _dataset_module()
    if module is None:
        raise RuntimeError(
            f"The dataset catalogue needs biblium>={MIN_BIBLIUM} "
            f"(installed: {biblium_version() or 'none'}).")
    if name not in module.DATASETS:
        raise KeyError(f"Unknown dataset {name!r}")
    key = openalex_key(api_key)
    if fetch_json is None:
        import requests  # noqa: PLC0415

        headers = {"User-Agent": "orange3-biblium"}
        headers.update(openalex_headers(key))

        def fetch_json(url):
            response = requests.get(url, headers=headers, timeout=60)
            auth_error = openalex_auth_error(response.status_code, bool(key))
            if auth_error:
                raise RuntimeError(auth_error)
            response.raise_for_status()
            return response.json()

    existing = dataset_file(name)
    if existing:
        return existing

    received = [0]

    def counting_fetch(url):
        data = fetch_json(url)
        received[0] += len((data or {}).get("results") or [])
        return data

    folder = dataset_cache_dir()
    os.makedirs(folder, exist_ok=True)
    path = module.fetch_dataset(name, out_dir=folder, fetch_json=counting_fetch,
                                verbose=False)
    if received[0] == 0:
        # Do not keep an empty file: it would be taken for the dataset.
        try:
            os.remove(path)
        except OSError:
            pass
        raise RuntimeError(f"OpenAlex returned no records for {name!r}")
    return path


# -----------------------------------------------------------------------------
# Combining exports from several databases
# -----------------------------------------------------------------------------

#: Label shown in the widget -> Biblium database key.
MERGE_DATABASES: Dict[str, str] = {
    "Scopus": "scopus",
    "Web of Science": "wos",
    "OpenAlex": "oa",
    "PubMed": "pubmed",
    "Dimensions": "dimensions",
    "Lens.org": "lens",
}
#: Label -> ``key`` argument of ``combine_databases``.
MATCH_KEYS: Dict[str, str] = {
    "DOI": "doi",
    "DOI, then title for records without DOI": "doi_title",
    "Title": "title",
}
#: Label -> ``columns`` argument of ``combine_databases``.
COLUMN_POLICIES: Dict[str, str] = {
    "All columns (union)": "union",
    "Only columns shared by all sources (intersection)": "intersection",
}


def version_tuple(version: Optional[str]) -> Tuple[int, ...]:
    """``"2.19.1"`` -> ``(2, 19, 1)``; non-numeric suffixes are ignored."""
    parts = []
    for piece in str(version or "").split("."):
        m = re.match(r"\d+", piece)
        if not m:
            break
        parts.append(int(m.group()))
    return tuple(parts)


def biblium_version() -> Optional[str]:
    """Installed Biblium version, or None when Biblium cannot be imported."""
    try:
        import biblium  # noqa: PLC0415
    except Exception:  # noqa: BLE001
        return None
    return getattr(biblium, "__version__", None)


def biblium_is_current(version: Optional[str] = None) -> bool:
    """True when the installed Biblium is at least ``MIN_BIBLIUM``."""
    if version is None:
        version = biblium_version()
    return bool(version) and version_tuple(version) >= version_tuple(MIN_BIBLIUM)


def guess_database(path: str) -> Optional[str]:
    """Guess the ``MERGE_DATABASES`` label of an export from its file name.

    Only the file name and extension are inspected, so the result is a
    starting value for the user to confirm, not a detection.
    """
    name = os.path.basename(str(path)).lower()
    ext = os.path.splitext(name)[1]
    hints = [
        ("Scopus", ("scopus",)),
        ("Web of Science", ("wos", "savedrecs", "web of science", "webofscience")),
        ("OpenAlex", ("openalex", "open alex", "open_alex", "works-")),
        ("PubMed", ("pubmed", "medline")),
        ("Dimensions", ("dimensions",)),
        ("Lens.org", ("lens",)),
    ]
    for label, words in hints:
        if any(w in name for w in words):
            return label
    if ext == ".nbib":
        return "PubMed"
    if ext == ".txt":
        return "Web of Science"
    return None


def combine_sources(sources: Sequence[Tuple[Any, str]], key: str = "doi",
                    columns: str = "union", **kwargs):
    """Combine and de-duplicate exports from several databases.

    ``sources`` is a list of ``(path_or_DataFrame, database)`` pairs, where
    ``database`` is a Biblium key (``"scopus"``, ``"wos"``, ``"oa"``, ...) or
    a ``MERGE_DATABASES`` label. Returns ``(merged, report)`` exactly as
    ``biblium.merge.combine_databases`` does: the merged frame uses the
    Scopus-like column names and the ``"; "`` separator, and carries the
    provenance columns ``Source DB``, ``N sources``, ``Merge key`` and
    ``Match type``.
    """
    pairs = [(item, MERGE_DATABASES.get(db, db)) for item, db in sources]
    if len(pairs) < 2:
        raise ValueError("Select at least two sources to combine")
    if any(not db for _, db in pairs):
        raise ValueError("Choose the database of every source")
    try:
        from biblium.merge import combine_databases  # noqa: PLC0415
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            f"Combining databases needs biblium>={MIN_BIBLIUM} "
            f"(installed: {biblium_version() or 'none'}). "
            f"Upgrade with: pip install -U biblium"
        ) from exc
    return combine_databases(_one_source_per_database(pairs), key=key, columns=columns, **kwargs)


def _one_source_per_database(pairs):
    """Several files of the same database (a search exported in parts, or two
    searches) are put together first, so that every database enters the
    comparison once and the report counts its records as one source."""
    grouped: Dict[str, List[Any]] = {}
    for item, db in pairs:
        grouped.setdefault(db, []).append(item)
    if all(len(items) == 1 for items in grouped.values()):
        return pairs
    import pandas as pd
    out = []
    for db, items in grouped.items():
        if len(items) == 1:
            out.append((items[0], db))
            continue
        frames = []
        for item in items:
            if isinstance(item, pd.DataFrame):
                frames.append(item)
            else:
                from biblium import readbib  # noqa: PLC0415
                frames.append(readbib.read_bibfile(str(item), db))
        out.append((pd.concat(frames, ignore_index=True, sort=False), db))
    return out


def merge_summary(report: Dict[str, Any]) -> str:
    """One-paragraph summary of a ``combine_databases`` report."""
    n_input = report.get("n_input", {})
    per_source = ", ".join(f"{db}: {n:,}" for db, n in n_input.items())
    text = (f"{report.get('n_input_total', 0):,} records from {len(n_input)} sources "
            f"({per_source}) → {report.get('n_output', 0):,} unique; "
            f"{report.get('n_removed', 0):,} duplicates merged")
    no_key = report.get("n_without_key", 0)
    if no_key:
        text += f"; {no_key:,} records had no matching key and were kept as they are"
    dropped = report.get("columns_dropped") or []
    if dropped:
        text += f"; {len(dropped)} source-specific columns dropped"
    return text + "."
