# Logistic Regression

> Explanatory binary logistic regression with odds ratios (and a Firth option).

```{figure} ../_static/img/owlogisticregression.png
:alt: Logistic Regression
:class: widget-screenshot

The Logistic Regression widget.
```

## Overview

Fits an **explanatory** binary logistic regression (statsmodels): predict
membership in a group / binary outcome from numeric predictors, reporting
coefficients, standard errors, z, p-values, **odds ratios** with confidence
intervals and the direction of each effect. It can build binary predictors from
text/keyword columns, fit several targets at once (one tab each plus a Summary
pivot), and use **Firth** penalisation to handle separation.

**Structured targets.** A target that lists several items per document (keywords, authors, countries), free text, or a column with more than two values is turned into present/absent indicators of its most frequent items; each gets its own model and tab, and the *Summary* tab compares them.

**Singular matrix.** When the model cannot be fitted because predictors are constant, near-duplicates or linear combinations of one another, *Feature selection* removes the redundant ones; the tab *Feature selection* lists every predictor with the reason.

## Inputs
- **Data** (`Table`) — data with a binary target and numeric predictors.

## Outputs
- **Coefficients** (`Table`) — model coefficients and statistics.
- **Predictions** (`Table`) — data with predicted probability/class.

## Controls
- **Group / target** + **Positive class** — the binary outcome and which class counts as 1.
- **Additional targets** — pick extra binary targets (each gets its own results tab + a Summary tab).
- **Predictors (numeric)** — tick the numeric predictors (`All` / `None`).
- **Build predictors from text/keywords** — turn the top terms of a text field into binary predictors: **Column** (Title/Abstract/Keywords/combination/References), **Top N terms**, **Min occurrences**, **Remove stopwords**.
- **Include intercept**, **Standardize predictors (z-score)**.
- **Firth penalized** — penalised MLE that fixes quasi/complete separation.
- **Summary cells** — what the multi-target Summary pivot shows (coefficient / p-value / both).
- **Items modelled (structured target)** / **… found in at least (documents)** — how many of the most frequent items of a structured target get a model, and how often an item must occur.
- **Feature selection: Use** — never, when the model cannot be fitted (default), or always. **Keep at most** limits the number of predictors to those most associated with the target; **Treat as duplicates above |r|** sets the correlation above which one of two predictors is removed.

**Actions:** `Build binary predictors`, `Fit model`.
