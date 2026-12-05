# -*- coding: utf-8 -*-
"""
Open Science Widget
==================
Detect open-science practices per paper — open access, data availability,
code/software availability, preprints and preregistration — from abstracts /
DOIs, using `biblium.addons.open_science.analyze_open_science`. Reports
per-paper flags and the corpus-level shares.
"""

import logging
from typing import Optional

import numpy as np
import pandas as pd

from AnyQt.QtCore import Qt, QThread, pyqtSignal
from AnyQt.QtWidgets import QLabel, QComboBox, QPushButton, QGridLayout, QProgressBar

import pyqtgraph as pg

from Orange.data import Table, Domain, ContinuousVariable, StringVariable
from Orange.widgets import gui, settings
from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.widgets.utils.widgetpreview import WidgetPreview

try:
    from biblium.addons.open_science import analyze_open_science
    HAS_BIBLIUM = True
except Exception:  # noqa: BLE001
    HAS_BIBLIUM = False
    analyze_open_science = None

logger = logging.getLogger(__name__)


def _table_to_df(table: Optional[Table]) -> pd.DataFrame:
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


def _df_to_table(df: Optional[pd.DataFrame]) -> Optional[Table]:
    if df is None or df.empty:
        return None
    df = df.copy()
    for c in df.columns:
        if df[c].apply(lambda v: isinstance(v, (list, tuple))).any():
            df[c] = df[c].apply(lambda v: "; ".join(map(str, v)) if isinstance(v, (list, tuple)) else v)
    attrs, metas, ac, mc = [], [], [], []
    for c in df.columns:
        if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c]):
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
        M[:, i] = [("" if (v is None or (isinstance(v, float) and v != v)) else str(v)) for v in df[c]]
    return Table.from_numpy(domain, X, metas=M)


def _pick(df, cands, default):
    for c in cands:
        if c in df.columns:
            return c
    return default


#: (label, key in Biblium's statistics): indicators reported as shares
SHARE_STATS = [
    ("Open access", "open_access"), ("Data availability statement", "data_statement"),
    ("Data available", "data_available"), ("Code availability statement", "code_statement"),
    ("Code available", "code_available"), ("Preprint", "preprint"),
    ("Preregistered", "preregistered"),
]
#: (label, per-paper column) for sending documents on
PRACTICES = [
    ("Open access", "is_open_access"), ("Data available", "data_available"),
    ("Data availability statement", "has_data_statement"),
    ("Code available", "code_available"), ("Preprint", "has_preprint"),
    ("Preregistered", "is_preregistered"),
]


class OSWorker(QThread):
    progress = pyqtSignal(str)
    finished = pyqtSignal(object, object, str)  # summary_df, stats, error

    def __init__(self, df, doi, title, abstract, year, oa):
        super().__init__()
        self._df = df; self._doi = doi; self._title = title
        self._abstract = abstract; self._year = year; self._oa = oa

    def run(self):
        try:
            self.progress.emit("Detecting open-science practices...")
            res = analyze_open_science(
                self._df, doi_col=self._doi, title_col=self._title,
                abstract_col=self._abstract, year_col=self._year,
                oa_col=self._oa, verbose=False)
            self.finished.emit(res.summary_df, res.aggregate_stats, "")
        except Exception as exc:  # noqa: BLE001
            logger.exception("open science failed")
            self.finished.emit(None, None, f"{type(exc).__name__}: {exc}")


class OWOpenScience(OWWidget):
    """Detect open-science practices per paper."""

    name = "Open Science"
    description = "Open access, data/code availability, preprints, preregistration"
    icon = "icons/open_science.svg"
    priority = 810
    keywords = ["open science", "open access", "data availability", "code",
                "preprint", "reproducibility", "fair"]
    category = "Biblium"

    class Inputs:
        data = Input("Data", Table, doc="Bibliographic data (needs Abstract/DOI)")

    class Outputs:
        per_paper = Output("Per-paper", Table, doc="Open-science flags per paper")
        summary = Output("Summary", Table, doc="Corpus-level shares")
        selected = Output("Selected Documents", Table,
                          doc="Input documents with the chosen open-science practice")

    doi_col = settings.Setting("")
    title_col = settings.Setting("")
    abstract_col = settings.Setting("")
    pdf_folder = settings.Setting("")

    want_main_area = True
    resizing_enabled = True

    class Error(OWWidget.Error):
        no_data = Msg("No input data")
        no_biblium = Msg("Biblium addons are required (biblium>=2.19.1).")
        compute_error = Msg("Computation error: {}")

    class Information(OWWidget.Information):
        done = Msg("Analyzed {} papers")

    def __init__(self):
        super().__init__()
        from orangebib.uihelp import visible_scrollbar; visible_scrollbar(self)
        self._data = None
        self._df = None
        self._worker = None

        box = gui.widgetBox(self.controlArea, "Columns")
        grid = QGridLayout()
        grid.addWidget(QLabel("Abstract:"), 0, 0)
        self.abs_combo = QComboBox()
        self.abs_combo.currentTextChanged.connect(lambda t: setattr(self, "abstract_col", t))
        grid.addWidget(self.abs_combo, 0, 1)
        grid.addWidget(QLabel("Title:"), 1, 0)
        self.title_combo = QComboBox()
        self.title_combo.currentTextChanged.connect(lambda t: setattr(self, "title_col", t))
        grid.addWidget(self.title_combo, 1, 1)
        grid.addWidget(QLabel("DOI:"), 2, 0)
        self.doi_combo = QComboBox()
        self.doi_combo.currentTextChanged.connect(lambda t: setattr(self, "doi_col", t))
        grid.addWidget(self.doi_combo, 2, 1)
        box.layout().addLayout(grid)

        sbox = gui.widgetBox(self.controlArea, "Send on")
        sbox.layout().addWidget(QLabel("Documents with:"))
        self.practice_combo = QComboBox()
        self.practice_combo.addItems(["(none)"] + [label for label, _ in PRACTICES])
        self.practice_combo.currentTextChanged.connect(lambda _t: self._send_selected())
        sbox.layout().addWidget(self.practice_combo)
        self.sel_label = QLabel(
            "The chosen documents go to the output 'Selected Documents'. Connect it to "
            "Open Access Finder to look for their free PDFs and download them.")
        self.sel_label.setWordWrap(True)
        self.sel_label.setStyleSheet("color: #555;")
        sbox.layout().addWidget(self.sel_label)
        self.pdf_btn = QPushButton("Find and download their PDFs…")
        self.pdf_btn.setToolTip(
            "Looks up the free (open-access) copies of the chosen documents in OpenAlex by "
            "DOI and saves the PDFs into a folder, named FirstAuthor_Year_Title.pdf. "
            "Needs the OpenAlex API key (set in Bibliographic Data or OpenAlex Enrichment).")
        self.pdf_btn.clicked.connect(self._download_pdfs)
        sbox.layout().addWidget(self.pdf_btn)

        self.run_btn = QPushButton("Analyze")
        self.run_btn.setMinimumHeight(34)
        self.run_btn.clicked.connect(self._compute)
        self.controlArea.layout().addWidget(self.run_btn)
        self.progress_bar = QProgressBar(); self.progress_bar.setVisible(False)
        self.controlArea.layout().addWidget(self.progress_bar)
        self.status_label = QLabel(""); self.status_label.setWordWrap(True)
        self.controlArea.layout().addWidget(self.status_label)
        self.controlArea.layout().addStretch(1)

        self.summary_label = QLabel("No data"); self.summary_label.setWordWrap(True)
        self.mainArea.layout().addWidget(self.summary_label)
        self.graph = pg.PlotWidget(background="w")
        self.graph.getPlotItem().showGrid(x=False, y=False, alpha=0.2)
        self.graph.setLabel("bottom", "Share of documents (%)")
        self.graph.setXRange(0, 100)
        self.mainArea.layout().addWidget(self.graph)

        if not HAS_BIBLIUM:
            self.Error.no_biblium()
            self.run_btn.setEnabled(False)

    def _year_col(self):
        for c in (self._df.columns if self._df is not None else []):
            if str(c).lower() in ("year", "publication year", "py",
                                  "publication_year", "oa_publication_year"):
                return c
        return "Year"

    def _oa_col(self):
        for c in ("oa_is_oa", "oa_status", "Open Access", "open_access"):
            if self._df is not None and c in self._df.columns:
                return c
        return None

    @Inputs.data
    def set_data(self, data):
        self.Error.clear(); self.Information.clear()
        if not HAS_BIBLIUM:
            self.Error.no_biblium()
        self._data = data
        self._df = _table_to_df(data) if data is not None else None
        cols = list(self._df.columns) if self._df is not None else []
        self._fill(self.abs_combo, ["Processed Abstract", "Abstract", "AB"], cols, self.abstract_col)
        self._fill(self.title_combo, ["Title", "TI", "Document Title"], cols, self.title_col)
        self._fill(self.doi_combo, ["DOI", "doi", "oa_doi"], cols, self.doi_col)
        if data is None:
            self.Error.no_data()

    @staticmethod
    def _fill(combo, prefer, cols, current):
        ordered = [c for c in prefer if c in cols] + [c for c in cols if c not in prefer]
        combo.blockSignals(True); combo.clear(); combo.addItems(ordered)
        if current in ordered:
            combo.setCurrentText(current)
        combo.blockSignals(False)

    def _compute(self):
        self.Error.clear(); self.Information.clear()
        if not HAS_BIBLIUM:
            self.Error.no_biblium(); return
        if self._df is None or self._df.empty:
            self.Error.no_data(); return
        self.run_btn.setEnabled(False)
        self.progress_bar.setVisible(True); self.progress_bar.setRange(0, 0)
        self.status_label.setText("Starting...")
        self._worker = OSWorker(
            self._df, self.doi_combo.currentText() or "DOI",
            self.title_combo.currentText() or "Title",
            self.abs_combo.currentText() or "Abstract",
            self._year_col(), self._oa_col())
        self._worker.progress.connect(lambda m: self.status_label.setText(m), Qt.QueuedConnection)
        self._worker.finished.connect(self._on_finished, Qt.QueuedConnection)
        self._worker.start()

    def _on_finished(self, summary_df, stats, error):
        self.run_btn.setEnabled(True)
        self.progress_bar.setVisible(False); self.progress_bar.setRange(0, 100)
        if error or summary_df is None:
            self.status_label.setText("Failed")
            self.Error.compute_error(error or "unknown error")
            self.Outputs.per_paper.send(None); self.Outputs.summary.send(None)
            return
        n = len(summary_df)
        self.status_label.setText(f"Done — {n} papers")
        self.Information.done(n)
        stats = stats or {}
        # Shares are plotted and tabulated as shares; the number of papers and
        # the mean scores are of another kind and are reported in the text.
        stat_rows = []
        for label, key in SHARE_STATS:
            if f"{key}_pct" in stats:
                stat_rows.append({"Indicator": label,
                                  "Documents": int(stats.get(f"{key}_count", 0)),
                                  "Share (%)": round(float(stats[f"{key}_pct"]), 2)})
        stat_df = pd.DataFrame(stat_rows, columns=["Indicator", "Documents", "Share (%)"])
        self._render(stat_df)
        total = int(stats.get("total_papers", n))
        text = f"<b>{total}</b> documents analysed."
        if "mean_open_science_score" in stats:
            text += (f" Open-science score: mean {stats['mean_open_science_score']:.1f}, "
                     f"median {stats.get('median_open_science_score', float('nan')):.1f}")
        if "mean_fair_score" in stats:
            text += f"; mean FAIR score {stats['mean_fair_score']:.1f}"
        levels = [(name, int(stats.get(f"{name}_count", 0)))
                  for name in ("exemplary", "open", "partial", "minimal", "closed")]
        if any(c for _, c in levels):
            text += ".<br>Openness level: " + ", ".join(f"{name} {c}" for name, c in levels)
        self.summary_label.setText(text + ".")
        self._per_paper = summary_df
        self.Outputs.per_paper.send(_df_to_table(summary_df))
        self.Outputs.summary.send(_df_to_table(stat_df))
        self._send_selected()

    def _send_selected(self):
        """Input documents with the practice chosen under 'Send on'."""
        per_paper = getattr(self, "_per_paper", None)
        column = dict(PRACTICES).get(self.practice_combo.currentText())
        if (per_paper is None or column is None or column not in per_paper.columns
                or self._data is None or len(per_paper) != len(self._data)):
            self.Outputs.selected.send(None)
            return
        flags = per_paper[column].map(lambda v: str(v).strip().lower() in ("true", "1", "1.0", "yes"))
        rows = [i for i, f in enumerate(flags) if f]
        self.Outputs.selected.send(self._data[rows] if rows else None)

    def _selected_rows(self):
        per_paper = getattr(self, "_per_paper", None)
        column = dict(PRACTICES).get(self.practice_combo.currentText())
        if (per_paper is None or column is None or column not in per_paper.columns
                or self._df is None or len(per_paper) != len(self._df)):
            return []
        flags = per_paper[column].map(lambda v: str(v).strip().lower() in ("true", "1", "1.0", "yes"))
        return [i for i, f in enumerate(flags) if f]

    def _download_pdfs(self):
        """Look up the free copies of the chosen documents and save their PDFs."""
        from AnyQt.QtWidgets import QFileDialog
        rows = self._selected_rows()
        doi = self.doi_combo.currentText()
        if not rows:
            self.status_label.setText("Analyze first, and choose a practice under 'Send on'.")
            return
        if not doi or doi not in self._df.columns:
            self.status_label.setText("Choose the DOI column; the PDFs are looked up by DOI.")
            return
        folder = QFileDialog.getExistingDirectory(self, "Folder for the PDFs", self.pdf_folder or "")
        if not folder:
            return
        self.pdf_folder = folder
        try:
            from orangebib.widgets.owoafinder import OAWorker
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Open Access Finder is not available: {exc}")
            return
        title = self.title_combo.currentText() if hasattr(self, "title_combo") else ""
        self.pdf_btn.setEnabled(False)
        self.progress_bar.setVisible(True); self.progress_bar.setRange(0, 0)
        self.status_label.setText(f"Looking up {len(rows)} documents in OpenAlex…")
        self._pdf_worker = OAWorker(self._df.iloc[rows], doi,
                                    title if title in self._df.columns else "", "")
        self._pdf_worker.finished.connect(self._on_pdf_lookup, Qt.QueuedConnection)
        self._pdf_worker.start()

    def _on_pdf_lookup(self, found, error):
        from orangebib.widgets.owoafinder import PDFWorker
        if found is None or found.empty or (error and error != "Cancelled"):
            self.pdf_btn.setEnabled(True); self.progress_bar.setVisible(False)
            self.status_label.setText(error or "No document with a DOI was found in OpenAlex.")
            return
        items = []
        for _, r in found.iterrows():
            others = [u.strip() for u in str(r.get("Other PDF URLs", "") or "").split("|") if u.strip()]
            if r.get("PDF URL") or others:
                items.append({"url": r.get("PDF URL", ""), "urls": others,
                              "author": r.get("First author", ""), "year": r.get("Year", ""),
                              "title": r.get("Title", "")})
        self._pdf_total = len(found)
        if not items:
            self.pdf_btn.setEnabled(True); self.progress_bar.setVisible(False)
            self.status_label.setText(
                f"None of the {len(found)} documents has a free PDF listed in OpenAlex.")
            return
        self.progress_bar.setRange(0, 100); self.progress_bar.setValue(0)
        self.status_label.setText(f"Downloading {len(items)} PDFs…")
        self._pdf_worker = PDFWorker(items, self.pdf_folder)
        self._pdf_worker.progress.connect(
            lambda pct, msg: (self.progress_bar.setValue(pct), self.status_label.setText(msg)),
            Qt.QueuedConnection)
        self._pdf_worker.finished.connect(self._on_pdfs_saved, Qt.QueuedConnection)
        self._pdf_worker.start()

    def _on_pdfs_saved(self, results):
        self.pdf_btn.setEnabled(True); self.progress_bar.setVisible(False)
        saved = sum(1 for r in results if r.get("status") in ("saved", "already there"))
        self.status_label.setText(
            f"{saved} PDFs are in {self.pdf_folder} ({len(results)} documents had a PDF link, "
            f"of {getattr(self, '_pdf_total', len(results))} looked up). For the reasons of "
            "failed downloads use Open Access Finder, which lists them per document.")

    def _render(self, stat_df):
        self.graph.clear()
        if stat_df is None or stat_df.empty:
            return
        d = stat_df.iloc[::-1].reset_index(drop=True)       # first indicator on top
        ys = list(range(len(d)))
        widths = list(d["Share (%)"].astype(float))
        bar = pg.BarGraphItem(x0=0, y=ys, height=0.6, width=widths,
                              brush=pg.mkBrush("#5aa454"))
        self.graph.addItem(bar)
        for y, w, c in zip(ys, widths, d["Documents"]):
            label = pg.TextItem(f"{w:.1f}% ({int(c)})", color=(60, 60, 60), anchor=(0, 0.5))
            label.setPos(w + 1, y)
            self.graph.addItem(label)
        self.graph.getAxis("left").setTicks([[(i, str(d.iloc[i]["Indicator"])) for i in ys]])
        self.graph.setYRange(-1, len(d))
        self.graph.setXRange(0, 115)

    def onDeleteWidget(self):
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(2000)
        super().onDeleteWidget()


if __name__ == "__main__":
    WidgetPreview(OWOpenScience).run()
