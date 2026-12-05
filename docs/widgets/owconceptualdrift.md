# Conceptual Drift

> How the meaning/context of chosen terms shifts over time.

```{figure} ../_static/img/owconceptualdrift.png
:alt: Conceptual Drift
:class: widget-screenshot

The Conceptual Drift widget.
```

## Overview

Measures **semantic drift** of selected terms: how the words that co-occur with
each term change across successive time windows, quantifying how a concept's
usage/meaning evolves. Useful for tracing how a term's research context shifts.

**How to read it.** For each term, the words that appear around it are collected per period. *Drift* is how much this context differs between two periods: 0 = the same context, 1 = entirely different. A rising line means the term is being used in a new sense. The table under the plot lists, per period, the context, emerging and fading words and the number of documents; points based on few documents are unreliable.

## Inputs
- **Data** (`Table`) — text + Year.

## Outputs
- **Drift** (`Table`) — drift scores per term across windows.

## Controls
- **Terms (comma-sep)** — the terms to track.
- **Text column** — the text field providing context.
- **Window (yrs)** — width of each comparison window.
- **Min documents per period** — periods with fewer documents are left out (default 10).
- **Min occurrences of the term** — a period is used for a term only if the term occurs at least this often in it (default 3).
- **Show** — drift from the previous period, or from the first period.
- **Save image…** — saves the picture as PNG, SVG or JPG.

**Actions:** `Compute Drift`.
