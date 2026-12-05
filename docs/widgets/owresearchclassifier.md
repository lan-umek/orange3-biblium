# Research Classifier

> Classifies documents by theory/framework, research design and contribution type, or by categories of your own, with editable search patterns.

```{figure} ../_static/img/owresearchclassifier.png
:alt: Research Classifier
:class: widget-screenshot

The Research Classifier widget.
```

## Overview

A rule-based classifier whose rules you can see, tick and change. The rules
form a tree of **groups** (Theories & Frameworks, Research Design,
Contribution Type), **categories** and optional **subcategories**. Tick what
you are interested in; every ticked entry is searched for in the text and
becomes a 0/1 indicator column. A category also contains the documents of its
ticked subcategories.

**Search patterns.** Every category has one pattern per line. A plain pattern
is a keyword or phrase: it matches whole words, capitals do not matter, and
`*` stands for any ending (`govern*` finds governance, governing …). A line
that starts with `re:` is a regular expression, for example
`re:mixed[- ]methods?`.

**Pictures.** One bar chart per group, each in its own tab, or all groups in
one chart with a colour for each group. The tab *Overlap* shows the Jaccard
overlap between the categories found.

## Inputs
- **Data** (`Table`) — bibliographic data.

## Outputs
- **Data** (`Table`) — input plus an indicator column per ticked category, named `Group: Category` (subcategories `Group: Category > Subcategory`), and `Matches any`.
- **Categories** (`Table`) — group, category, level, number and share of documents.
- **Selected Documents** (`Table`) — documents of the bars clicked, or of the overlap cell clicked (documents in both categories).

## Controls
- **Search in** — the text searched: Title + Abstract + Keywords, or one of them.
- **What to look for** — the tree of rules. Ticking a group or category ticks what is under it. Double-click an entry to see and change its patterns.
- **Add group…** / **Add category…** — a new group; a category in the selected group, or a subcategory in the selected category.
- **Edit…** / **Remove** — change the name and patterns of the selected entry, or remove it with everything under it.
- **Tick all** / **Untick all**.
- **Load…** / **Save…** — the whole tree as a text file: `[Group]` headings, one `Category: pattern; pattern` per line, subcategories indented by two spaces, a leading `-` for an unticked line.
- **Built-in** — discard all changes and return to the built-in rules.
- **All groups in one chart, a colour for each group** — otherwise one chart per group, in tabs.
- **Save image…** — the picture shown, as PNG, SVG or JPG.
- Click a bar (Ctrl+click for several) to send its documents on.

**Actions:** `Classify`.
