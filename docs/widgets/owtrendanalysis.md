# Trend Analysis

> Time trends of production/citations with a fitted trendline and short forecast.

```{figure} ../_static/img/owtrendanalysis.png
:alt: Trend Analysis
:class: widget-screenshot

The Trend Analysis widget.
```

## Overview

Aggregates a metric (documents, citations, …) over time and fits a trendline,
optionally projecting a short forecast. Use it to quantify whether a field,
topic or venue is growing, plateauing or declining.

## Inputs
- **Data** (`Table`) — bibliographic data with a Year column.

## Outputs
- **Trends** (`Table`) — the per-period series and fitted values.
- **Summary** (`Table`) — slope/growth statistics.

## Controls
- **Type** — the metric to trend (document count, citations, …).
- **From** / **To** — restrict the time window (years).
- **Aggregation** — period granularity (e.g. yearly).
- **Trendline** — model fitted to the series (linear / polynomial / exponential).
- **Forecast years** — number of future years to project from the fit.
- Tab **Plot** — bars, line or area of any computed series, with the trendline.
- Tab **Growth indicators** — compound annual growth rate, doubling time, Mann–Kendall trend test with Sen's slope, peak year, share of the last five years and median year, for documents and citations.
- **Save image…** — saves the picture as PNG, SVG or JPG.

**Actions:** `Analyze Trends`.
