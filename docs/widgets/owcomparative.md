# Comparative Analysis

> Side-by-side metric comparison of groups.

```{figure} ../_static/img/owcomparative.png
:alt: Comparative Analysis
:class: widget-screenshot

The Comparative Analysis widget.
```

## Overview

Compares groups defined by a column on a set of headline metrics (documents,
citations, collaboration…), giving a compact group-by-metric comparison table —
a quick descriptive overview before deeper association/inference testing.

## Inputs
- **Data** (`Table`) — bibliographic data.

## Outputs
- **Comparison** (`Table`) — metrics by group.
- **Tests** (`Table`) — Kruskal-Wallis test of each numeric column across the groups.

## Controls
- **Group by column** — the grouping variable.
- **Top N groups** — limit to the largest groups.
- Tab **Statistical tests** — Kruskal–Wallis test of every numeric column across the compared groups, with Benjamini–Hochberg adjusted p-values and the effect size (epsilon squared: about 0.01 small, 0.06 medium, 0.14 large). Documents that belong to several groups count in each; the tab says how many.

**Actions:** `Compare`.
