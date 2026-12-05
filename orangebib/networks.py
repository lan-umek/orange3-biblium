"""Bibliometric networks computed from a table of documents; free of Orange
and Qt. Each function returns a dict with

``names``   node labels,
``sizes``   the measure that sets the node size,
``edges``   ``(i, j, weight)`` over node positions,
``attrs``   further properties of the nodes (name -> one value per node),
``tips``    hover texts,
``rows``    for every node the positions of the documents behind it.
"""
from __future__ import annotations

from collections import defaultdict
from itertools import combinations
from typing import Any, Dict, List, Optional

import pandas as pd

try:                                    # inside the package
    from orangebib.counting import to_years, is_placeholder, first_column, YEAR_COLUMNS
except Exception:  # noqa: BLE001 - loaded on its own (tests, no Orange)
    import importlib.util as _ilu
    import os as _os
    _spec = _ilu.spec_from_file_location(
        "orangebib_counting", _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "counting.py"))
    _counting = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_counting)
    to_years, is_placeholder = _counting.to_years, _counting.is_placeholder
    first_column, YEAR_COLUMNS = _counting.first_column, _counting.YEAR_COLUMNS

REFERENCE_COLUMNS = ["References", "Cited References", "CR", "oa_referenced_works",
                     "referenced_works"]
CITATION_COLUMNS = ["Cited by", "Times Cited", "cited_by_count", "oa_cited_by_count", "TC"]
TITLE_COLUMNS = ["Title", "TI", "Document Title", "title"]
AUTHOR_COLUMNS = ["Authors", "Author full names", "AU"]


def reference_columns(columns) -> List[str]:
    """Columns that hold cited references: the usual names first, then any
    column whose name speaks of references."""
    cols = list(columns)
    out = [c for c in REFERENCE_COLUMNS if c in cols]
    out += [c for c in cols if c not in out and any(
        k in str(c).lower() for k in ("reference", "cited ref", "referenced"))]
    return out


def split_references(value) -> List[str]:
    """The references of one document, without repeats and placeholders.
    OpenAlex ids lose their address prefix."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    text = str(value)
    parts = [text]
    for sep in ("||", "|", "; ", ";"):
        if sep in text:
            parts = text.split(sep)
            break
    out, seen = [], set()
    for part in parts:
        ref = part.strip().replace("https://openalex.org/", "")
        if ref and not is_placeholder(ref) and ref.lower() not in seen:
            seen.add(ref.lower())
            out.append(ref)
    return out


def _years(df: pd.DataFrame):
    col = first_column(df.columns, YEAR_COLUMNS)
    return to_years(df[col]).tolist() if col else [float("nan")] * len(df)


def _mean(values) -> float:
    vals = [v for v in values if v == v]
    return round(sum(vals) / len(vals), 2) if vals else float("nan")


def cocitation_network(df: pd.DataFrame, refs_col: str, top_n: int = 60,
                       min_cocitation: int = 2) -> Dict[str, Any]:
    """References as nodes, linked when the same document cites both.

    The ``top_n`` most cited references are kept; a link needs at least
    ``min_cocitation`` documents citing both. Node size is the number of
    citing documents; the attribute "Average citing year" allows an overlay.
    """
    years = _years(df)
    doc_refs = [split_references(v) for v in df[refs_col]]
    citing: Dict[str, List[int]] = defaultdict(list)
    for row, refs in enumerate(doc_refs):
        for ref in refs:
            citing[ref].append(row)
    top = sorted(citing, key=lambda r: (-len(citing[r]), r))[:top_n]
    index = {r: i for i, r in enumerate(top)}
    weights: Dict[tuple, int] = defaultdict(int)
    for refs in doc_refs:
        present = sorted({index[r] for r in refs if r in index})
        for a, b in combinations(present, 2):
            weights[(a, b)] += 1
    edges = [(a, b, w) for (a, b), w in sorted(weights.items()) if w >= min_cocitation]
    counts = [len(citing[r]) for r in top]
    avg_year = [_mean(years[row] for row in citing[r]) for r in top]
    return {
        "names": top, "sizes": counts, "edges": edges,
        "attrs": {"Citing documents": counts, "Average citing year": avg_year},
        "tips": [f"{r[:90]}\ncited by {c} documents" for r, c in zip(top, counts)],
        "rows": [citing[r] for r in top],
    }


def _doc_label(df: pd.DataFrame, row: int) -> str:
    author_col = first_column(df.columns, AUTHOR_COLUMNS)
    title_col = first_column(df.columns, TITLE_COLUMNS)
    year_col = first_column(df.columns, YEAR_COLUMNS)
    author = ""
    if author_col and not is_placeholder(df[author_col].iloc[row]):
        author = str(df[author_col].iloc[row])
        for sep in ("||", "|", ";"):
            author = author.split(sep)[0]
        author = author.split(",")[0].strip()
    year = ""
    if year_col:
        y = to_years([df[year_col].iloc[row]]).iloc[0]
        year = str(int(y)) if y == y else ""
    title = str(df[title_col].iloc[row]) if title_col and not is_placeholder(df[title_col].iloc[row]) else ""
    head = " ".join(p for p in (author, f"({year})" if year else "") if p)
    label = f"{head}: {title}" if head and title else (head or title or f"document {row + 1}")
    return label[:70]


def coupling_network(df: pd.DataFrame, refs_col: str, top_n: int = 200,
                     min_shared: int = 5) -> Dict[str, Any]:
    """Documents as nodes, linked when they share cited references.

    Of the documents with references, the ``top_n`` most cited are kept (the
    ones with most references when there are no citation counts); a link
    needs at least ``min_shared`` shared references. Node size is the total
    coupling strength; attributes: citations, references, publication year.
    """
    years = _years(df)
    cit_col = first_column(df.columns, CITATION_COLUMNS)
    cites = pd.to_numeric(df[cit_col], errors="coerce").fillna(0).tolist() if cit_col \
        else [0.0] * len(df)
    doc_refs = [split_references(v) for v in df[refs_col]]
    with_refs = [r for r in range(len(df)) if doc_refs[r]]
    with_refs.sort(key=lambda r: (-(cites[r] if cit_col else len(doc_refs[r])), r))
    kept = sorted(with_refs[:top_n])
    index = {row: i for i, row in enumerate(kept)}
    citing: Dict[str, List[int]] = defaultdict(list)
    for row in kept:
        for ref in doc_refs[row]:
            citing[ref.lower()].append(index[row])
    weights: Dict[tuple, int] = defaultdict(int)
    for nodes in citing.values():
        if len(nodes) > 1:
            for a, b in combinations(sorted(set(nodes)), 2):
                weights[(a, b)] += 1
    edges = [(a, b, w) for (a, b), w in sorted(weights.items()) if w >= min_shared]
    strength = [0.0] * len(kept)
    for a, b, w in edges:
        strength[a] += w
        strength[b] += w
    names = [_doc_label(df, row) for row in kept]
    return {
        "names": names, "sizes": strength, "edges": edges,
        "attrs": {"Coupling strength": strength,
                  "Citations": [float(cites[row]) for row in kept],
                  "References": [len(doc_refs[row]) for row in kept],
                  "Year": [years[row] for row in kept]},
        "tips": [f"{n}\ncoupling strength {s:g}, {int(cites[row])} citations"
                 for n, s, row in zip(names, strength, kept)],
        "rows": [[row] for row in kept],
    }
