# Field Networks

> Jaccard heatmap, disparity-filter backbone and bridging nodes for field co-occurrence.

```{figure} ../_static/img/owfieldnetworks.png
:alt: Field Networks
:class: widget-screenshot

The Field Networks widget.
```

## Overview

Advanced co-occurrence analysis for OpenAlex fields/subfields (or any
multi-valued column): a normalised (Jaccard / association / …) field × field
**heatmap**, a **disparity-filter backbone** that keeps only statistically
strong links, Louvain communities and **bridging** centralities (nodes linking
otherwise separate areas). Emits Node/Edge tables that plug into **Plot
Bibliometric Network**.

The tab *Network* draws the network in the widget.

## Inputs
- **Data** (`Table`) — data with a multi-valued field (oa_fields/subfields, keywords, countries…).

## Outputs
- **Node Data** (`Table`) — community, degree, betweenness, clustering, bridging.
- **Edge Data** (`Table`) — Source/Target/Weight (feed the plot widget).
- **Bridging Nodes** (`Table`) — top bridging nodes.
- **Selected Nodes** (`Table`) — Nodes selected in the network.
- **Selected Documents** (`Table`) — Documents that contain any of the selected nodes.

## Controls
- **Column** — the multi-valued field analysed.
- **Min entity count** — drop rare entities.
- **Normalisation** — jaccard / association / inclusion / salton / none.
- **Min edge weight** — prune weak links.
- **Disparity-filter backbone** + **Backbone alpha** — keep only significant edges (smaller α = stricter).
- **Heatmap top N** / **Bridging top N** — sizes of the two views.
- **Run automatically** — recompute on change.
- **Partition** — the method that groups the nodes (Louvain, greedy modularity, label propagation, connected components, none).
- **Colour by** — the groups, or a numeric property of the nodes (for instance the average year); the legend below the picture shows the scale.
- **Labels for top** / **Label size** / **Show labels** — which nodes are labelled (0 = all) and how large.
- **Hide isolated nodes** / **Largest connected component only** — leave out nodes without links, or everything outside the largest component. The export then writes what is shown.
- **Selection** — click a node (Ctrl+click for several); the nodes go to *Selected Nodes* and their documents to *Selected Documents*.
- **Export network…** — Pajek (`.net` with the partition in `.clu` and numeric properties in `.vec`), GraphML, GEXF (Gephi) or CSV tables of nodes and edges. **Save image…** — PNG, SVG or JPG.

**Actions:** `Run`.
