# Co-citation Network

> References frequently cited together (intellectual base of the field).

```{figure} ../_static/img/owcocitation.png
:alt: Co-citation Network
:class: widget-screenshot

The Co-citation Network widget.
```

## Overview

Builds the **co-citation** network: references that are repeatedly cited
together by the corpus, revealing the field's intellectual base and its schools
of thought (clusters). Nodes are cited references; edges weight how often two are
co-cited.

The network is drawn in the widget: cited references are nodes, linked when they are cited together.

## Inputs
- **Data** (`Table`) — data with references.

## Outputs
- **Node Data** (`Table`) — references with citation count and community.
- **Edge Data** (`Table`) — Links (From, To, Weight); can be drawn by Plot Bibliometric Network.
- **Selected Nodes** (`Table`) — The nodes selected in the picture.
- **Selected Documents** (`Table`) — Documents that cite any of the selected references.

## Controls
- **References col** — the references column.
- **Top N references** — keep the N most-cited references.
- **Min co-citation** — minimum co-citation count for an edge.
- **Partition** — the method that groups the nodes (Louvain, greedy modularity, label propagation, connected components, none).
- **Colour by** — the groups, or a numeric property of the nodes (for instance the average year); the legend below the picture shows the scale.
- **Labels for top** / **Label size** / **Show labels** — which nodes are labelled (0 = all) and how large.
- **Hide isolated nodes** / **Largest connected component only** — leave out nodes without links, or everything outside the largest component. The export then writes what is shown.
- **Selection** — click a node (Ctrl+click for several); the nodes go to *Selected Nodes* and their documents to *Selected Documents*.
- **Export network…** — Pajek (`.net` with the partition in `.clu` and numeric properties in `.vec`), GraphML, GEXF (Gephi) or CSV tables of nodes and edges. **Save image…** — PNG, SVG or JPG.

**Actions:** `Build`. Pair the edges with **Plot Bibliometric Network** to draw.
