# Reference Diversity

> Per-paper diversity of the cited references (disciplinary / temporal breadth).

```{figure} ../_static/img/owreferencediversity.png
:alt: Reference Diversity
:class: widget-screenshot

The Reference Diversity widget.
```

## Overview

Measures how diverse each paper's **reference list** is — a proxy for
interdisciplinarity and knowledge integration. From the cited references it
computes per-paper diversity metrics (variety, balance and disparity, plus the
age spread of references) and an aggregate summary for the corpus.

**Data needed.** A column with the references. When the references are OpenAlex identifiers (`oa_referenced_works` from OpenAlex Enrichment), the fields and sources of the cited works have to be looked up in OpenAlex, which needs the OpenAlex API key (set once in Bibliographic Data or OpenAlex Enrichment); the look-up is switched on by itself for such data. Only the first *Max papers* documents with references are analysed.

## Inputs

- **Data** (`Table`) — data with a references column.

## Outputs

- **Per-paper Metrics** (`Table`) — diversity scores per document.
- **Data** (`Table`) — the input with diversity columns appended.
- **Summary** (`Table`) — corpus-level diversity summary.

## Controls

- **Max papers** — cap the number of papers processed (speed on large corpora).
- **Max refs / paper** — cap references parsed per paper.
- **Current year** — reference year used to compute reference *age*.
- The status line reports how many cited works were found in OpenAlex and why requests failed.

**Actions:** `Compute Diversity`, `Cancel`.
