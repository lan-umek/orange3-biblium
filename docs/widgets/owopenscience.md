# Open Science

> Detect open-science practices (data/code sharing, preprints, OA) in papers.

```{figure} ../_static/img/owopenscience.png
:alt: Open Science
:class: widget-screenshot

The Open Science widget.
```

## Overview

Scans abstracts (and DOIs) for signals of **open-science** practices — data
availability statements, code/repository links, preprints, pre-registration and
open access — flagging each paper and reporting corpus-level adoption shares.

## Inputs
- **Data** (`Table`) — data with Abstract / DOI.

## Outputs
- **Per-paper** (`Table`) — open-science flags per paper.
- **Summary** (`Table`) — corpus-level shares.
- **Selected Documents** (`Table`) — Input documents with the chosen open-science practice.

## Controls
- **Abstract / Title / DOI** — the columns scanned.
- **Send on** — the documents with the chosen practice (open access, data available …) go to *Selected Documents*.
- **Find and download their PDFs…** — looks up the free copies of those documents in OpenAlex by DOI and saves the PDFs into a folder.

**Actions:** `Analyze`.
