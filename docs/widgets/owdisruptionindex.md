# Disruption Index

> Are papers consolidating or disrupting their field (CD index)?

```{figure} ../_static/img/owdisruptionindex.png
:alt: Disruption Index
:class: widget-screenshot

The Disruption Index widget.
```

## Overview

Computes the **disruption (CD) index** for papers from their citation/reference
structure: a disruptive paper eclipses the work it builds on (later papers cite
it but not its references), whereas a consolidating paper is co-cited with its
predecessors. Returns per-paper scores and aggregates by entity (author,
source, year). Requires references / citation linkage.

**Data needed.** For every document its identifier and the list of works it cites: OpenAlex data, any data passed through **OpenAlex Enrichment** (`oa_openalex_id`, `oa_referenced_works`), or Scopus/WoS data with a references column. The index is computed only from citations among the documents of the collection, so it needs documents that cite each other.

## Inputs
- **Data** (`Table`) — data with references (and citation links).

## Outputs
- **Disruption** (`Table`) — per-paper disruption metrics.
- **Aggregated** (`Table`) — disruption aggregated by entity.
- **Enhanced Data** (`Table`) — input with disruption columns.
- **Selected Documents** (`Table`) — papers selected in the plot.

## Controls
- **Analysis Type** — per-paper vs aggregated-by-entity.
- **Min Documents** / **Top N** — thresholds for the aggregated view.
- **Add disruption to dataset** — append the score columns to the data output.
- **Show visualization / Show statistics on plot** — display toggles.
- **Plot Type** — chart style.
- **Auto apply** — recompute on change.
- Choosing another kind of entity (sources, authors, countries, affiliations, years) re-aggregates the computed index at once and updates the table and both plots; *Distribution* then shows the mean index of the entities, *Ranking* their order.

**Actions:** `Analyze`, `View Data →`, `Export to Excel`.
