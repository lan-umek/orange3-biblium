# Bibliographic Coupling

> Papers linked by shared references (research-front structure).

```{figure} ../_static/img/owbibcoupling.png
:alt: Bibliographic Coupling
:class: widget-screenshot

The Bibliographic Coupling widget.
```

## Overview

Builds the **bibliographic-coupling** network: two papers are linked when they
cite the same references — the more shared references, the stronger the link.
Whereas co-citation reveals the historical base, coupling reveals the current
**research front** (clusters of papers working on related problems now).

The network is drawn in the widget: documents are nodes, linked when they share references.

## Inputs
- **Data** (`Table`) — OpenAlex-enriched data (referenced works).

## Outputs
- **Node Data** (`Table`) — papers with degree and community.
- **Edge Data** (`Table`) — coupling edges (shared-reference weight).
- **Selected Nodes** (`Table`) — The nodes selected in the picture.
- **Selected Documents** (`Table`) — The selected documents, with all their columns.

## Controls
- **Paper ID col** / **References col** — the identifier and references columns.
- **Min shared refs** — minimum shared references for an edge.
- **Top N papers** — cap the number of papers.
- **Partition** — the method that groups the nodes (Louvain, greedy modularity, label propagation, connected components, none).
- **Colour by** — the groups, or a numeric property of the nodes (for instance the average year); the legend below the picture shows the scale.
- **Labels for top** / **Label size** / **Show labels** — which nodes are labelled (0 = all) and how large.
- **Hide isolated nodes** / **Largest connected component only** — leave out nodes without links, or everything outside the largest component. The export then writes what is shown.
- **Selection** — click a node (Ctrl+click for several); the nodes go to *Selected Nodes* and their documents to *Selected Documents*.
- **Export network…** — Pajek (`.net` with the partition in `.clu` and numeric properties in `.vec`), GraphML, GEXF (Gephi) or CSV tables of nodes and edges. **Save image…** — PNG, SVG or JPG.

**Actions:** `Build`.
