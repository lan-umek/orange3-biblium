# Geographic Analysis

> Per-country metrics with coordinates, ready for the map widgets.

```{figure} ../_static/img/owgeographic.png
:alt: Geographic Analysis
:class: widget-screenshot

The Geographic Analysis widget.
```

## Overview

Aggregates the corpus **by country**: document counts, citations and
collaboration, with latitude/longitude attached so the output can be dropped
straight into Orange's **Geo** widgets (map). Selecting countries outputs their
documents.

Besides the ranking of countries, the widget shows single- versus multi-country publications (SCP/MCP), the totals by world region and a bubble map, and gives the pairs of collaborating countries as an output.

## Inputs
- **Data** (`Table`) — data with affiliations / countries.

## Outputs
- **Countries** (`Table`) — per-country metrics + Latitude/Longitude.
- **Selected Documents** (`Table`) — documents from the selected countries.
- **Regions** (`Table`) — The same metrics summed by world region.
- **Country Collaboration** (`Table`) — Pairs of countries and the number of documents they share.

## Controls
- **Country column** / **Affiliations** — the source columns (countries are extracted from affiliations if needed).
- **Citations** — the citation column for citation-weighted metrics.
- **View** — *Top countries* (bars of the chosen metric), *Single- vs multi-country publications*, *Regions*, *Bubble map*.
- **Metric** — documents, citations, mean citations, h-index, international collaboration rate or authors.
- **Countries shown** — the number of countries in the picture.
- **Save image…** — saves the picture as PNG, SVG or JPG.

**Actions:** `Analyze`.
