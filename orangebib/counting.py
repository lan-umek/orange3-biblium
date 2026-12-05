"""Counting helpers shared by widgets; free of Orange and Qt so that they can
be tested on their own (the pattern of ``statsafe.py`` and ``sources.py``)."""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import pandas as pd

AUTHOR_KEYWORD_COLUMNS = ["Author Keywords", "Author keywords", "author_keywords", "DE"]
INDEX_KEYWORD_COLUMNS = ["Index Keywords", "Index keywords", "index_keywords", "ID",
                         "Indexed Keywords", "Keywords Plus"]
ALL_KEYWORD_COLUMNS = ["All Keywords", "Keywords", "keywords", "Processed Keywords"]
YEAR_COLUMNS = ["Year", "Publication Year", "publication_year", "PY", "oa_publication_year"]

#: Values that stand for "nothing here" in exports and must not be counted.
PLACEHOLDERS = {"", "undefined", "nan", "none", "null", "n/a", "na", "[no title captured]",
                "no title captured", "unknown", "[anonymous]", "anonymous"}


def is_placeholder(value) -> bool:
    """True for empty values and for the placeholders databases write instead."""
    if value is None:
        return True
    text = str(value).strip().strip(".,;").lower()
    return text in PLACEHOLDERS


def first_column(columns: Iterable[str], candidates: Sequence[str]) -> Optional[str]:
    present = set(columns)
    for name in candidates:
        if name in present:
            return name
    return None


def _split(value, separators=("; ", ";", "|")) -> List[str]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    text = str(value)
    for sep in separators:
        if sep in text:
            return [p.strip() for p in text.split(sep) if p.strip()]
    return [text.strip()] if text.strip() else []


def combine_keywords(df: pd.DataFrame) -> Optional[pd.Series]:
    """Author and index keywords of every document as one '; '-separated field.

    Returns None when the table has neither kind of keywords. With one kind
    only, that kind is returned; with both, their union without repeats
    (compared case-insensitively, first spelling kept).
    """
    cols = [c for c in (first_column(df.columns, AUTHOR_KEYWORD_COLUMNS),
                        first_column(df.columns, INDEX_KEYWORD_COLUMNS)) if c]
    if not cols:
        return None

    def union(row) -> str:
        seen, out = set(), []
        for c in cols:
            for kw in _split(row[c]):
                key = kw.lower()
                if key not in seen and not is_placeholder(kw):
                    seen.add(key)
                    out.append(kw)
        return "; ".join(out)

    return df[cols].apply(union, axis=1)


def entity_growth(doc_items: Sequence[Iterable[str]], years: Sequence,
                  window: int = 3) -> Tuple[Dict[str, Tuple[int, int, float]], Tuple[int, int, int, int]]:
    """Documents per entity in the last ``window`` years and in the ``window``
    years before, and the change between the two in per cent.

    Returns ``(table, (prev_from, prev_to, recent_from, recent_to))`` where
    ``table[entity] = (previous, recent, growth)``; growth is NaN when the
    entity has no documents in the earlier period. Raises ValueError when the
    data have no usable years.
    """
    yrs = pd.to_numeric(pd.Series(list(years)), errors="coerce")
    if yrs.notna().sum() == 0:
        raise ValueError("no publication years")
    last = int(yrs.max())
    recent_from, prev_from = last - window + 1, last - 2 * window + 1
    table: Dict[str, List[int]] = {}
    for items, year in zip(doc_items, yrs):
        if pd.isna(year):
            continue
        year = int(year)
        slot = 1 if year >= recent_from else (0 if year >= prev_from else None)
        if slot is None:
            continue
        for item in set(items):
            table.setdefault(item, [0, 0])[slot] += 1
    out = {}
    for item, (prev, recent) in table.items():
        growth = (recent - prev) / prev * 100.0 if prev else float("nan")
        out[item] = (prev, recent, growth)
    return out, (prev_from, recent_from - 1, recent_from, last)


def to_years(values) -> pd.Series:
    """Publication years as numbers, whatever form the column arrived in.

    Accepts numbers, text ("2015", "2015.0", "2015-03-01") and Orange time
    values, which are seconds since 1970. Unreadable values become NaN.
    """
    s = pd.Series(list(values))
    num = pd.to_numeric(s, errors="coerce")
    text = s.astype(str).str.extract(r"((?:1[5-9]|20)\d{2})", expand=False)
    num = num.where(num.notna(), pd.to_numeric(text, errors="coerce"))
    # Orange time values (seconds since 1970), e.g. 1420070400 for 2015.
    # 1970 itself is 0 seconds, so small values other than plausible years
    # are left alone.
    epoch = num.abs() >= 1e7
    if epoch.any():
        num = num.astype(float)
        num[epoch] = pd.to_datetime(num[epoch], unit="s", errors="coerce").dt.year.astype(float)
    return num


# ----------------------------------------------------------------------------
# Labels that different databases write differently (used by Benchmarking)
# ----------------------------------------------------------------------------

#: Document types of Scopus, Web of Science and others -> the OpenAlex type.
DOCTYPE_TO_OPENALEX = {
    "article": "article", "journal article": "article", "research article": "article",
    "conference paper": "article", "proceedings paper": "article",
    "conference article": "article", "data paper": "article", "article in press": "article",
    "early access": "article", "short survey": "review", "review": "review",
    "review article": "review", "book chapter": "book-chapter", "book-chapter": "book-chapter",
    "chapter": "book-chapter", "book": "book", "monograph": "book",
    "editorial": "editorial", "editorial material": "editorial", "letter": "letter",
    "erratum": "erratum", "correction": "erratum", "note": "other", "preprint": "preprint",
    "posted-content": "preprint", "dissertation": "dissertation", "thesis": "dissertation",
    "dataset": "dataset", "report": "report", "retracted": "retraction",
    "retraction": "retraction", "paratext": "paratext", "peer-review": "peer-review",
    "reference-entry": "reference-entry", "other": "other",
}

SDG_NAMES = {
    1: "No Poverty", 2: "Zero Hunger", 3: "Good Health and Well-being",
    4: "Quality Education", 5: "Gender Equality", 6: "Clean Water and Sanitation",
    7: "Affordable and Clean Energy", 8: "Decent Work and Economic Growth",
    9: "Industry, Innovation and Infrastructure", 10: "Reduced Inequalities",
    11: "Sustainable Cities and Communities", 12: "Responsible Consumption and Production",
    13: "Climate Action", 14: "Life Below Water", 15: "Life on Land",
    16: "Peace, Justice and Strong Institutions", 17: "Partnerships for the Goals",
}


def _squash(text) -> str:
    return "".join(ch for ch in str(text).lower() if ch.isalnum())


_SDG_BY_NAME = {_squash(name): num for num, name in SDG_NAMES.items()}
_SDG_BY_NAME.update({_squash("Life in Land"): 15, _squash("Peace, justice, and strong institutions"): 16,
                     _squash("Industry, innovation, and infrastructure"): 9,
                     _squash("Good health and wellbeing"): 3})


def normalize_doctype(value) -> Optional[str]:
    """The OpenAlex document type for a type label of any database; a label
    that is not known is returned in lower case. None for empty values."""
    if is_placeholder(value):
        return None
    text = str(value).strip().lower()
    first = text.split(";")[0].strip()          # WoS: "Article; Proceedings Paper"
    return DOCTYPE_TO_OPENALEX.get(text) or DOCTYPE_TO_OPENALEX.get(first) or first


def normalize_open_access(value) -> Optional[str]:
    """'Open access' or 'Closed access' for the many ways of saying it: a
    boolean, OpenAlex's oa status, or Scopus's list of open-access kinds.
    None when the value says nothing."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, bool):
        return "Open access" if value else "Closed access"
    text = str(value).strip().lower()
    if text in ("", "nan", "none", "unknown"):
        return None
    if text in ("true", "1", "1.0", "yes", "y", "open", "open access"):
        return "Open access"
    if text in ("false", "0", "0.0", "no", "n", "closed", "closed access"):
        return "Closed access"
    if any(k in text for k in ("gold", "green", "bronze", "hybrid", "diamond", "open access")):
        return "Open access"
    return "Closed access"


def sdg_number(label) -> Optional[int]:
    """Number of the Sustainable Development Goal named or numbered in
    ``label`` ("SDG 3", "SDG03", ".../sdg/3", "Good health and well-being")."""
    import re
    if label is None:
        return None
    text = str(label).strip()
    if not text:
        return None
    m = re.search(r"sdg[\s_/:-]*0?(\d{1,2})\b", text, re.I) or re.fullmatch(r"0?(\d{1,2})(?:\.0)?", text)
    if m and 1 <= int(m.group(1)) <= 17:
        return int(m.group(1))
    return _SDG_BY_NAME.get(_squash(text))


def sdg_counts(df: pd.DataFrame) -> Optional[Dict[str, int]]:
    """Documents per goal as {"SDG 1": n, ...}, from one-column-per-goal data
    (SDG01, "SDG 1", ...) or from a column listing the goals of each document
    (oa_sdgs and the like). None when the table has neither."""
    binary = {}
    for col in df.columns:
        num = sdg_number(col) if str(col).upper().startswith("SDG") else None
        if num is None or len(str(col)) > 6:
            continue
        s = df[col]
        vals = pd.to_numeric(s, errors="coerce")
        if vals.notna().any():
            count = int((vals.fillna(0) > 0).sum())
        else:
            count = int(s.astype(str).str.strip().str.lower().isin({"1", "true", "yes", "y", "t"}).sum())
        binary[num] = binary.get(num, 0) + count
    if binary:
        return {f"SDG {n}": binary[n] for n in sorted(binary)}
    for col in ("oa_sdgs", "SDG", "SDGs", "sdgs", "Sustainable Development Goals"):
        if col in df.columns:
            counts: Dict[int, int] = {}
            for value in df[col]:
                nums = {sdg_number(part) for part in _split(value, ("|", "; ", ";"))}
                for num in nums - {None}:
                    counts[num] = counts.get(num, 0) + 1
            if counts:
                return {f"SDG {n}": counts[n] for n in sorted(counts)}
    return None


# ----------------------------------------------------------------------------
# From entities (authors, sources, keywords ...) back to their documents
# ----------------------------------------------------------------------------

#: Words in the name of an entity column of a statistics table -> the document
#: columns in which such entities are found.
ENTITY_DOCUMENT_COLUMNS = [
    (("author keyword",), ["Author Keywords", "Processed Author Keywords", "DE"]),
    (("index keyword",), ["Index Keywords", "Keywords Plus", "ID"]),
    (("keyword",), ["Author Keywords", "Index Keywords", "All Keywords", "Keywords"]),
    (("author",), ["Authors", "Author full names", "AU"]),
    (("source", "journal"), ["Source title", "Journal", "SO", "Source"]),
    (("countr",), ["Countries of Authors", "Countries", "Country", "CA Country"]),
    (("affiliation", "institution"), ["Affiliations", "Affiliation", "C1"]),
    (("document type", "doctype"), ["Document Type", "DT"]),
    (("year",), ["Year", "Publication Year", "PY"]),
    (("reference",), ["References", "Cited References", "CR"]),
    (("subject", "area"), ["Subject Area", "Research Areas", "WC", "SC"]),
    (("sponsor", "fund"), ["Funding Sponsor", "Funding", "FU"]),
]


def _items(value) -> List[str]:
    return [i for i in _split(value, ("||", "|", "; ", ";")) if i]


def find_entity_column(df: pd.DataFrame, entity_names: Iterable[str],
                       entity_label: str = "") -> Optional[str]:
    """Column of the document table ``df`` that holds the entities named in
    ``entity_names`` (the rows of a statistics table whose entity column is
    called ``entity_label``).

    A column of the same name is taken first, then the columns usual for that
    kind of entity; the candidate in which most names occur wins. Without a
    hint from the name, all text columns are tried. None when no column
    contains any of the names.
    """
    names = {str(n).strip().lower() for n in entity_names if str(n).strip()}
    if not names:
        return None
    label = str(entity_label or "").strip().lower()
    candidates: List[str] = [c for c in df.columns if str(c).strip().lower() == label]
    for words, columns in ENTITY_DOCUMENT_COLUMNS:
        if any(w in label for w in words):
            candidates += [c for c in columns if c in df.columns and c not in candidates]
            break
    if not candidates:
        # every text column (pandas 3 calls their type "str", not "object")
        candidates = [c for c in df.columns
                      if not pd.api.types.is_numeric_dtype(df[c])
                      and not pd.api.types.is_bool_dtype(df[c])]
    sample = df.head(2000)
    best, best_hits = None, 0
    for col in candidates:
        found = set()
        for value in sample[col]:
            for item in _items(value):
                if item.lower() in names:
                    found.add(item.lower())
        if len(found) > best_hits:
            best, best_hits = col, len(found)
    return best


def rows_with_entities(values, entity_names: Iterable[str]) -> List[int]:
    """Positions of the documents whose field ``values`` (a column, possibly
    listing several items per document) contains any of ``entity_names``."""
    names = {str(n).strip().lower() for n in entity_names if str(n).strip()}
    rows = []
    for i, value in enumerate(values):
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value == value:
            items = [str(int(value)) if float(value).is_integer() else str(value)]
        else:
            items = _items(value)
        if any(item.lower() in names for item in items):
            rows.append(i)
    return rows


# ---------------------------------------------------------------------------
# Countries: single- and multi-country publications, country pairs
# ---------------------------------------------------------------------------

def split_countries(value) -> list:
    """Distinct countries of one document, in order of appearance."""
    import re
    if value is None or (isinstance(value, float) and value != value):
        return []
    out, seen = [], set()
    for part in re.split(r"\|\||\||;", str(value)):
        name = part.strip()
        if name and not is_placeholder(name) and name.lower() not in seen:
            seen.add(name.lower())
            out.append(name)
    return out


def country_collaboration(values):
    """From a column of per-document country lists: a table of countries with
    the number of single-country (SCP) and multi-country (MCP) publications
    and the MCP share, and a table of country pairs with the number of
    documents they share. Returns (countries, pairs) as DataFrames."""
    import pandas as pd
    from collections import Counter
    from itertools import combinations
    scp, mcp, pairs = Counter(), Counter(), Counter()
    for value in values:
        countries = split_countries(value)
        if len(countries) == 1:
            scp[countries[0]] += 1
        elif len(countries) > 1:
            for c in countries:
                mcp[c] += 1
            for a, b in combinations(sorted(countries), 2):
                pairs[(a, b)] += 1
    rows = []
    for c in set(scp) | set(mcp):
        total = scp[c] + mcp[c]
        rows.append({"Country": c, "Documents": total, "SCP": scp[c], "MCP": mcp[c],
                     "MCP share": round(mcp[c] / total, 3) if total else 0.0})
    countries_df = pd.DataFrame(rows, columns=["Country", "Documents", "SCP", "MCP", "MCP share"])
    if len(countries_df):
        countries_df = countries_df.sort_values(
            ["Documents", "Country"], ascending=[False, True]).reset_index(drop=True)
    pairs_df = pd.DataFrame(
        [{"Country 1": a, "Country 2": b, "Documents": n} for (a, b), n in pairs.items()],
        columns=["Country 1", "Country 2", "Documents"])
    if len(pairs_df):
        pairs_df = pairs_df.sort_values(
            ["Documents", "Country 1", "Country 2"],
            ascending=[False, True, True]).reset_index(drop=True)
    return countries_df, pairs_df


# ---------------------------------------------------------------------------
# Tests of differences between groups (Comparative Analysis)
# ---------------------------------------------------------------------------

def kruskal_wallis(samples) -> dict:
    """Kruskal-Wallis H test with the correction for ties. ``samples`` is a list
    of numeric sequences. Returns H, df, p (NaN without scipy), epsilon squared
    (effect size, 0-1) and n."""
    import numpy as np
    import pandas as pd
    clean = []
    for s in samples:
        a = pd.to_numeric(pd.Series(list(s)), errors="coerce").dropna().to_numpy(dtype=float)
        if len(a):
            clean.append(a)
    out = {"H": float("nan"), "df": 0, "p": float("nan"), "epsilon2": float("nan"),
           "n": int(sum(len(a) for a in clean)), "groups": len(clean)}
    if len(clean) < 2 or out["n"] < 3:
        return out
    values = np.concatenate(clean)
    n = len(values)
    ranks = pd.Series(values).rank(method="average").to_numpy()
    h, start = 0.0, 0
    for a in clean:
        r = ranks[start:start + len(a)]
        h += r.sum() ** 2 / len(a)
        start += len(a)
    h = 12.0 / (n * (n + 1)) * h - 3 * (n + 1)
    counts = pd.Series(values).value_counts().to_numpy(dtype=float)
    correction = 1.0 - float((counts ** 3 - counts).sum()) / (n ** 3 - n)
    if correction <= 0:                      # all values equal
        out.update(H=0.0, df=len(clean) - 1, p=1.0, epsilon2=0.0)
        return out
    h /= correction
    df = len(clean) - 1
    try:
        from scipy.stats import chi2
        p = float(chi2.sf(h, df))
    except Exception:  # noqa: BLE001
        p = float("nan")
    out.update(H=float(h), df=df, p=p, epsilon2=float(max(0.0, min(1.0, h / (n - 1)))))
    return out


def group_tests(df, group_col: str, groups=None, numeric_cols=None, max_columns: int = 20):
    """Kruskal-Wallis test of every numeric column across the groups of
    ``group_col``. A cell may list several groups (separated by ';' or '|');
    such a document counts in each of its groups. Returns a DataFrame with
    one row per variable, sorted by p-value, with Benjamini-Hochberg adjusted
    p-values."""
    import numpy as np
    import pandas as pd
    membership = df[group_col].map(split_countries)      # same splitting rules
    wanted = [str(g) for g in groups] if groups is not None else None
    if wanted is None:
        from collections import Counter
        wanted = [g for g, _ in Counter(x for items in membership for x in items).most_common(10)]
    lowered = {g.lower(): g for g in wanted}
    index = {g: [] for g in wanted}
    overlap = 0
    for pos, items in enumerate(membership):
        hits = [lowered[i.lower()] for i in items if i.lower() in lowered]
        overlap += len(hits) > 1
        for g in hits:
            index[g].append(pos)
    if numeric_cols is None:
        numeric_cols = []
        for c in df.columns:
            if c == group_col:
                continue
            s = pd.to_numeric(df[c], errors="coerce")
            if s.notna().sum() >= 0.5 * len(df) and s.nunique(dropna=True) > 2:
                numeric_cols.append(c)
        numeric_cols = numeric_cols[:max_columns]
    rows = []
    for c in numeric_cols:
        s = pd.to_numeric(df[c], errors="coerce").to_numpy(dtype=float)
        samples = [s[idx] for idx in index.values() if len(idx)]
        res = kruskal_wallis(samples)
        if res["groups"] < 2 or res["H"] != res["H"]:
            continue
        medians = {g: float(np.nanmedian(s[idx])) for g, idx in index.items()
                   if len(idx) and not np.all(np.isnan(s[idx]))}
        hi = max(medians, key=medians.get) if medians else ""
        lo = min(medians, key=medians.get) if medians else ""
        rows.append({"Variable": c, "Test": "Kruskal-Wallis", "H": round(res["H"], 3),
                     "df": res["df"], "p-value": res["p"], "p-adjusted": float("nan"),
                     "Epsilon squared": round(res["epsilon2"], 4), "N": res["n"],
                     "Highest median": f"{hi} ({medians[hi]:g})" if hi else "",
                     "Lowest median": f"{lo} ({medians[lo]:g})" if lo else ""})
    out = pd.DataFrame(rows, columns=["Variable", "Test", "H", "df", "p-value", "p-adjusted",
                                      "Epsilon squared", "N", "Highest median", "Lowest median"])
    if len(out) and out["p-value"].notna().all():
        p = out["p-value"].to_numpy(dtype=float)
        order = np.argsort(p)
        m = len(p)
        adj = np.empty(m)
        running = 1.0
        for rank_from_top, i in enumerate(order[::-1]):
            k = m - rank_from_top
            running = min(running, p[i] * m / k)
            adj[i] = running
        out["p-adjusted"] = adj
        out = out.sort_values("p-value").reset_index(drop=True)
    out.attrs["overlapping_documents"] = int(overlap)
    return out


# ---------------------------------------------------------------------------
# Which columns hold lists of entities (for network and co-occurrence widgets)
# ---------------------------------------------------------------------------

#: name fragments of columns that are never interesting as network entities
_NOT_ENTITY = ("year", "doi", "url", "link", "abstract", "title", "issn", "isbn", "eid",
               "pubmed", "orcid", "email", "e-mail", "address", "volume", "issue", "page",
               "counts_by_year", "citation_history", "cited by", "cited_by",
               "date", "language", "funding text", "_id", " id", "id(s)", "is_", "status",
               "ror", "abbreviat", "coden", "publisher", "editor", "type", "stage",
               "open access", "source", "journal", "conference", "correspond")
#: preferred order: the kinds of entity people actually map
#: (name fragment, rank); matched in this order, shown by rank
_ENTITY_ORDER = (("author keyword", 0), ("keyword", 1), ("countr", 5), ("author", 2),
                 ("concept", 3), ("topic", 3), ("field", 4), ("institution", 6),
                 ("affiliation", 6), ("reference", 7), ("sdg", 8), ("subject", 8))


def network_entity_columns(df, min_share: float = 0.15, sample: int = 500) -> list:
    """Columns of ``df`` that hold several entities per document (keywords,
    authors, countries, references, topics ...), the most useful first.

    A column qualifies when its name does not mark it as an identifier, a
    number, a date or free text, and at least ``min_share`` of its filled
    cells contain a list separator (';' or '|'). Year and journal columns,
    with one value per document, do not qualify."""
    import re
    import pandas as pd
    out = []
    for col in df.columns:
        name = str(col).strip().lower()
        if name.startswith("_") or any(bad in f" {name}" for bad in _NOT_ENTITY):
            continue
        if re.search(r"(^|_)n_|\bcounts?\b|_counts?($|_)", name):     # numbers of things
            continue
        s = df[col]
        if pd.api.types.is_numeric_dtype(s):
            continue
        cells = s.dropna().astype(str)
        cells = cells[cells.str.strip().ne("")].head(sample)
        if not len(cells):
            continue
        listed = cells.str.contains(r"[;|]", regex=True)
        if listed.mean() < min_share:
            continue
        if cells.str.len().mean() > 2000 and "reference" not in name:
            continue
        out.append(col)

    def rank(col):
        name = str(col).lower()
        for key, position in _ENTITY_ORDER:
            if key in name:
                return position
        return 99
    return sorted(out, key=lambda c: (rank(c), list(df.columns).index(c)))


# ---------------------------------------------------------------------------
# Yearly citations for Sleeping Beauty (from OpenAlex counts_by_year)
# ---------------------------------------------------------------------------

def _yearly_pairs(value):
    """[(year, citations)] from OpenAlex counts_by_year given as a list of
    dicts, as its JSON text, or as a Python-literal text; [] otherwise."""
    import json
    data = value
    if isinstance(value, str):
        text = value.strip()
        if not text or text.lower() in ("nan", "none", "[]"):
            return []
        try:
            data = json.loads(text)
        except Exception:  # noqa: BLE001
            try:
                import ast
                data = ast.literal_eval(text)
            except Exception:  # noqa: BLE001
                return []
    if isinstance(data, dict):
        data = [{"year": k, "cited_by_count": v} for k, v in data.items()]
    if not isinstance(data, (list, tuple)):
        return []
    pairs = []
    for entry in data:
        try:
            if isinstance(entry, dict):
                pairs.append((int(float(entry.get("year"))),
                              int(float(entry.get("cited_by_count", 0) or 0))))
            else:
                pairs.append((int(float(entry[0])), int(float(entry[1]))))
        except Exception:  # noqa: BLE001
            continue
    return pairs


def _repipe_numbers(value) -> str:
    """'2020; 2019' or '2020.0|2019.0' as '2020|2019' ('' when not numbers)."""
    import re
    if value is None or (isinstance(value, float) and value != value):
        return ""
    parts = [p for p in re.split(r"[|;,\s]+", str(value).strip()) if p]
    out = []
    for p in parts:
        try:
            out.append(str(int(float(p))))
        except ValueError:
            return ""
    return "|".join(out)


def add_timeseries_columns(df):
    """Make ``df`` ready for Biblium's Sleeping Beauty analysis.

    It needs 'counts_by_year.year' and 'Citations by Year' (two lists of the
    same length, separated by '|'), 'Year' and 'Cited by'. Existing columns
    are repaired (other separators, numbers written as 2020.0); missing ones
    are derived from 'oa_counts_by_year' / 'counts_by_year',
    'oa_publication_year' and 'oa_cited_by_count'. Returns (df, n) where n is
    the number of documents with a usable citation history."""
    import pandas as pd
    df = df.copy()
    have = "counts_by_year.year" in df.columns and "Citations by Year" in df.columns
    if have:
        df["counts_by_year.year"] = df["counts_by_year.year"].map(_repipe_numbers)
        df["Citations by Year"] = df["Citations by Year"].map(_repipe_numbers)
    source = next((c for c in ("oa_counts_by_year", "counts_by_year") if c in df.columns), None)
    if source is not None:
        years, cites = [], []
        for v in df[source]:
            pairs = _yearly_pairs(v)
            years.append("|".join(str(y) for y, _ in pairs))
            cites.append("|".join(str(c) for _, c in pairs))
        if have:        # fill only the rows that have nothing usable
            empty = df["counts_by_year.year"].eq("") | df["Citations by Year"].eq("")
            df.loc[empty, "counts_by_year.year"] = pd.Series(years, index=df.index)[empty]
            df.loc[empty, "Citations by Year"] = pd.Series(cites, index=df.index)[empty]
        else:
            df["counts_by_year.year"] = years
            df["Citations by Year"] = cites
            have = True
    if not have:
        return df, 0
    for target, sources in (("Year", ("oa_publication_year", "Publication Year", "PY")),
                            ("Cited by", ("oa_cited_by_count", "Times Cited", "TC",
                                          "cited_by_count"))):
        alt = next((c for c in sources if c in df.columns), None)
        if target not in df.columns and alt is not None:
            df[target] = df[alt]
        elif alt is not None:
            missing = pd.to_numeric(df[target], errors="coerce").isna()
            if missing.any():
                df[target] = pd.to_numeric(df[target], errors="coerce").where(
                    ~missing, pd.to_numeric(df[alt], errors="coerce"))
    ok = df["counts_by_year.year"].ne("") & df["Citations by Year"].ne("")
    # Biblium skips a row by pd.isna(), so an empty history has to be missing
    df.loc[~ok, ["counts_by_year.year", "Citations by Year"]] = None
    if "Year" in df.columns:
        ok &= pd.to_numeric(df["Year"], errors="coerce").notna()
    return df, int(ok.sum())
