"""Choosing predictors that a regression model can actually be fitted on.

No Qt and no Orange here, so the functions can be tested on their own.
A logistic regression fails with "Singular matrix" when a predictor is
constant, when one predictor is a linear combination of others, or (in
practice) when two predictors are almost the same. ``select_predictors``
removes such columns and reports why each one was removed.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd


def association(x: np.ndarray, y: np.ndarray) -> float:
    """Absolute correlation of a predictor with the 0/1 target (0 when undefined)."""
    if np.std(x) == 0 or np.std(y) == 0:
        return 0.0
    r = np.corrcoef(x, y)[0, 1]
    return 0.0 if r != r else float(abs(r))


def select_predictors(X: pd.DataFrame, y, max_features: int = 0,
                      corr_threshold: float = 0.95,
                      min_events_per_feature: float = 0.0
                      ) -> Tuple[List[str], Dict[str, str]]:
    """Return (kept, dropped) where ``dropped`` maps a column to the reason.

    Steps, in this order:
    1. constant columns are removed;
    2. of two columns correlated above ``corr_threshold`` the one less
       associated with the target is removed;
    3. columns that are a linear combination of columns already kept are
       removed (the columns most associated with the target are kept first);
    4. if ``max_features`` > 0, or ``min_events_per_feature`` > 0 (the usual
       rule of thumb is 10 events per predictor), only the predictors most
       associated with the target are kept.
    """
    y = np.asarray(y, dtype=float)
    dropped: Dict[str, str] = {}
    cols = list(X.columns)
    values = {c: pd.to_numeric(X[c], errors="coerce").to_numpy(dtype=float) for c in cols}

    live = []
    for c in cols:
        v = values[c]
        if np.isnan(v).any():
            dropped[c] = "has missing values"
        elif np.nanstd(v) == 0:
            dropped[c] = "constant (the same value in every row)"
        else:
            live.append(c)

    strength = {c: association(values[c], y) for c in live}
    ranked = sorted(live, key=lambda c: (-strength[c], cols.index(c)))

    kept: List[str] = []
    for c in ranked:
        clash = None
        for k in kept:
            r = np.corrcoef(values[c], values[k])[0, 1]
            if r == r and abs(r) >= corr_threshold:
                clash = (k, r)
                break
        if clash:
            dropped[c] = f"almost the same as '{clash[0]}' (r = {clash[1]:.2f})"
        else:
            kept.append(c)

    independent: List[str] = []
    ones = np.ones(len(y))
    rank = 1
    for c in kept:
        trial = np.column_stack([ones] + [values[k] for k in independent] + [values[c]])
        scale = trial.std(axis=0)
        scale[scale == 0] = 1.0
        new_rank = np.linalg.matrix_rank(trial / scale)
        if new_rank > rank:
            independent.append(c)
            rank = new_rank
        else:
            dropped[c] = "a linear combination of other predictors"
    kept = independent

    limit = int(max_features) if max_features and max_features > 0 else 0
    if min_events_per_feature and min_events_per_feature > 0:
        events = int(min(y.sum(), len(y) - y.sum()))
        by_events = max(1, int(events // min_events_per_feature))
        limit = by_events if not limit else min(limit, by_events)
    if limit and len(kept) > limit:
        for c in kept[limit:]:
            dropped[c] = (f"weaker association with the target than the {limit} "
                          f"predictors kept (|r| = {strength[c]:.3f})")
        kept = kept[:limit]

    kept = [c for c in cols if c in kept]          # original order
    return kept, dropped


def selection_table(X: pd.DataFrame, y, kept: List[str], dropped: Dict[str, str]) -> pd.DataFrame:
    """One row per predictor: kept or removed, why, and its association with the target."""
    y = np.asarray(y, dtype=float)
    rows = []
    for c in X.columns:
        v = pd.to_numeric(X[c], errors="coerce").to_numpy(dtype=float)
        rows.append({"Predictor": c,
                     "Status": "kept" if c in kept else "removed",
                     "Reason": dropped.get(c, ""),
                     "|r| with target": round(association(np.nan_to_num(v), y), 4)})
    return pd.DataFrame(rows, columns=["Predictor", "Status", "Reason", "|r| with target"])


def is_singular_error(exc: BaseException) -> bool:
    """True for the errors a model raises when the predictors cannot be told apart."""
    text = f"{type(exc).__name__}: {exc}".lower()
    return any(k in text for k in ("singular", "linalg", "perfect separation",
                                   "perfectseparation", "not positive definite",
                                   "overflow"))


# ---------------------------------------------------------------------------
# A structured column as the dependent variable: one 0/1 indicator per item
# ---------------------------------------------------------------------------

_WORD_STOP = frozenset("""a an and are as at be been but by for from has have in into is it its of on or
that the their this to was were which with we our not can may using use used based study paper
results research analysis between these those than also such more most new two one""".split())


def target_kind(series: pd.Series) -> str:
    """'binary' (two values), 'list' (cells list several items separated by
    ';' or '|'), 'text' (free text) or 'classes' (several categories)."""
    cells = series.dropna().astype(str).str.strip()
    cells = cells[cells.ne("") & ~cells.str.lower().isin(["nan", "none"])]
    if cells.nunique() == 2:
        return "binary"
    if len(cells) and cells.str.contains(r"[;|]", regex=True).mean() >= 0.15:
        return "list"
    if len(cells) and cells.str.split().str.len().mean() >= 4 and cells.nunique() > 20:
        return "text"
    return "classes"


def _target_items(value, kind: str) -> List[str]:
    import re
    if value is None or (isinstance(value, float) and value != value):
        return []
    text = str(value).strip()
    if not text or text.lower() in ("nan", "none"):
        return []
    if kind == "list":
        parts = [p.strip() for p in re.split(r"\|\||\||;", text)]
    elif kind == "text":
        parts = [w for w in re.findall(r"[a-zA-Z][a-zA-Z-]{2,}", text.lower())
                 if w not in _WORD_STOP]
    else:
        parts = [text]
    seen, out = set(), []
    for p in parts:
        if p and p.lower() not in seen:
            seen.add(p.lower())
            out.append(p)
    return out


def indicator_targets(series: pd.Series, top_n: int = 5, min_documents: int = 5,
                      kind: Optional[str] = None) -> Dict[str, np.ndarray]:
    """Turn a structured column into 0/1 indicators of its most frequent
    items: for each of the ``top_n`` items found in at least ``min_documents``
    rows (and not in all of them), an array with 1 where the row contains the
    item. Keys are the items in order of decreasing frequency."""
    kind = kind or target_kind(series)
    per_row = [_target_items(v, kind) for v in series]
    counts: Dict[str, int] = {}
    spelling: Dict[str, str] = {}
    for items in per_row:
        for item in items:
            key = item.lower()
            counts[key] = counts.get(key, 0) + 1
            spelling.setdefault(key, item)
    n = len(per_row)
    usable = [k for k, c in counts.items() if c >= min_documents and c < n]
    usable.sort(key=lambda k: (-counts[k], k))
    out: Dict[str, np.ndarray] = {}
    for key in usable[:max(int(top_n), 0)]:
        out[spelling[key]] = np.array(
            [1 if any(i.lower() == key for i in items) else 0 for items in per_row], dtype=int)
    return out
