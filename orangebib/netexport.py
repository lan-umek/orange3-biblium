"""Writing networks to files and dividing them into groups; free of Orange
and Qt. A network is given as a list of node names and a list of edges
``(i, j, weight)`` over node positions, which is what the widgets hold.

Formats: Pajek (.net, with .clu partition and .vec vector files), GraphML,
GEXF (Gephi), and two CSV files (nodes and edges; VOSviewer, spreadsheets).
"""
from __future__ import annotations

import csv
import os
from typing import Any, Dict, List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape, quoteattr

Edge = Tuple[int, int, float]

FORMATS = [
    ("Pajek network (*.net)", ".net"),
    ("GraphML (*.graphml)", ".graphml"),
    ("GEXF for Gephi (*.gexf)", ".gexf"),
    ("CSV: nodes and edges (*.csv)", ".csv"),
]
FILE_FILTER = ";;".join(label for label, _ in FORMATS)

PARTITION_METHODS = ["Louvain", "Greedy modularity", "Label propagation",
                     "Connected components", "None"]


def _clean(name) -> str:
    return str(name).replace('"', "'").replace("\n", " ").strip()


def write_pajek(path: str, names: Sequence[str], edges: Sequence[Edge],
                positions: Optional[Dict[int, Tuple[float, float]]] = None,
                directed: bool = False) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"*Vertices {len(names)}\n")
        for i, name in enumerate(names):
            line = f'{i + 1} "{_clean(name)}"'
            if positions and i in positions:
                x, y = positions[i]
                line += f" {x:.4f} {y:.4f} 0.5"
            f.write(line + "\n")
        f.write("*Arcs\n" if directed else "*Edges\n")
        for i, j, w in edges:
            f.write(f"{i + 1} {j + 1} {float(w):g}\n")


def write_pajek_partition(path: str, groups: Sequence[int]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"*Vertices {len(groups)}\n")
        for g in groups:
            f.write(f"{int(g) + 1}\n")


def write_pajek_vector(path: str, values: Sequence[float]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"*Vertices {len(values)}\n")
        for v in values:
            f.write(f"{float(v):g}\n")


def _attr_type(values) -> str:
    return "double" if all(isinstance(v, (int, float)) and not isinstance(v, bool)
                           for v in values) else "string"


def write_graphml(path: str, names: Sequence[str], edges: Sequence[Edge],
                  node_attrs: Optional[Dict[str, Sequence[Any]]] = None,
                  directed: bool = False) -> None:
    node_attrs = node_attrs or {}
    with open(path, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<graphml xmlns="http://graphml.graphdrawing.org/xmlns">\n')
        f.write('  <key id="label" for="node" attr.name="label" attr.type="string"/>\n')
        for k, values in node_attrs.items():
            f.write(f'  <key id={quoteattr(k)} for="node" attr.name={quoteattr(k)} '
                    f'attr.type="{_attr_type(values)}"/>\n')
        f.write('  <key id="weight" for="edge" attr.name="weight" attr.type="double"/>\n')
        f.write(f'  <graph edgedefault="{"directed" if directed else "undirected"}">\n')
        for i, name in enumerate(names):
            f.write(f'    <node id="n{i}"><data key="label">{escape(_clean(name))}</data>')
            for k, values in node_attrs.items():
                f.write(f'<data key={quoteattr(k)}>{escape(str(values[i]))}</data>')
            f.write('</node>\n')
        for e, (i, j, w) in enumerate(edges):
            f.write(f'    <edge id="e{e}" source="n{i}" target="n{j}">'
                    f'<data key="weight">{float(w):g}</data></edge>\n')
        f.write('  </graph>\n</graphml>\n')


def write_gexf(path: str, names: Sequence[str], edges: Sequence[Edge],
               node_attrs: Optional[Dict[str, Sequence[Any]]] = None,
               directed: bool = False) -> None:
    node_attrs = node_attrs or {}
    keys = list(node_attrs)
    with open(path, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<gexf xmlns="http://gexf.net/1.3" version="1.3">\n'
                f'  <graph defaultedgetype="{"directed" if directed else "undirected"}">\n')
        if keys:
            f.write('    <attributes class="node">\n')
            for a, k in enumerate(keys):
                f.write(f'      <attribute id="{a}" title={quoteattr(k)} '
                        f'type="{_attr_type(node_attrs[k])}"/>\n')
            f.write('    </attributes>\n')
        f.write('    <nodes>\n')
        for i, name in enumerate(names):
            f.write(f'      <node id="{i}" label={quoteattr(_clean(name))}>')
            if keys:
                f.write('<attvalues>')
                for a, k in enumerate(keys):
                    f.write(f'<attvalue for="{a}" value={quoteattr(str(node_attrs[k][i]))}/>')
                f.write('</attvalues>')
            f.write('</node>\n')
        f.write('    </nodes>\n    <edges>\n')
        for e, (i, j, w) in enumerate(edges):
            f.write(f'      <edge id="{e}" source="{i}" target="{j}" weight="{float(w):g}"/>\n')
        f.write('    </edges>\n  </graph>\n</gexf>\n')


def write_csv(path: str, names: Sequence[str], edges: Sequence[Edge],
              node_attrs: Optional[Dict[str, Sequence[Any]]] = None) -> Tuple[str, str]:
    """Two files next to ``path``: ``<name>_nodes.csv`` and ``<name>_edges.csv``.
    Returns their paths."""
    node_attrs = node_attrs or {}
    stem = os.path.splitext(path)[0]
    nodes_path, edges_path = stem + "_nodes.csv", stem + "_edges.csv"
    with open(nodes_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "label"] + list(node_attrs))
        for i, name in enumerate(names):
            w.writerow([i + 1, _clean(name)] + [node_attrs[k][i] for k in node_attrs])
    with open(edges_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["source", "target", "source_label", "target_label", "weight"])
        for i, j, wt in edges:
            w.writerow([i + 1, j + 1, _clean(names[i]), _clean(names[j]), f"{float(wt):g}"])
    return nodes_path, edges_path


def export_network(path: str, names: Sequence[str], edges: Sequence[Edge],
                   node_attrs: Optional[Dict[str, Sequence[Any]]] = None,
                   groups: Optional[Sequence[int]] = None,
                   positions: Optional[Dict[int, Tuple[float, float]]] = None,
                   directed: bool = False) -> List[str]:
    """Write the network in the format given by the extension of ``path``
    (.net, .graphml, .gexf, .csv; anything else is written as Pajek .net).
    With Pajek, the partition goes to a .clu file and every numeric node
    attribute to a .vec file next to it. Returns the files written."""
    node_attrs = dict(node_attrs or {})
    if groups is not None and "group" not in node_attrs:
        node_attrs["group"] = [int(g) + 1 for g in groups]
    ext = os.path.splitext(path)[1].lower()
    if ext == ".graphml":
        write_graphml(path, names, edges, node_attrs, directed)
        return [path]
    if ext == ".gexf":
        write_gexf(path, names, edges, node_attrs, directed)
        return [path]
    if ext == ".csv":
        return list(write_csv(path, names, edges, node_attrs))
    if ext != ".net":
        path += ".net"
    stem = os.path.splitext(path)[0]
    written = [path]
    write_pajek(path, names, edges, positions, directed)
    if groups is not None:
        write_pajek_partition(stem + ".clu", groups)
        written.append(stem + ".clu")
    for key, values in node_attrs.items():
        if key != "group" and _attr_type(values) == "double":
            vec = f"{stem}_{''.join(ch if ch.isalnum() else '_' for ch in key)}.vec"
            write_pajek_vector(vec, values)
            written.append(vec)
    return written


def partition(n_nodes: int, edges: Sequence[Edge], method: str = "Louvain",
              seed: int = 42) -> List[int]:
    """Group of every node (0, 1, 2 ... in order of decreasing size) by the
    chosen method of ``PARTITION_METHODS``. Needs networkx except for
    "None"; a method the installed networkx lacks falls back to connected
    components."""
    if method == "None" or n_nodes == 0:
        return [0] * n_nodes
    import networkx as nx
    G = nx.Graph()
    G.add_nodes_from(range(n_nodes))
    for i, j, w in edges:
        if i != j:
            G.add_edge(i, j, weight=float(w))
    try:
        from networkx.algorithms import community as nxc
        if method == "Louvain":
            sets = nxc.louvain_communities(G, weight="weight", seed=seed)
        elif method == "Greedy modularity":
            sets = nxc.greedy_modularity_communities(G, weight="weight")
        elif method == "Label propagation":
            sets = nxc.asyn_lpa_communities(G, weight="weight", seed=seed)
        else:
            sets = nx.connected_components(G)
        sets = [set(s) for s in sets]
    except Exception:  # noqa: BLE001
        sets = [set(s) for s in nx.connected_components(G)]
    sets.sort(key=lambda s: (-len(s), min(s)))
    out = [0] * n_nodes
    for gid, members in enumerate(sets):
        for node in members:
            out[node] = gid
    return out


def export_graph(path: str, G, label_attr: str = "title",
                 groups: Optional[Dict[Any, int]] = None) -> List[str]:
    """Write a networkx graph (directed or not). Nodes are labelled by their
    ``label_attr`` attribute (the node itself when missing); numeric and text
    attributes of the nodes are exported with them."""
    nodes = list(G.nodes())
    index = {n: i for i, n in enumerate(nodes)}
    names = [str(G.nodes[n].get(label_attr) or n) for n in nodes]
    keys: List[str] = []
    for n in nodes:
        for k, v in G.nodes[n].items():
            if k != label_attr and k not in keys and isinstance(v, (int, float, str)) \
                    and not isinstance(v, bool):
                keys.append(k)
    attrs = {}
    for k in keys:
        values = [G.nodes[n].get(k) for n in nodes]
        numeric = all(isinstance(v, (int, float)) and not isinstance(v, bool)
                      for v in values if v is not None)
        attrs[k] = [(0.0 if v is None else float(v)) if numeric else ("" if v is None else str(v))
                    for v in values]
    edges = [(index[u], index[v], float(d.get("weight", 1.0))) for u, v, d in G.edges(data=True)]
    group_list = [int(groups.get(n, 0)) for n in nodes] if groups else None
    return export_network(path, names, edges, attrs, groups=group_list,
                          directed=bool(getattr(G, "is_directed", lambda: False)()))


# ---------------------------------------------------------------------------
# Connected components (no networkx needed)
# ---------------------------------------------------------------------------

def components(n_nodes: int, edges: Sequence[Edge]) -> List[int]:
    """Connected component of every node, numbered 0, 1, 2 ... from the
    largest to the smallest (ties: the one with the lowest node first)."""
    parent = list(range(n_nodes))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for edge in edges:
        a, b = find(int(edge[0])), find(int(edge[1]))
        if a != b:
            parent[max(a, b)] = min(a, b)
    roots = [find(i) for i in range(n_nodes)]
    sizes: Dict[int, int] = {}
    for r in roots:
        sizes[r] = sizes.get(r, 0) + 1
    order = {r: k for k, r in enumerate(sorted(sizes, key=lambda r: (-sizes[r], r)))}
    return [order[r] for r in roots]


def visible_nodes(n_nodes: int, edges: Sequence[Edge], hide_isolated: bool = False,
                  largest_only: bool = False, min_size: int = 0) -> List[int]:
    """Nodes that stay in the picture: without the isolated ones, only the
    largest connected component, or only components of at least ``min_size``
    nodes. Returned in increasing order."""
    comp = components(n_nodes, edges)
    sizes: Dict[int, int] = {}
    for c in comp:
        sizes[c] = sizes.get(c, 0) + 1
    keep = []
    for i in range(n_nodes):
        if largest_only and comp[i] != 0:
            continue
        if hide_isolated and sizes[comp[i]] < 2:
            continue
        if min_size and sizes[comp[i]] < min_size:
            continue
        keep.append(i)
    return keep


def subnetwork(keep: Sequence[int], edges: Sequence[Edge]):
    """Edges among the nodes ``keep``, renumbered 0..len(keep)-1, and the
    mapping old index -> new index."""
    remap = {int(old): new for new, old in enumerate(keep)}
    new_edges = [(remap[int(e[0])], remap[int(e[1])], e[2]) for e in edges
                 if int(e[0]) in remap and int(e[1]) in remap]
    return new_edges, remap
