# Changelog

## 0.5.0

### Fixed
- **Bibliometric Counts**: *All Keywords* now works on any data with
  keywords: a combined column is used when there is one, otherwise author and
  index keywords are put together (whichever the data have); an error appears
  only when there are no keywords at all. Placeholders such as "undefined"
  (unresolved references) are no longer counted as items. *Normalize counts*
  and *Compute growth rates* take effect immediately; growth rates were not
  computed at all before and now add three columns (documents in the last
  three years of the data, in the three years before, and the change in %).
- **Bibliometric Laws**: the column suggested for Bradford's law was the
  first one containing "source", which is the database name and has one
  value ("need at least 3 entities"). Well-known columns are now preferred,
  columns with fewer than three distinct values are not suggested, and the
  message names the column and the number of values found.
- **Reference Diversity** stayed at 0 with OpenAlex-enriched data, because
  Biblium asks OpenAlex for the cited works without the API key that OpenAlex
  now requires. The request is sent with the key, and a refused request is
  reported.
- **Sleeping Beauty Plot** accepts the output of Sleeping Beauty (its
  measures arrive in columns prefixed `sb_`), including the citation
  histories needed for the trajectories.
- **Topic Modelling**: "invalid literal for int() with base 10: 'Topic 1'".
- **Dynamic Topic Models**: `TerminatedWorkerError` (worker processes of
  scikit-learn killed inside Orange); the models are fitted in threads.
- **Historiograph**: with OpenAlex references the OpenAlex work id is used as
  the document id; documents that do not cite one another are shown instead
  of an error, and the error says what is missing.
- **Diachronic Network**: "Year column not found" although the data have
  years, when the years arrive as text or as Orange time values.
- **Web of Science data**: the standard columns *Authors* and *Abstract* (and
  others a database delivers under another name) are added on loading, so
  that Entity Relationships and other widgets find the authors.
- **Factorial Analysis**: *Topic Dendrogram* and *Cluster Heatmap* were not
  drawn and *Terms by Cluster* failed ("boolean index did not match"); all
  three views work, and the cluster output is a proper categorical column.
- **Benchmarking**: Document Type, Open Access and SDG could not be matched
  with the reference (different spellings, missing SDG columns). Labels are
  brought to one form on both sides; SDGs are also read from OpenAlex
  enrichment. New comparisons: research field and research domain.
- **Comparative Analysis**: documents without a value in the grouping column
  formed a group with an empty name; they are left out and counted.
- **Novelty Metrics**: no more "nan" in the table and in the output.
- **Hot Topics** showed bars of zero length: the look-back period ended with
  today's date instead of the last year of the data. Bars now show the hot
  score, coloured by kind of trend, with a legend and an explanation.

### New
- **Citation Velocity**: output *Selected Documents* with the documents of a
  chosen trend, or of the rows selected in the table.
- **Citation Patterns**: several papers can be selected in the table
  (also after sorting) and are sent on as rows of the input data.
- **SDG Identifier**: output *Selected SDG Documents* with the documents of
  the goals selected in the table.
- **Bibliographic Data**: every tab can be scrolled, so that all options
  are reachable in a low window; each stopword category shows its words (on
  hover, and all of them with *Show*); synonyms can be loaded from a file
  (text `old=new`, or a spreadsheet/CSV with two columns); **Combine** takes
  any number of files (*Add another source*) and several files of the same
  database, which are put together before the databases are compared.
- **Text Preprocessing**: the specific stopword categories, the same as in
  Bibliographic Data, are ticked in a list instead of being typed.
- **Open Access Finder**: *Download PDFs…* saves the freely available PDFs
  (of the selected rows, or of all) into a folder, named
  `FirstAuthor_Year_Title.pdf`; the table and the output report the file and,
  where a download failed, the reason. Only the open-access copies listed by
  OpenAlex are used, and a link that does not lead to a PDF is not saved.
- **Open Science**: output *Selected Documents* with the documents of a
  chosen practice (open access, data available, ...), to be passed on, for
  instance to Open Access Finder.
- **Semantic Scholar**: preview of the enriched columns, as in OpenAlex
  Enrichment.
- **PA Concepts**: the keywords of a concept show on hover; they can be
  edited (double-click or *Edit keywords…*), the edits are kept with the
  workflow, and the concepts can be saved to a file.
- **Performance Plot**: opens as a scatter plot (documents × citations, size
  h-index, colour average year); legend for colour and size; hovering shows
  all statistics in use; with the documents connected to the new input
  *Documents*, the output *Selected Documents* carries the documents of the
  selected entities.
- **Race Bar Chart**: option to draw all bars in one colour.
- **Networks, common view**: Co-citation, Bibliographic Coupling,
  Collaboration, Field Network and SDG Networks draw the network in the
  widget, with the same controls: choice of the partition (clustering)
  method, colour by cluster or by a numeric attribute (average year, average
  citations) with a legend, labels for the top N nodes, selection by click
  (Ctrl+click for several) with the outputs *Selected Nodes* and *Selected
  Documents*, and *Save image…*.
- **Network export**: besides Pajek (`.net`, with the partition in `.clu` and
  numeric attributes in `.vec`), networks are written as GraphML, GEXF
  (Gephi) and CSV tables of nodes and edges. Available in Plot Bibliometric
  Network, Citation Network, Historiograph, Co-citation, Bibliographic
  Coupling, Collaboration, Field Network, SDG Networks, Network
  Co-occurrence, Diachronic Network (one period or all periods) and Main
  Path Analysis (the whole citation network, with the main path as a
  partition).
- **Plot Bibliometric Network**: overlay colouring by average publication
  year or average citations, with a legend; *Selected Documents* is the
  default output.
- **Embedding Landscape**, **CiteSpace**: documents are selected by click (or
  by cluster) and sent on; legend; explanation of what is drawn.
- **Save image…** (PNG, SVG, JPG) in the plots that lacked it: K-Fields Plot,
  Discipline, SDG Drift, Conceptual Drift, Geographic Analysis, Thematic Map,
  Trend Analysis, Main Path Analysis, Historiograph and the network views.
- **Entity Relationships**: the CA biplot labels all points (or the top N of
  each kind; the selected ones always), in a chosen size, and no longer cuts
  labels at the edge; the selected entities are highlighted. A note says how
  to select entities in the picture.
- **Thematic Map**: tab *Map* with the strategic diagram (centrality ×
  density, bubble size by occurrences, median lines, quadrant names); a
  click on a bubble selects the theme and sends its documents on.
- **Trend Analysis**: tab *Plot* (bars, line or area of any computed series,
  with the trendline), and tab *Growth indicators*: compound annual growth
  rate, doubling time, Mann–Kendall trend test with Sen's slope, peak year,
  share of the last five years and median year, for documents and citations.
- **Geographic Analysis**: choice of the metric shown (documents, citations,
  mean citations, h-index, international collaboration rate, authors) and of
  the number of countries; views *Single- vs multi-country publications*
  (SCP/MCP), *Regions* and *Bubble map*; new outputs *Regions* and *Country
  Collaboration* (pairs of countries with the number of shared documents).
- **Compare Means**: the omnibus tests, the test of equal variances and the
  post-hoc comparisons are shown in the widget (tabs *Statistical tests*
  and *Post-hoc comparisons*), not only sent to the outputs.
- **Comparative Analysis**: tab and output *Statistical tests* with the
  Kruskal–Wallis test of every numeric column across the compared groups,
  Benjamini–Hochberg adjusted p-values and the effect size (epsilon
  squared). Documents that belong to several groups are reported.
- **Logistic Regression**: *Feature selection* removes constant predictors,
  near-duplicates and linear combinations of other predictors, by default
  only when the model cannot be fitted ("Singular matrix"), optionally always
  and with a limit on the number of predictors; the tab *Feature selection*
  lists every predictor with the reason it was removed.
- **Research Classifier**, **Methodology Classifier**: *Edit rules…* shows
  the keywords behind every category; they can be changed, categories added,
  and the rules saved to a file or loaded from one. The edits are kept with
  the workflow.
- **Concept Builder**: description of the accepted file formats.
- **Deduplicate & Merge**: explanation of the two matching steps.

- **Research Classifier**, **Methodology Classifier** (reworked): the rules
  are a tree of groups, categories and subcategories with tick boxes. Tick
  what you are interested in; double-click an entry to edit its search
  patterns (keywords with `*`, or regular expressions after `re:`); add
  groups, categories and subcategories of your own in the widget; save the
  whole tree to a text file or load it. One bar chart per group, each in its
  own tab, or all groups in one chart with a colour for each group; a
  category also counts the documents of its subcategories. A click on a bar
  or on a cell of the overlap sends the documents on. The Methodology
  Classifier takes its built-in patterns from Biblium and still reports the
  dominant paradigm of each document.
- **Network views**: *Hide isolated nodes* and *Largest connected component
  only* in Co-citation, Bibliographic Coupling, Collaboration, Field Network
  and SDG Networks (the export then writes what is shown). In Plot
  Bibliometric Network the choice under *Components* now also holds for a
  network that arrives as an edge table.
- **Network Co-occurrence → Plot Bibliometric Network**: one link is enough.
  Whichever link Orange proposes (node or edge table, to *Data* or to *Edge
  Data*), the network is drawn, and the documents travel with it, so that
  nodes can be selected and coloured by average year or citations.
- **Logistic Regression**: a target that lists several items per document
  (keywords, authors, countries), free text, or a column with more than two
  values is turned into present/absent indicators of its most frequent
  items; each gets its own model and tab, with the Summary tab across them.
- **Bibliometric Laws**: Bradford's law shows the three zones as coloured
  bands with the number of sources and articles in each.
- **Sleeping Beauty Plot**: the paper chosen under *Single paper* is marked
  in every view (a line in the histograms and the year chart, a ring in the
  scatter plot, a thick curve among the trajectories).
- **Topic Modeling**: output *Selected Topic Documents* with the documents
  whose main topic is the one chosen under *View*.
- **Conceptual Drift**: periods on the axis, no fabricated zero for the first
  period, choice between drift from the previous and from the first period,
  an explanation of the measure, and a table with the context, emerging and
  fading words and the number of documents per period.
- **Open Science**: *Find and download their PDFs…* for the documents of the
  chosen practice. **Open Access Finder** tries every open-access copy listed
  by OpenAlex and, with an e-mail address, the copies known to Unpaywall.
- **Performance Plot**: a note on how to get the documents of the selected
  entities (second link to the input *Documents*).
- **All widgets**: a clearly visible scroll bar at the side of the control
  area when it is taller than the window.

- **Bibliometric Laws**: output *Zone Documents* with the documents of the
  sources in the chosen Bradford zone.
- **Plot Bibliometric Network**: the overlay (average publication year or
  average citations, with a legend) has its own tab *Overlay*; the tab
  *Network* is always coloured by groups.

### Fixed
- **pandas 3**: text columns were recognised by the type name "object", which
  pandas 3 no longer uses; ten widgets then offered no text columns, and
  *Selected Documents* in Performance Plot could find no column.
- **Race Bar Chart**: a setting named `metric` replaced the method of the same
  name that Qt calls while painting a widget, which filled the log with
  errors and could crash the widget. Renamed, and a test now rejects setting
  names that are methods of Qt widgets.
- **Categorical columns shown as numbers**: 24 widgets read a categorical
  column (Document Type, Language, Open Access …) as the numbers of its
  categories, so that Setup Groups, Entity Over Time, Trend Topics and others
  showed 0, 1, 2 instead of article, review, book. The categories are now
  read by name.
- **Bibliometric Laws**: in the Lotka plot the observed points did not follow
  the logarithmic axes.
- **Trend Analysis**: the average annual growth was shown as "inf%" when a
  year without documents was followed by a year with some.
- **Plot Bibliometric Network**, **Diachronic Network**: *Item type* offered
  count and identifier columns (and chose `countries_distinct_count` first);
  only columns that list several items per document are offered now.
- **Network views**: the largest component fills the picture and the other
  components are placed on a ring around it; isolated nodes no longer squeeze
  the linked ones into a heap.
- **Sleeping Beauty**: when no paper passes the thresholds, the widget reports
  the highest beauty coefficient in the data and how many papers reach
  B ≥ 10 and B ≥ 5; the default threshold is 10 (was 30, which OpenAlex's
  ten-year citation histories rarely reach).
- **Sleeping Beauty**: found nothing for data enriched with OpenAlex
  Enrichment unless its time-series option had been ticked. The yearly
  citations are now derived from `oa_counts_by_year` by the widget itself,
  lists whose separator was changed on the way are repaired, and the messages
  say what is missing.
- **Reference Diversity**: the identifiers of the cited works are recognised
  however they are written (addresses, lower case, `;` `|` `,`, a bracketed
  list); a request OpenAlex asks to slow down is repeated; the status line
  reports how many cited works were found and why requests failed, and that
  only the first *Max papers* documents are analysed.
- **Conceptual Drift**: "No time windows with sufficient data". Biblium's
  thresholds (50 documents per period, 10 occurrences of the term) are now
  options with lower defaults (10 and 3), and the messages say which
  threshold was not met.

### Changed
- **Reference Diversity**: with references given only as OpenAlex identifiers
  (data enriched with OpenAlex Enrichment) the look-up of the cited works is
  switched on by itself, and a missing API key is reported.
- **Disruption Index**: recognises data enriched with OpenAlex Enrichment
  (`oa_openalex_id`, `oa_referenced_works`); the messages say which data are
  needed.
- **CiteSpace Metrics**: *Entity column* offers only columns that list
  several entities per document (keywords, authors, countries, topics …).
- **Trend Analysis**: the *Analysis Type* box is hidden while there is a
  single type; no grid lines in the plot.
- **Research Classifier**: the indicator columns are named after the group,
  e.g. `Theories & Frameworks: Resource-Based View` (was `Theory: …`).
- **Conceptual Drift**, **Embedding Landscape**: no grid lines.
- **Crosstabs**: wider variable lists in a larger font, bold table headers.
- **Main Information**: the *Summary* tab is a table, like the other tabs.
- **Open Science**: the chart shows shares only (it mixed the number of
  papers and mean scores with percentages); the number of documents, the
  scores and the openness levels are reported in the text above it.

## 0.4.1

### New
- Bibliographic Data, **Load Data** tab: **Domain dataset**. Choose a domain
  and one of the small OpenAlex samples of Biblium's dataset catalogue (about
  200 records each; topics and journals in public administration, medicine,
  sociology, economics, law, computer science, mathematics, information
  science and other fields). A dataset shipped with Biblium is used as it is;
  any other is downloaded from OpenAlex on first use, with the OpenAlex API
  key, and kept in the user's home folder (`~/.orange3-biblium/datasets`, or
  the folder named by `ORANGEBIB_DATASET_DIR`).

### Changed
- **Collaboration Network** rewritten: collaboration between countries,
  institutions or authors; countries are taken from a country column when one
  exists and otherwise parsed from affiliations; institutions are extracted
  from affiliations; new collaboration indicators per unit (documents,
  SCP/MCP or single/multi-unit documents, collaboration share, partners,
  total link strength); new **Edge Data** output for Plot Bibliometric
  Network; only columns that fit the chosen level are offered. The
  computation is free of Orange and Qt and tested in
  `tests/test_collaboration.py`.
- Main input and output channels named *Data* (and *Deduplicated*) are now
  marked as default, so connecting such widgets links Data to Data without
  the link dialog (Bibliographic Data, Setup Groups, Plot Bibliometric
  Network, Deduplicate & Merge, Permutation Inference, Concept Builder,
  PA Concepts, SDG Identifier, Research Classifier, Document Clustering,
  Reference Diversity, Report Generator, AI Describe).
- **Citation Network**: hovering over a node shows the document (title,
  authors, year, source, citations); clicking a node keeps its details below
  the plot.
- **Thematic Evolution**: *Author Keywords* is the default keywords column.

### Fixed
- **Setup Groups**: custom year cutpoints are now saved with the workflow.
  Until now they were applied but not stored, so a reopened workflow fell
  back to equal-width periods.
- `examples/SoftwareX_figures.ows`: the three periods of the article
  (–2008, 2009–2014, 2015–) are stored in Setup Groups; Select Columns is
  linked to the Data input of Test and Score, which was missing, and the
  publication year is no longer among the features; Entity Relationships
  (Figure 3) is part of the workflow.

## 0.4.0
Follows Biblium 2.19.1, which is now the minimum required version.

### New
- Bibliographic Data, **Combine** tab: combine exports from several databases
  (Scopus, Web of Science, OpenAlex, PubMed, Dimensions, Lens.org) into one
  de-duplicated dataset through `biblium.merge`. Matching by DOI, by DOI with
  title fallback, or by title; union or intersection of columns; provenance
  columns `Source DB`, `N sources`, `Merge key`, `Match type`; new output
  **Source Overlap**.
- Bibliographic Data, **API** tab: **Order by** (most cited, least cited,
  newest, oldest, relevance, seeded random sample) and an optional **Then by**
  criterion decide which records are returned when a query matches more
  records than *Max Results*.
- `orangebib.sources`: the logic of both features, free of Orange and Qt,
  with unit tests in `tests/test_sources.py`.

- `examples/benchmark_scalability.py`: run time and peak memory of the
  widgets' operations on corpora of increasing size.
- `tests/test_biblium_contract.py`: checks every Biblium name the widgets
  import against the installed Biblium, so an upstream rename fails the test
  suite instead of silently disabling a feature.
- Continuous integration also runs weekly against the newest Orange and
  Biblium releases.

### Changed
- Requires `biblium>=2.19.1` and Python 3.10 or newer (Biblium 2.19 dropped
  Python 3.9). Installing or upgrading the add-on upgrades Biblium; the
  Bibliographic Data widget warns when an older Biblium is still installed.
- OpenAlex queries without a search string (author, institution, journal, DOI
  list) are now returned most cited first by default; previously their order
  was left to OpenAlex. Keyword queries keep the relevance order.

### Fixed
- `examples/reproduce_figures.py` reported differences that were not
  differences in results: rows with equal sort values in another order, and
  Monte Carlo permutation p-values differing in the third decimal. Tables are
  now compared as sets of rows and permutation p-values within their sampling
  error; every deterministic quantity must still agree within 1e-6.
- OpenAlex has required an API key for all requests since 13 February 2026
  and ignores the `mailto` parameter; queries beyond the first page were
  refused with HTTP 401. Bibliographic Data, OpenAlex Enrichment and OA
  Finder now have an **OpenAlex API key** field. The key is kept in the
  system credential store (or read from the `OPENALEX_API_KEY` environment
  variable), is sent as a request header, and is not written into workflow
  files. A refused request now explains how to obtain a key.
- OA Finder reported every document as not found when OpenAlex refused the
  request; it now reports the refusal.
- Permutation Test did not run with Biblium 2.19, and the Firth
  option of Logistic Regression was disabled: both imported modules that
  Biblium has since merged into `biblium.utilsbib`. The widgets now use the
  new location and fall back to the old one.

## 0.2.0
- 81 widgets spanning the full bibliometric pipeline.
- New: Deduplicate & Merge, Discipline Analysis, Field Networks, Topic Modeling, HTML Dashboard.
- Logistic Regression: Firth penalised option; multi-target tabs + summary pivot.
- Plot Bibliometric Network: VOSviewer-style density views, cluster selection, aesthetics.
- Documentation scaffold (README + Sphinx).
