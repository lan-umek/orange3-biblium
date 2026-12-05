"""Tests for orangebib.featureselect (no Orange and no Qt needed)."""
import importlib.util
import os

import numpy as np
import pandas as pd

_PATH = os.path.join(os.path.dirname(__file__), "..", "orangebib", "featureselect.py")
_spec = importlib.util.spec_from_file_location("orangebib_featureselect", _PATH)
fs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fs)


def _data():
    rng = np.random.RandomState(0)
    n = 200
    a = rng.normal(size=n)
    b = rng.normal(size=n)
    y = (a + 0.3 * rng.normal(size=n) > 0).astype(int)
    X = pd.DataFrame({
        "a": a, "b": b,
        "const": np.ones(n),
        "a_copy": a * 2 + 1,                       # perfectly correlated with a
        "a_plus_b": a + b,                         # linear combination
        "noise": rng.normal(size=n),
    })
    return X, y


def test_removes_constant_duplicate_and_dependent_columns():
    X, y = _data()
    kept, dropped = fs.select_predictors(X, y)
    assert "const" in dropped and "constant" in dropped["const"]
    assert len({"a", "a_copy"} & set(kept)) == 1
    assert len(kept) == 3 or len(kept) == 4
    M = np.column_stack([np.ones(len(y))] + [X[c].to_numpy() for c in kept])
    assert np.linalg.matrix_rank(M) == M.shape[1]


def test_limit_keeps_strongest():
    X, y = _data()
    kept, dropped = fs.select_predictors(X[["a", "b", "noise"]], y, max_features=1)
    assert kept == ["a"] and set(dropped) == {"b", "noise"}
    kept2, _ = fs.select_predictors(X[["a", "b", "noise"]], y, min_events_per_feature=1000)
    assert kept2 == ["a"]


def test_selection_table_and_error_detection():
    X, y = _data()
    kept, dropped = fs.select_predictors(X, y)
    table = fs.selection_table(X, y, kept, dropped)
    assert len(table) == X.shape[1]
    assert set(table["Status"]) == {"kept", "removed"}
    assert fs.is_singular_error(np.linalg.LinAlgError("Singular matrix"))
    assert not fs.is_singular_error(ValueError("select a predictor"))


def test_target_kind():
    assert fs.target_kind(pd.Series(["yes", "no", "yes", None])) == "binary"
    assert fs.target_kind(pd.Series(["a; b", "b", "c; a", "d"])) == "list"
    assert fs.target_kind(pd.Series(["A", "B", "C", "A"])) == "classes"
    text = pd.Series([f"the governance of public services number {i} today" for i in range(30)])
    assert fs.target_kind(text) == "text"


def test_indicator_targets_from_a_list_column():
    s = pd.Series(["ai; ethics", "AI", "ethics; law", "law", "ai; law", None, "rare"])
    out = fs.indicator_targets(s, top_n=2, min_documents=2)
    assert list(out) == ["ai", "law"]
    assert out["ai"].tolist() == [1, 1, 0, 0, 1, 0, 0]
    assert out["law"].tolist() == [0, 0, 1, 1, 1, 0, 0]
    classes = fs.indicator_targets(pd.Series(["A", "B", "C", "A", "B", "A"]), top_n=5, min_documents=2)
    assert list(classes) == ["A", "B"]
