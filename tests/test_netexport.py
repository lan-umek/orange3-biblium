"""Unit tests for network export and partition (``orangebib/netexport.py``)."""
import importlib.util
import os
import xml.etree.ElementTree as ET

import pytest

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "orangebib", "netexport.py")
_spec = importlib.util.spec_from_file_location("orangebib_netexport", _PATH)
netexport = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(netexport)

NAMES = ['alpha "one"', "beta", "gamma", "delta"]
EDGES = [(0, 1, 3), (1, 2, 1.5), (2, 3, 1)]
ATTRS = {"documents": [5, 4, 3, 2], "kind": ["a", "b", "a", "b"]}


def test_pajek_with_partition_and_vectors(tmp_path):
    path = os.path.join(str(tmp_path), "net.net")
    written = netexport.export_network(path, NAMES, EDGES, ATTRS, groups=[0, 0, 1, 1],
                                       positions={0: (0.1, 0.2)})
    assert [os.path.basename(p) for p in written] == ["net.net", "net.clu", "net_documents.vec"]
    lines = open(path, encoding="utf-8").read().splitlines()
    assert lines[0] == "*Vertices 4"
    assert lines[1] == "1 \"alpha 'one'\" 0.1000 0.2000 0.5"
    assert lines[5] == "*Edges" and lines[6] == "1 2 3" and lines[7] == "2 3 1.5"
    assert open(written[1]).read().split() == ["*Vertices", "4", "1", "1", "2", "2"]
    assert open(written[2]).read().split()[2:] == ["5", "4", "3", "2"]


def test_graphml_and_gexf_are_well_formed(tmp_path):
    for ext, node_tag in ((".graphml", "node"), (".gexf", "node")):
        path = os.path.join(str(tmp_path), "net" + ext)
        assert netexport.export_network(path, NAMES, EDGES, ATTRS, groups=[0, 0, 1, 1]) == [path]
        root = ET.parse(path).getroot()
        nodes = [e for e in root.iter() if e.tag.endswith(node_tag)]
        edges = [e for e in root.iter() if e.tag.endswith("}edge") or e.tag == "edge"]
        assert len(nodes) == 4 and len(edges) == 3


def test_csv_writes_nodes_and_edges(tmp_path):
    path = os.path.join(str(tmp_path), "net.csv")
    nodes, edges = netexport.export_network(path, NAMES, EDGES, ATTRS)
    rows = open(nodes, encoding="utf-8-sig").read().splitlines()
    assert rows[0] == "id,label,documents,kind" and len(rows) == 5
    erows = open(edges, encoding="utf-8-sig").read().splitlines()
    assert erows[0] == "source,target,source_label,target_label,weight"
    assert erows[1] == "1,2,alpha 'one',beta,3"


def test_unknown_extension_is_written_as_pajek(tmp_path):
    written = netexport.export_network(os.path.join(str(tmp_path), "net"), NAMES, EDGES)
    assert written[0].endswith("net.net")


def test_partition_groups_are_numbered_by_size():
    pytest.importorskip("networkx")
    edges = [(0, 1, 1), (1, 2, 1), (0, 2, 1), (3, 4, 1)]
    groups = netexport.partition(6, edges, "Connected components")
    assert groups == [0, 0, 0, 1, 1, 2]
    assert netexport.partition(3, [(0, 1, 1)], "None") == [0, 0, 0]
    louvain = netexport.partition(6, edges, "Louvain")
    assert louvain[0] == louvain[1] == louvain[2] and louvain[3] == louvain[4] != louvain[0]


def test_components_and_visible_nodes():
    # 0-1-2 chain, 3-4 pair, 5 isolated
    edges = [(0, 1, 1.0), (1, 2, 1.0), (3, 4, 2.0)]
    assert netexport.components(6, edges) == [0, 0, 0, 1, 1, 2]
    assert netexport.visible_nodes(6, edges) == [0, 1, 2, 3, 4, 5]
    assert netexport.visible_nodes(6, edges, hide_isolated=True) == [0, 1, 2, 3, 4]
    assert netexport.visible_nodes(6, edges, largest_only=True) == [0, 1, 2]
    assert netexport.visible_nodes(6, edges, min_size=3) == [0, 1, 2]
    new_edges, remap = netexport.subnetwork([3, 4], edges)
    assert new_edges == [(0, 1, 2.0)] and remap == {3: 0, 4: 1}
