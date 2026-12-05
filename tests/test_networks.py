"""Unit tests for the network computations (``orangebib/networks.py``)."""
import importlib.util
import os

import pandas as pd

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "orangebib", "networks.py")
_spec = importlib.util.spec_from_file_location("orangebib_networks", _PATH)
networks = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(networks)


def _docs():
    return pd.DataFrame({
        "Title": ["One", "Two", "Three", "Four"],
        "Authors": ["Lang, X; Li, L", "Li, L", "Feng, X", "No, R"],
        "Year": [2019, 2020, 2021, 2022],
        "Cited by": [10, 5, 1, 0],
        "References": ["A; B; C", "A; B; undefined", "B; C; A", None],
    })


def test_reference_columns_are_recognised_by_name():
    cols = ["Title", "References", "oa_referenced_works", "Reference count", "Abstract"]
    assert networks.reference_columns(cols) == ["References", "oa_referenced_works", "Reference count"]


def test_references_are_split_without_repeats_and_placeholders():
    assert networks.split_references("A; a; undefined; B") == ["A", "B"]
    assert networks.split_references("https://openalex.org/W1|https://openalex.org/W2") == ["W1", "W2"]
    assert networks.split_references(None) == []


def test_cocitation_network():
    net = networks.cocitation_network(_docs(), "References", top_n=10, min_cocitation=2)
    assert net["names"] == ["A", "B", "C"]
    assert net["sizes"] == [3, 3, 2]
    assert sorted(net["edges"]) == [(0, 1, 3), (0, 2, 2), (1, 2, 2)]
    assert net["rows"][2] == [0, 2]
    assert net["attrs"]["Average citing year"] == [2020.0, 2020.0, 2020.0]


def test_cocitation_threshold_and_top_n():
    net = networks.cocitation_network(_docs(), "References", top_n=2, min_cocitation=3)
    assert net["names"] == ["A", "B"] and net["edges"] == [(0, 1, 3)]


def test_coupling_network_links_documents_with_shared_references():
    net = networks.coupling_network(_docs(), "References", top_n=10, min_shared=2)
    assert len(net["names"]) == 3                       # the document without references is out
    assert net["names"][0] == "Lang (2019): One"
    assert sorted(net["edges"]) == [(0, 1, 2), (0, 2, 3), (1, 2, 2)]
    assert net["sizes"] == [5.0, 4.0, 5.0]
    assert net["rows"] == [[0], [1], [2]]
    assert net["attrs"]["Citations"] == [10.0, 5.0, 1.0]


def test_coupling_keeps_the_most_cited_documents():
    net = networks.coupling_network(_docs(), "References", top_n=2, min_shared=1)
    assert net["rows"] == [[0], [1]]
