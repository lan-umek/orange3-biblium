# Methodology Classifier

> Research paradigm, study designs, data sources, statistical and qualitative methods and software of each paper, found by editable search patterns.

```{figure} ../_static/img/owmethodology.png
:alt: Methodology Classifier
:class: widget-screenshot

The Methodology Classifier widget.
```

## Overview

Works like **Research Classifier**, with rules for research methodology. The
rules form a tree of **groups** (Paradigms, Study designs, Data sources,
Statistical methods, Qualitative methods, Software, and the three schemes of
the Research Classifier), **categories** and optional **subcategories**. Tick
what you are interested in; every ticked entry is searched for in the text and
becomes a 0/1 indicator column.

The built-in patterns come from Biblium's methodology classifier. The
**dominant paradigm** of each document (quantitative, qualitative, mixed
methods) is decided by Biblium's scoring of its paradigm keywords and added as
the column `Paradigm`.

**Search patterns.** One pattern per line: a keyword or phrase (whole words,
capitals ignored, `*` for any ending), or a regular expression after `re:`.

## Inputs
- **Data** (`Table`) — bibliographic data (needs a title, abstract or keywords).

## Outputs
- **Per-document** (`Table`) — input plus an indicator column per ticked category and the column `Paradigm`.
- **Paradigms** (`Table`) — number and share of documents by dominant paradigm.
- **Methods** (`Table`) — group, category, level, number and share of documents.
- **Selected Documents** (`Table`) — documents of the bars clicked, or of the overlap cell clicked.

## Controls
- **Search in** — the text searched: Title + Abstract + Keywords, or one of them.
- **What to look for** — the tree of rules; double-click an entry to see and change its patterns.
- **Add group…** / **Add category…** / **Edit…** / **Remove** — extend or change the rules in the widget.
- **Tick all** / **Untick all**; **Load…** / **Save…** the tree as a text file; **Built-in** returns to the built-in rules.
- **All groups in one chart, a colour for each group** — otherwise one chart per group, in tabs.
- **Save image…** — the picture shown, as PNG, SVG or JPG.
- Click a bar (Ctrl+click for several) to send its documents on.

**Actions:** `Classify`.
