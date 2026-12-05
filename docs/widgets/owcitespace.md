# CiteSpace Metrics

> CiteSpace-style node metrics (centrality, bursts) and labelled clusters.

```{figure} ../_static/img/owcitespace.png
:alt: CiteSpace Metrics
:class: widget-screenshot

The CiteSpace Metrics widget.
```

## Overview

Computes CiteSpace-style indicators on a co-occurrence/co-citation network:
per-node **betweenness centrality** (the "pivot" nodes that bridge clusters),
burstness, and a clustering of the network with automatic cluster labels — the
quantitative backbone of a CiteSpace-type science map.

**What the picture shows.** A co-occurrence network of the chosen entities. *Betweenness centrality* marks nodes that connect otherwise separate parts of the network (turning points); *burst strength* marks entities whose use rose sharply for a time; *sigma* combines the two and points at entities that were both structurally important and suddenly popular. Clusters are labelled by their most characteristic members.

## Inputs
- **Data** (`Table`) — bibliographic data.

## Outputs
- **Node Metrics** (`Table`) — per-node centrality/burst metrics.
- **Clusters** (`Table`) — labelled network clusters.
- **Selected Nodes** (`Table`) — Metrics of the selected nodes.
- **Selected Documents** (`Table`) — Documents that contain any of the selected nodes.

## Controls
- **Entity column** — the field whose co-occurrence network is analysed (keywords, references…).
- **Top N nodes** — keep the N most frequent nodes.
- **Min occurrences** — drop rare nodes below this frequency.
- **Entity column** — only columns that list several entities per document (keywords, authors, countries, topics …) are offered.
- Click a node (Ctrl+click for several) to send its metrics to *Selected Nodes* and its documents to *Selected Documents*.
- **Save image…** — saves the picture as PNG, SVG or JPG.

**Actions:** `Compute metrics`.
