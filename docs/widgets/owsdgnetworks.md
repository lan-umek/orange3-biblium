# SDG Networks

> Co-occurrence network of SDGs and the papers bridging distant goals.

```{figure} ../_static/img/owsdgnetworks.png
:alt: SDG Networks
:class: widget-screenshot

The SDG Networks widget.
```

## Overview

From SDG-tagged data, builds the **SDG co-occurrence network** (which goals are
addressed together), reports per-SDG network metrics, the strongest goal
connections, and the **bridge papers** that link otherwise distant goals.
Requires SDG indicators from **SDG Identifier**.

The tab *Network* draws the goals as a network; selected goals send their documents on.

## Inputs
- **Data** (`Table`) — data with SDG indicator columns.

## Outputs
- **SDG Metrics** (`Table`) — per-SDG network metrics.
- **Connections** (`Table`) — top SDG co-occurrences.
- **Bridge Papers** (`Table`) — papers connecting distant SDGs.
- **Selected SDGs** (`Table`) — metric rows for the SDGs you select.
- **Selected Documents** (`Table`) — Documents of the goals selected in the network.

## Controls
- **Min co-occurrence** — minimum joint occurrences for an SDG–SDG edge.
- **SDG labels** — how SDGs are labelled (number, number+name, pillar, dimension).
- **Partition** — the method that groups the nodes (Louvain, greedy modularity, label propagation, connected components, none).
- **Colour by** — the groups, or a numeric property of the nodes (for instance the average year); the legend below the picture shows the scale.
- **Labels for top** / **Label size** / **Show labels** — which nodes are labelled (0 = all) and how large.
- **Hide isolated nodes** / **Largest connected component only** — leave out nodes without links, or everything outside the largest component. The export then writes what is shown.
- **Selection** — click a node (Ctrl+click for several); the nodes go to *Selected Nodes* and their documents to *Selected Documents*.
- **Export network…** — Pajek (`.net` with the partition in `.clu` and numeric properties in `.vec`), GraphML, GEXF (Gephi) or CSV tables of nodes and edges. **Save image…** — PNG, SVG or JPG.

**Actions:** `Build network`.
