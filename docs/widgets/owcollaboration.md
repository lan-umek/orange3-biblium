# Collaboration Network

> Co-authorship network of countries, institutions or authors, with
> collaboration indicators.

```{figure} ../_static/img/owcollaboration.png
:alt: Collaboration Network
:class: widget-screenshot

The Collaboration Network widget.
```

## Overview

Builds the **collaboration** (co-authorship) network at one of three levels:
countries, institutions or authors. Two units are linked when they appear on
the same document; the link weight is the number of co-authored documents.

How it differs from **Network Co-occurrence**, whose *Co-authorship*,
*Country Collaboration* and *Institution Collaboration* types link any two
items found in the same record:

- **It finds the units itself.** For countries it uses a country column when
  the data has one (Bibliographic Data creates *Countries of Authors* at
  preprocessing level 1 or higher) and otherwise takes the country from the
  last part of each affiliation, normalising common variants (USA, UK,
  Peoples R China, ...). For institutions it extracts the institution from
  each affiliation, preferring the university over the faculty or department.
- **It reports collaboration indicators** for every unit: documents, single-
  and multi-unit documents (for countries the classical SCP and MCP),
  the collaboration share, the number of partners and the total link strength.

## Inputs
- **Data** (`Table`) — bibliographic data with authors and affiliations (or countries).

## Outputs
- **Node Data** (`Table`) — units with Documents, single/multi-unit documents
  (SCP/MCP for countries), Collaboration share, Partners, Total link strength
  and Community.
- **Edge Data** (`Table`) — Source/Target/Weight; connect it to **Plot
  Bibliometric Network** for layouts, the density view and Pajek export.
- **Collaboration Matrix** (`Table`) — unit × unit co-authorship counts.

## Controls
- **Collaboration between** — Countries, Institutions or Authors.
- **Source column** — *Auto* (recommended) or one of the columns that fit the
  level; for countries also *(parse from affiliations)*.
- **Top N units** — keep the N units with most documents.
- **Min co-authored documents** — minimum link weight.

**Actions:** `Build` (the network is also rebuilt when the data or a setting changes).
