# -*- coding: utf-8 -*-
"""
Collaboration Network Widget
============================
Co-authorship (collaboration) network at three levels: **countries**,
**institutions** or **authors**. Two units are linked when they appear
together on a document; the link weight is the number of such co-authored
documents.

Unlike *Network Co-occurrence*, which links any two items that occur in the
same record, this widget is specific to collaboration:

* it finds the right column by itself -- for countries it uses a country
  column when the data has one (Bibliographic Data creates *Countries of
  Authors* at preprocessing level 1 or higher) and otherwise parses the
  country from each affiliation; for institutions it extracts the institution
  from each affiliation string;
* it reports collaboration indicators per unit: documents, single- and
  multi-unit documents (for countries the classical SCP/MCP), the share of
  collaborative documents, the number of partners and the total link
  strength;
* its **Edge Data** output can be drawn with *Plot Bibliometric Network*.

The computation (:func:`collaboration_network`) does not depend on Orange or
Qt and is unit-tested on its own.
"""

import logging
import re
from collections import Counter
from itertools import combinations
from typing import Dict, List, Optional, Sequence, Set, Tuple

import numpy as np
import pandas as pd

try:  # GUI part; the computation below works without it
    from AnyQt.QtCore import Qt
    from AnyQt.QtWidgets import QLabel, QComboBox, QPushButton, QGridLayout
    import pyqtgraph as pg
    from Orange.data import Table, Domain, ContinuousVariable, StringVariable
    from Orange.widgets import gui, settings
    from Orange.widgets.widget import OWWidget, Input, Output, Msg
    from Orange.widgets.utils.widgetpreview import WidgetPreview
    HAS_ORANGE = True
except Exception:  # noqa: BLE001
    HAS_ORANGE = False

try:
    import networkx as nx
    HAS_NX = True
except Exception:  # noqa: BLE001
    nx = None
    HAS_NX = False

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------- levels
LEVELS = [("Countries", "countries"), ("Institutions", "institutions"),
          ("Authors", "authors")]
LEVEL_LABELS = {
    # (single-unit documents, multi-unit documents)
    "countries": ("SCP (single-country)", "MCP (multi-country)"),
    "institutions": ("Single-institution", "Multi-institution"),
    "authors": ("Single-authored", "Co-authored"),
}
COUNTRY_CANDIDATES = ["Countries of Authors", "Countries", "Country",
                      "oa_institution_countries", "authorships.countries", "CU"]
AFF_CANDIDATES = ["Affiliations", "Authors with affiliations", "Affiliation",
                  "C1", "oa_institutions"]
AUTHOR_CANDIDATES = ["Authors", "Author full names", "Author", "AU",
                     "authorships.author.display_name"]
AUTO = "Auto"
PARSE = "(parse from affiliations)"

COUNTRY_ALIASES = {
    "usa": "United States", "u.s.a.": "United States", "us": "United States",
    "united states of america": "United States",
    "uk": "United Kingdom", "u.k.": "United Kingdom", "england": "United Kingdom",
    "scotland": "United Kingdom", "wales": "United Kingdom",
    "northern ireland": "United Kingdom", "great britain": "United Kingdom",
    "peoples r china": "China", "people's republic of china": "China",
    "pr china": "China", "p.r. china": "China",
    "south korea": "South Korea", "republic of korea": "South Korea",
    "korea": "South Korea", "russian federation": "Russia",
    "the netherlands": "Netherlands", "czechia": "Czech Republic",
    "viet nam": "Vietnam", "turkiye": "Turkey", "türkiye": "Turkey",
}
# institution words, in order of preference: a university (or a comparable
# top-level body) is preferred over a faculty, centre or laboratory inside it
INSTITUTION_TIERS = [
    re.compile(r"univ|politecn|polytechn|college|hospital|academ|ecole|"
               r"\binstitut|institute of technology", re.IGNORECASE),
    re.compile(r"institut|cent(er|re)\b|laborator|\blab\b|foundation|ministry|"
               r"agency|council|\binc\b|\bltd\b|gmbh|corporation|company|museum|"
               r"library|bank|observatory|clinic|klinik", re.IGNORECASE),
    re.compile(r"school|faculty|fakulteta|department|dept|research", re.IGNORECASE),
]

_BARE_SUFFIX = re.compile(r"^(inc|ltd|llc|gmbh|co|corp|plc|s\.?a|b\.?v|ag)\.?$", re.IGNORECASE)


def split_list(value) -> List[str]:
    """Split a list-valued cell (';', '|', newline) into trimmed items."""
    if value is None:
        return []
    s = str(value).strip()
    if not s or s.lower() in ("nan", "none"):
        return []
    for sep in ("||", "|", ";", "\n"):
        if sep in s:
            return [x.strip() for x in s.split(sep) if x.strip()]
    return [s]


def normalize_country(name: str) -> str:
    s = re.sub(r"\s+", " ", str(name)).strip().strip(".")
    if not s:
        return ""
    alias = COUNTRY_ALIASES.get(s.lower())
    if alias:
        return alias
    # WoS writes e.g. "USA." or "MA 02139 USA"; keep the last word for USA
    if s.upper().endswith(" USA"):
        return "United States"
    return s


def country_from_affiliation(aff: str) -> str:
    """Country of one affiliation string: its last comma-separated part
    (the Scopus and Web of Science convention)."""
    parts = [p.strip() for p in str(aff).split(",") if p.strip()]
    return normalize_country(parts[-1]) if parts else ""


def institution_from_affiliation(aff: str) -> str:
    """Institution of one affiliation string: the comma-separated part that
    names the institution -- a university or comparable body first, then an
    institute, centre or company, then a faculty or department -- or the first
    part when none does."""
    parts = [p.strip() for p in str(aff).split(",") if p.strip()]
    # "Elsevier, Inc." -> drop bare company suffixes
    parts = [p for p in parts if not _BARE_SUFFIX.match(p)]
    if not parts:
        return ""
    for tier in INSTITUTION_TIERS:
        for p in parts:
            if tier.search(p):
                return re.sub(r"\s+", " ", p)
    return re.sub(r"\s+", " ", parts[0])


def units_per_document(df: pd.DataFrame, level: str,
                       column: Optional[str]) -> Tuple[List[Set[str]], str]:
    """Return one set of units per document and a description of the source.

    *column* is a column name, or None/``AUTO`` for automatic detection, or
    ``PARSE`` (countries only) to parse countries from affiliations."""
    if df is None or df.empty:
        return [], ""
    cols = list(df.columns)

    def first(cands):
        low = {str(c).lower(): c for c in cols}
        for c in cands:
            if c in cols:
                return c
            if c.lower() in low:
                return low[c.lower()]
        return None

    auto = column in (None, "", AUTO)
    if level == "countries":
        if auto:
            column = first(COUNTRY_CANDIDATES) or PARSE
        if column == PARSE:
            aff = first(AFF_CANDIDATES)
            if aff is None:
                return [], ""
            units = [{c for c in (country_from_affiliation(a) for a in split_list(v)) if c}
                     for v in df[aff].tolist()]
            return units, f"countries parsed from '{aff}'"
        units = [{c for c in (normalize_country(x) for x in split_list(v)) if c}
                 for v in df[column].tolist()]
        return units, f"column '{column}'"
    if level == "institutions":
        if auto:
            column = first(AFF_CANDIDATES)
        if column is None or column not in cols:
            return [], ""
        units = [{i for i in (institution_from_affiliation(a) for a in split_list(v)) if i}
                 for v in df[column].tolist()]
        return units, f"institutions parsed from '{column}'"
    # authors
    if auto:
        column = first(AUTHOR_CANDIDATES)
    if column is None or column not in cols:
        return [], ""
    units = [set(split_list(v)) for v in df[column].tolist()]
    return units, f"column '{column}'"


def collaboration_network(units: Sequence[Set[str]], level: str = "countries",
                          top_n: int = 50, min_weight: int = 1
                          ) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Collaboration indicators per unit and the co-authorship edge list.

    *units* holds one set of units (countries, institutions or authors) per
    document. Returns ``(nodes, edges)``:

    * ``nodes``: Node, Documents, single-unit documents, multi-unit documents,
      Collaboration share, Partners, Total link strength -- for the *top_n*
      units by number of documents;
    * ``edges``: Source, Target, Weight (number of co-authored documents),
      restricted to those units and to weights >= *min_weight*.
    """
    single_lbl, multi_lbl = LEVEL_LABELS.get(level, ("Single", "Multi"))
    docs, multi = Counter(), Counter()
    for s in units:
        for u in s:
            docs[u] += 1
            if len(s) > 1:
                multi[u] += 1
    if not docs:
        return pd.DataFrame(), pd.DataFrame(columns=["Source", "Target", "Weight"])
    top = [u for u, _ in sorted(docs.items(), key=lambda kv: (-kv[1], kv[0]))[:max(1, top_n)]]
    keep = set(top)
    pairs = Counter()
    for s in units:
        k = sorted(u for u in s if u in keep)
        for a, b in combinations(k, 2):
            pairs[(a, b)] += 1
    edges = [(a, b, w) for (a, b), w in pairs.items() if w >= min_weight]
    edges.sort(key=lambda e: (-e[2], e[0], e[1]))
    partners, strength = Counter(), Counter()
    for a, b, w in edges:
        partners[a] += 1; partners[b] += 1
        strength[a] += w; strength[b] += w
    nodes = pd.DataFrame({
        "Node": top,
        "Documents": [docs[u] for u in top],
        single_lbl: [docs[u] - multi[u] for u in top],
        multi_lbl: [multi[u] for u in top],
        "Collaboration share": [round(multi[u] / docs[u], 4) for u in top],
        "Partners": [partners[u] for u in top],
        "Total link strength": [strength[u] for u in top],
    })
    edf = pd.DataFrame(edges, columns=["Source", "Target", "Weight"])
    return nodes, edf


PALETTE = ["#4a90d9", "#e8743b", "#5aa454", "#c0504d", "#8064a2", "#1aa8a8",
           "#d9a441", "#9b59b6", "#16a085", "#e74c3c", "#2c3e50", "#f39c12"]


def _table_to_df(table):
    if table is None or len(table) == 0:
        return pd.DataFrame()
    data = {}
    for var in list(table.domain.attributes) + list(table.domain.class_vars) + list(table.domain.metas):
        try:
            col = table.get_column(var)
        except Exception:  # noqa: BLE001
            continue
        if var.is_discrete:
            vals = var.values
            data[var.name] = [vals[int(v)] if (v == v and 0 <= int(v) < len(vals)) else "" for v in col]
        else:
            data[var.name] = col
    return pd.DataFrame(data)


def _df_to_table(df):
    if df is None or df.empty:
        return None
    attrs, metas, ac, mc = [], [], [], []
    for c in df.columns:
        if pd.api.types.is_numeric_dtype(df[c]):
            attrs.append(ContinuousVariable(str(c))); ac.append(c)
        else:
            metas.append(StringVariable(str(c))); mc.append(c)
    domain = Domain(attrs, metas=metas)
    n = len(df)
    X = np.empty((n, len(attrs)))
    for i, c in enumerate(ac):
        X[:, i] = pd.to_numeric(df[c], errors="coerce").values
    M = np.empty((n, len(metas)), dtype=object)
    for i, c in enumerate(mc):
        M[:, i] = df[c].astype(object).where(df[c].notna(), "").values
    return Table.from_numpy(domain, X, metas=M)


if HAS_ORANGE:

    class OWCollaboration(OWWidget):
        """Co-authorship network of countries, institutions or authors."""

        name = "Collaboration Network"
        description = ("Co-authorship network of countries, institutions or "
                       "authors, with collaboration indicators (SCP/MCP)")
        icon = "icons/collaboration.svg"
        priority = 450
        keywords = ["collaboration", "country", "co-authorship", "international",
                    "institution", "author", "network", "partnership", "mcp", "scp"]
        category = "Biblium"

        class Inputs:
            data = Input("Data", Table, doc="Bibliographic data")

        class Outputs:
            node_data = Output("Node Data", Table,
                               doc="Units with documents, SCP/MCP, partners, community")
            edge_data = Output("Edge Data", Table,
                               doc="Source/Target/Weight, for Plot Bibliometric Network")
            matrix = Output("Collaboration Matrix", Table, doc="Unit × unit counts")
            selected_nodes = Output("Selected Nodes", Table, doc="The units selected in the picture")
            selected_documents = Output("Selected Documents", Table,
                                        doc="Documents (co-)authored by the selected units")

        level_index = settings.Setting(0)
        column = settings.Setting(AUTO)
        top_n = settings.Setting(50)
        min_collab = settings.Setting(1)
        # options of the network view
        net_partition = settings.Setting("Louvain")
        net_show_labels = settings.Setting(True)
        net_label_top = settings.Setting(30)
        net_color_by = settings.Setting("Groups")
        net_font = settings.Setting(8)
        net_hide_isolated = settings.Setting(False)
        net_largest_only = settings.Setting(False)

        want_main_area = True
        resizing_enabled = True

        class Error(OWWidget.Error):
            no_data = Msg("No input data")
            no_column = Msg("No suitable column for {} (needs {}).")
            no_networkx = Msg("networkx is required.")
            compute_error = Msg("{}")

        class Warning(OWWidget.Warning):
            few_links = Msg("No collaborations above the thresholds.")

        class Information(OWWidget.Information):
            built = Msg("{} {}, {} links; {}")

        def __init__(self):
            super().__init__()
            self._df = None
            self._nodes: List[str] = []
            self._ndf = None
            self._pos: Dict = {}
            self._edges: List = []
            self._deg: List[float] = []
            self._comm: List[int] = []

            box = gui.widgetBox(self.controlArea, "Network")
            gui.comboBox(box, self, "level_index", label="Collaboration between:",
                         items=[lv[0] for lv in LEVELS], callback=self._on_level)
            grid = QGridLayout()
            grid.addWidget(QLabel("Source column:"), 0, 0)
            self.col_combo = QComboBox()
            self.col_combo.activated.connect(self._on_column)
            grid.addWidget(self.col_combo, 0, 1)
            box.layout().addLayout(grid)
            self.source_label = QLabel("")
            self.source_label.setWordWrap(True)
            box.layout().addWidget(self.source_label)
            gui.spin(box, self, "top_n", 2, 1000, label="Top N units:", callback=self._rebuild)
            gui.spin(box, self, "min_collab", 1, 100, label="Min co-authored documents:",
                     callback=self._rebuild)

            note = QLabel(
                "<small>A link joins two units that co-authored a document; its "
                "weight is the number of such documents. Node size = total link "
                "strength. SCP/MCP = single-/multi-country publications.<br>"
                "Groups, labels, colouring by a property (overlay), selection "
                "and export are under <i>Network view</i>. For other layouts and "
                "the density view connect <i>Edge Data</i> to <b>Plot "
                "Bibliometric Network</b>.</small>")
            note.setWordWrap(True)
            self.controlArea.layout().addWidget(note)

            self.run_btn = QPushButton("Build")
            self.run_btn.setMinimumHeight(30)
            self.run_btn.clicked.connect(self._rebuild)
            self.controlArea.layout().addWidget(self.run_btn)

            from orangebib.netpanel import NetworkPanel
            self._data = None
            self._units = []
            self._avg_year = {}
            self.panel = NetworkPanel(self, self.controlArea.layout(), self.mainArea.layout(),
                                      on_selection=self._on_selection,
                                      default_name="collaboration_network")
            self.graph = self.panel.graph
            self.controlArea.layout().addStretch(1)

            if not HAS_NX:
                self.Error.no_networkx()
                self.run_btn.setEnabled(False)

        # ------------------------------------------------------------ columns
        def _level(self):
            return LEVELS[self.level_index][1]

        def _column_choices(self):
            """Auto first, then only columns that make sense for the level."""
            if self._df is None:
                return [AUTO]
            cols = list(self._df.columns)
            lv = self._level()
            if lv == "countries":
                cand = [c for c in cols if "countr" in str(c).lower() or c in COUNTRY_CANDIDATES]
                return [AUTO] + cand + [PARSE]
            if lv == "institutions":
                return [AUTO] + [c for c in cols if "affil" in str(c).lower()
                                 or "institution" in str(c).lower() or c in AFF_CANDIDATES]
            return [AUTO] + [c for c in cols if "author" in str(c).lower()
                             and "keyword" not in str(c).lower() and "id" not in str(c).lower()]

        def _fill_columns(self):
            items = list(dict.fromkeys(self._column_choices()))
            self.col_combo.blockSignals(True)
            self.col_combo.clear(); self.col_combo.addItems(items)
            self.col_combo.setCurrentText(self.column if self.column in items else AUTO)
            if self.column not in items:
                self.column = AUTO
            self.col_combo.blockSignals(False)

        def _on_level(self):
            self.column = AUTO
            self._fill_columns()
            self._rebuild()

        def _on_column(self, *_):
            self.column = self.col_combo.currentText()
            self._rebuild()

        # -------------------------------------------------------------- input
        @Inputs.data
        def set_data(self, data):
            self.Error.clear(); self.Warning.clear(); self.Information.clear()
            self._data = data
            self._df = _table_to_df(data) if data is not None else None
            self._fill_columns()
            if data is None:
                self.Error.no_data()
                self._clear()
                return
            self._rebuild()

        def _clear(self):
            self.panel.clear(); self._nodes = []
            self.source_label.setText("")
            self.Outputs.selected_nodes.send(None)
            self.Outputs.selected_documents.send(None)
            self.Outputs.node_data.send(None)
            self.Outputs.edge_data.send(None)
            self.Outputs.matrix.send(None)

        # ------------------------------------------------------------ compute
        def _rebuild(self):
            self.Error.clear(); self.Warning.clear(); self.Information.clear()
            if not HAS_NX:
                self.Error.no_networkx(); return
            if self._df is None or self._df.empty:
                self.Error.no_data(); self._clear(); return
            lv = self._level()
            try:
                units, source = units_per_document(self._df, lv, self.column)
            except Exception as exc:  # noqa: BLE001
                logger.exception("collaboration: reading units failed")
                self.Error.compute_error(f"{type(exc).__name__}: {exc}")
                self._clear(); return
            if not units or not any(units):
                need = {"countries": "a country or affiliation column",
                        "institutions": "an affiliation column",
                        "authors": "an author column"}[lv]
                self.Error.no_column(LEVELS[self.level_index][0].lower(), need)
                self._clear(); return
            self.source_label.setText(f"<small>Using {source}; "
                                      f"{sum(1 for u in units if u)} documents.</small>")
            self._units = [set(u) for u in units]
            # average publication year per unit, for the overlay colouring
            self._avg_year = {}
            try:
                from orangebib.counting import to_years, first_column, YEAR_COLUMNS
                ycol = first_column(self._df.columns, YEAR_COLUMNS)
                if ycol:
                    sums, counts = {}, {}
                    for u_set, y in zip(self._units, to_years(self._df[ycol])):
                        if y == y:
                            for u in u_set:
                                sums[u] = sums.get(u, 0.0) + y
                                counts[u] = counts.get(u, 0) + 1
                    self._avg_year = {u: round(sums[u] / counts[u], 2) for u in sums}
            except Exception:  # noqa: BLE001
                logger.warning("average year per unit failed", exc_info=True)
            nodes, edges = collaboration_network(units, lv, self.top_n, self.min_collab)
            self._send(nodes, edges)
            self._draw(nodes, edges)
            n_label = LEVELS[self.level_index][0].lower()
            self.Information.built(len(nodes), n_label, len(edges), source)
            if edges.empty:
                self.Warning.few_links()

        def _send(self, nodes, edges):
            names = list(nodes["Node"]) if not nodes.empty else []
            idx = {n: i for i, n in enumerate(names)}
            G = nx.Graph(); G.add_nodes_from(range(len(names)))
            for a, b, w in edges.itertuples(index=False):
                G.add_edge(idx[a], idx[b], weight=int(w))
            self._comm = [0] * len(names)
            if G.number_of_edges():
                try:
                    from networkx.algorithms.community import louvain_communities
                    for cid, c in enumerate(louvain_communities(G, weight="weight", seed=42)):
                        for n in c:
                            self._comm[n] = cid
                except Exception:  # noqa: BLE001
                    pass
            self._G = G
            nd = nodes.copy()
            if not nd.empty:
                nd["Community"] = self._comm
            self._ndf = nd
            self.Outputs.node_data.send(_df_to_table(nd))
            self.Outputs.edge_data.send(_df_to_table(edges))
            if names:
                m = pd.DataFrame(0, index=names, columns=names, dtype=float)
                for a, b, w in edges.itertuples(index=False):
                    m.loc[a, b] = w; m.loc[b, a] = w
                m.insert(0, "Unit", names)
                self.Outputs.matrix.send(_df_to_table(m.reset_index(drop=True)))
            else:
                self.Outputs.matrix.send(None)

        # --------------------------------------------------------------- plot
        def _draw(self, nodes, edges):
            """Hand the network to the shared network view."""
            self._nodes = list(nodes["Node"]) if not nodes.empty else []
            if not self._nodes:
                self.panel.clear()
                return
            idx = {n: i for i, n in enumerate(self._nodes)}
            self._edges = [(idx[a], idx[b], int(w)) for a, b, w in edges.itertuples(index=False)]
            single_lbl, multi_lbl = LEVEL_LABELS[self._level()]
            tips = [f"{r['Node']}\n"
                    f"documents: {int(r['Documents'])}\n"
                    f"{single_lbl}: {int(r[single_lbl])}, {multi_lbl}: {int(r[multi_lbl])}\n"
                    f"partners: {int(r['Partners'])}, "
                    f"link strength: {int(r['Total link strength'])}"
                    for _, r in nodes.iterrows()]
            attrs = {c: [float(v) for v in nodes[c]] for c in nodes.columns if c != "Node"}
            if self._avg_year:
                attrs["Average year"] = [self._avg_year.get(n, float("nan")) for n in self._nodes]
            self.panel.set_network(self._nodes, list(nodes["Total link strength"]), self._edges,
                                   attrs=attrs, tips=tips, size_name="total link strength")
            # the groups of the view go to the node table
            nd = nodes.copy()
            nd["Community"] = [g + 1 for g in self.panel.groups]
            self._ndf = nd
            self.Outputs.node_data.send(_df_to_table(nd))

        def _on_selection(self, picked):
            """Selected units and the documents they (co-)authored."""
            if self._ndf is None or not picked:
                self.Outputs.selected_nodes.send(None)
                self.Outputs.selected_documents.send(None)
                return
            nd = self._ndf.copy()
            nd["Community"] = [g + 1 for g in self.panel.groups]
            self.Outputs.node_data.send(_df_to_table(nd))
            self.Outputs.selected_nodes.send(_df_to_table(nd.iloc[picked]))
            names = {self._nodes[i] for i in picked}
            rows = [r for r, units in enumerate(self._units) if units & names]
            ok = self._data is not None and rows and max(rows) < len(self._data)
            self.Outputs.selected_documents.send(self._data[rows] if ok else None)


if __name__ == "__main__" and HAS_ORANGE:
    WidgetPreview(OWCollaboration).run()
