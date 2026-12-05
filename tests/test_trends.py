"""Unit tests for the trend helpers (``orangebib/trends.py``); no Orange or Qt."""
import importlib.util
import os

import pandas as pd

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "orangebib", "trends.py")
_spec = importlib.util.spec_from_file_location("orangebib_trends", _PATH)
trends = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(trends)


def _corpus():
    return pd.DataFrame({
        "K": ["a; b"] * 3 + ["a"] * 6 + ["b; c"] * 2 + ["c"] * 5,
        "Y": [2010, 2011, 2012, 2013, 2014, 2014, 2015, 2015, 2015,
              2010, 2010, 2015, 2015, 2015, 2014, 2014],
    })


def test_window_ends_with_the_last_year_of_the_data_not_today():
    out = trends.hot_topics(_corpus(), "K", "Y", lookback_years=5, min_documents=3)
    assert set(out["Period"]) == {"2010–2015"}
    # a corpus that ended years ago still has recent documents
    assert out["Recent documents"].sum() > 0


def test_rising_keyword_ranks_above_fading_one():
    out = trends.hot_topics(_corpus(), "K", "Y", lookback_years=5, min_documents=3)
    order = list(out["Keyword"])
    assert order.index("c") < order.index("b")
    row = out.set_index("Keyword")
    assert row.loc["b", "Trend"] == "Declining" and row.loc["b", "Recent documents"] == 0
    assert row.loc["c", "Trend"] in ("Emerging", "Rapidly emerging", "Growing")


def test_rare_keywords_are_left_out_and_no_years_gives_an_empty_table():
    out = trends.hot_topics(_corpus(), "K", "Y", lookback_years=5, min_documents=8)
    assert list(out["Keyword"]) == ["a"]
    empty = trends.hot_topics(pd.DataFrame({"K": ["a"], "Y": [None]}), "K", "Y")
    assert empty.empty and "Hot score" in empty.columns


def test_trend_classes():
    assert trends.classify_trend(0.3, 2.0) == "Rapidly emerging"
    assert trends.classify_trend(0.15, 1.2) == "Emerging"
    assert trends.classify_trend(0.05, 0.5) == "Growing"
    assert trends.classify_trend(0.0, 1.0) == "Stable"
    assert trends.classify_trend(-0.2, 0.1) == "Declining"


def test_mann_kendall_increasing_and_flat():
    up = trends.mann_kendall([1, 2, 3, 5, 8, 13, 21, 34])
    assert up["S"] == 28 and abs(up["tau"] - 1.0) < 1e-9 and up["p"] < 0.01
    assert up["sen_slope"] > 0
    flat = trends.mann_kendall([4, 4, 4, 4, 4])
    assert flat["S"] == 0 and flat["p"] == 1.0
    assert trends.mann_kendall([1, 2])["n"] == 2


def test_growth_indicators():
    years = list(range(2010, 2021))
    counts = [10 * 2 ** (i / 5) for i in range(11)]       # doubles every five years
    rows = {name: value for name, value, _ in trends.growth_indicators(years, counts)}
    assert abs(rows["Compound annual growth rate (%)"] - 14.87) < 0.01
    assert abs(rows["Doubling time (years)"] - 5.0) < 0.05
    assert rows["Mann-Kendall trend"] == "increasing"
    assert rows["Peak year"] == 2020
    assert trends.growth_indicators([2020], [3]) == []
