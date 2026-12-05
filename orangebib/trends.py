"""Trend computations shared by widgets; free of Orange and Qt.

``hot_topics`` follows ``biblium.addons.predictive_analytics.predict_hot_topics``
with one difference: the observation window ends at the last publication year
of the data, not at today's date. With the calendar year as the end, a corpus
that stops a few years ago has no "recent" documents at all and every topic
scores zero.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

try:                                    # inside the package
    from orangebib.counting import to_years, is_placeholder
except Exception:  # noqa: BLE001 - loaded on its own (tests, no Orange)
    import importlib.util as _ilu
    import os as _os
    _spec = _ilu.spec_from_file_location(
        "orangebib_counting", _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "counting.py"))
    _counting = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_counting)
    to_years, is_placeholder = _counting.to_years, _counting.is_placeholder

TREND_LABELS = {
    "rapidly_emerging": "Rapidly emerging",
    "emerging": "Emerging",
    "growing": "Growing",
    "stable": "Stable",
    "declining": "Declining",
}
TREND_ORDER = list(TREND_LABELS.values())
TREND_COLORS = {
    "Rapidly emerging": "#c0392b", "Emerging": "#e8743b", "Growing": "#5aa454",
    "Stable": "#8a8a8a", "Declining": "#4a90d9",
}


def split_items(value, separators=("||", "|", "; ", ";")) -> List[str]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    text = str(value)
    for sep in separators:
        if sep in text:
            return [p.strip() for p in text.split(sep) if p.strip()]
    return [text.strip()] if text.strip() else []


def classify_trend(growth_rate: float, momentum: float) -> str:
    if growth_rate > 0.2 and momentum > 1.5:
        return "Rapidly emerging"
    if growth_rate > 0.1 and momentum > 1:
        return "Emerging"
    if growth_rate > 0:
        return "Growing"
    if growth_rate < -0.1:
        return "Declining"
    return "Stable"


def hot_topics(df: pd.DataFrame, keywords_col: str, year_col: str,
               lookback_years: int = 5, top_n: int = 20, min_documents: int = 5,
               end_year: Optional[int] = None) -> pd.DataFrame:
    """Topics ranked by recent momentum.

    The window is the ``lookback_years`` + 1 years that end with ``end_year``
    (default: the last year in the data). For every keyword with at least
    ``min_documents`` documents in the window:

    * Growth rate: slope of documents per year divided by (mean per year + 1);
      0 when the keyword occurs in fewer than three of the years.
    * Momentum: documents in the last two years / (documents before + 1).
    * Hot score: 0.4 x growth (capped at 2) + 0.4 x momentum (capped at 5)
      + 0.2 x documents / 50 (capped at 1).

    Returns the columns Keyword, Hot score, Growth rate, Momentum, Documents,
    Recent documents, Trend, Period; empty when nothing qualifies.
    """
    columns = ["Keyword", "Hot score", "Growth rate", "Momentum", "Documents",
               "Recent documents", "Trend", "Period"]
    years = to_years(df[year_col])
    if years.notna().sum() == 0:
        return pd.DataFrame(columns=columns)
    last = int(end_year if end_year is not None else years.max())
    first = last - lookback_years
    window = list(range(first, last + 1))
    per_year: Dict[str, Dict[int, int]] = defaultdict(lambda: defaultdict(int))
    spelling: Dict[str, str] = {}
    for value, year in zip(df[keywords_col], years):
        if pd.isna(year) or not (first <= int(year) <= last):
            continue
        for item in {i for i in split_items(value) if not is_placeholder(i)}:
            key = item.lower()
            spelling.setdefault(key, item)
            per_year[key][int(year)] += 1
    rows = []
    for key, counts_by_year in per_year.items():
        counts = [counts_by_year.get(y, 0) for y in window]
        total = sum(counts)
        if total < min_documents:
            continue
        if sum(1 for c in counts if c > 0) >= 3:
            slope = float(np.polyfit(np.arange(len(counts)), counts, 1)[0])
            growth = slope / (float(np.mean(counts)) + 1)
        else:
            growth = 0.0
        recent = sum(counts[-2:])
        earlier = sum(counts[:-2]) if len(counts) > 2 else 1
        momentum = recent / (earlier + 1)
        score = 0.4 * min(growth, 2) + 0.4 * min(momentum, 5) + 0.2 * min(total / 50, 1)
        rows.append({"Keyword": spelling[key], "Hot score": round(score, 3),
                     "Growth rate": round(growth, 3), "Momentum": round(momentum, 2),
                     "Documents": total, "Recent documents": recent,
                     "Trend": classify_trend(growth, momentum),
                     "Period": f"{first}–{last}"})
    out = pd.DataFrame(rows, columns=columns)
    if len(out):
        out = out.sort_values(["Hot score", "Documents"], ascending=False).head(top_n)
    return out.reset_index(drop=True)


# ---------------------------------------------------------------------------
# Growth indicators for a yearly series (Trend Analysis)
# ---------------------------------------------------------------------------

def mann_kendall(values) -> Dict[str, float]:
    """Mann-Kendall test for a monotonic trend (normal approximation with the
    correction for ties). Returns S, Kendall's tau, z, a two-sided p-value and
    Sen's slope (median of pairwise slopes). No scipy needed."""
    import math
    y = [float(v) for v in values if v is not None and not pd.isna(v)]
    n = len(y)
    out = {"n": n, "S": 0.0, "tau": float("nan"), "z": float("nan"),
           "p": float("nan"), "sen_slope": float("nan")}
    if n < 3:
        return out
    s = 0
    slopes = []
    for i in range(n - 1):
        for j in range(i + 1, n):
            d = y[j] - y[i]
            s += (d > 0) - (d < 0)
            slopes.append(d / (j - i))
    ties: Dict[float, int] = defaultdict(int)
    for v in y:
        ties[v] += 1
    var = (n * (n - 1) * (2 * n + 5)
           - sum(t * (t - 1) * (2 * t + 5) for t in ties.values() if t > 1)) / 18.0
    if var > 0:
        z = (s - 1) / math.sqrt(var) if s > 0 else ((s + 1) / math.sqrt(var) if s < 0 else 0.0)
        p = math.erfc(abs(z) / math.sqrt(2))
    else:
        z, p = 0.0, 1.0
    out.update(S=float(s), tau=s / (n * (n - 1) / 2.0), z=z, p=p,
               sen_slope=float(np.median(slopes)))
    return out


def growth_indicators(years, counts, alpha: float = 0.05) -> List[tuple]:
    """Indicators of growth for a yearly series, as (name, value, explanation)
    rows: compound annual growth rate, doubling time, Mann-Kendall trend,
    Sen's slope, peak year, share of the last five years, half-life year."""
    import math
    pairs = [(int(y), float(c)) for y, c in zip(years, counts)
             if not pd.isna(y) and not pd.isna(c)]
    pairs.sort()
    if len(pairs) < 2:
        return []
    ys = [p[0] for p in pairs]
    cs = [p[1] for p in pairs]
    total = sum(cs)
    rows: List[tuple] = []
    nonzero = [(y, c) for y, c in pairs if c > 0]
    if len(nonzero) >= 2 and nonzero[-1][0] > nonzero[0][0]:
        (y0, c0), (y1, c1) = nonzero[0], nonzero[-1]
        cagr = (c1 / c0) ** (1.0 / (y1 - y0)) - 1.0
        rows.append(("Compound annual growth rate (%)", round(100 * cagr, 2),
                     f"from {int(c0)} in {y0} to {int(c1)} in {y1}"))
        if cagr > 0:
            rows.append(("Doubling time (years)", round(math.log(2) / math.log(1 + cagr), 1),
                         "at the compound annual growth rate"))
    mk = mann_kendall(cs)
    if not math.isnan(mk["z"]):
        if mk["p"] < alpha:
            verdict = "increasing" if mk["S"] > 0 else "decreasing"
        else:
            verdict = "no significant trend"
        rows.append(("Mann-Kendall trend", verdict,
                     f"tau = {mk['tau']:.3f}, z = {mk['z']:.2f}, p = {mk['p']:.4f}"))
        rows.append(("Sen's slope (per year)", round(mk["sen_slope"], 3),
                     "median change per year, robust to outliers"))
    peak = max(pairs, key=lambda p: p[1])
    rows.append(("Peak year", peak[0], f"{int(peak[1])} in that year"))
    if total > 0:
        last5 = sum(c for y, c in pairs if y > ys[-1] - 5)
        rows.append(("Share of the last 5 years (%)", round(100 * last5 / total, 1),
                     f"{ys[-1] - 4}-{ys[-1]}"))
        running = 0.0
        for y, c in pairs:
            running += c
            if running >= total / 2:
                rows.append(("Median year", y, "half of the total was reached by this year"))
                break
    return rows
