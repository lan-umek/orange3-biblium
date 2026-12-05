# -*- coding: utf-8 -*-
"""
Bibliographic Coupling Widget
=============================
Documents become nodes, linked when they share cited references. Shows the
current research fronts of a field. Works with any references column
(text references of Scopus or Web of Science, or OpenAlex ids).

The network is computed by ``orangebib.networks`` and drawn by the shared
network view (``orangebib.netpanel``), which provides the choice of groups,
labels, overlay colouring, node selection, image and network export.
"""

import logging
from typing import List

import numpy as np
import pandas as pd

from AnyQt.QtCore import Qt, QThread, pyqtSignal
from AnyQt.QtWidgets import QLabel, QComboBox, QPushButton, QGridLayout, QProgressBar

from Orange.data import Table, Domain, ContinuousVariable, StringVariable
from Orange.widgets import gui, settings
from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.widgets.utils.widgetpreview import WidgetPreview

from orangebib import networks
from orangebib.netpanel import NetworkPanel

logger = logging.getLogger(__name__)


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


class NetWorker(QThread):
    finished = pyqtSignal(object, str)

    def __init__(self, func):
        super().__init__()
        self._func = func

    def run(self):
        try:
            self.finished.emit(self._func(), "")
        except Exception as exc:  # noqa: BLE001
            logger.exception("network computation failed")
            self.finished.emit(None, f"{type(exc).__name__}: {exc}")


class OWBibCoupling(OWWidget):
    """Document-level bibliographic coupling network."""

    name = "Bibliographic Coupling"
    description = "Network of documents that share references (research fronts)"
    icon = "icons/bib_coupling.svg"
    priority = 440
    keywords = ["bibliographic coupling", "references", "network", "shared", "coupling"]
    category = "Biblium"

    class Inputs:
        data = Input("Data", Table, doc="Bibliographic data with references")

    class Outputs:
        node_data = Output("Node Data", Table, doc="Documents with coupling strength, citations, group and year")
        edge_data = Output("Edge Data", Table,
                           doc="Links (From, To, Weight); can be drawn by Plot Bibliometric Network")
        selected_nodes = Output("Selected Nodes", Table, doc="The nodes selected in the picture")
        selected_documents = Output("Selected Documents", Table,
                                    doc="The selected documents, with all their columns")

    refs_col = settings.Setting("")
    top_n = settings.Setting(200)
    min_shared = settings.Setting(5)
    # options of the network view
    net_partition = settings.Setting("Louvain")
    net_show_labels = settings.Setting(True)
    net_label_top = settings.Setting(15)
    net_color_by = settings.Setting("Groups")
    net_font = settings.Setting(8)
    net_hide_isolated = settings.Setting(False)
    net_largest_only = settings.Setting(False)

    want_main_area = True
    resizing_enabled = True

    class Error(OWWidget.Error):
        no_data = Msg("No input data")
        no_refs = Msg("The data have no column with cited references. Export the references "
                      "from the database, or run OpenAlex Enrichment with 'referenced_works'.")
        compute_error = Msg("{}")

    class Warning(OWWidget.Warning):
        too_few = Msg("Too few coupled documents: lower 'Min shared references'")

    class Information(OWWidget.Information):
        built = Msg("{} documents, {} coupling links")

    def __init__(self):
        super().__init__()
        from orangebib.uihelp import visible_scrollbar; visible_scrollbar(self)
        self._data = None
        self._df = None
        self._worker = None
        self._net = None

        box = gui.widgetBox(self.controlArea, "Coupling")
        grid = QGridLayout()
        grid.addWidget(QLabel("References column:"), 0, 0)
        self.refs_combo = QComboBox()
        self.refs_combo.setToolTip("Only columns that hold cited references are offered")
        self.refs_combo.currentTextChanged.connect(lambda t: setattr(self, "refs_col", t))
        grid.addWidget(self.refs_combo, 0, 1)
        box.layout().addLayout(grid)
        gui.spin(box, self, "top_n", 20, 2000, label="Top N documents:", callback=self._rebuild)
        gui.spin(box, self, "min_shared", 1, 100, label="Min shared references:", callback=self._rebuild)

        self.run_btn = QPushButton("Build")
        self.run_btn.setMinimumHeight(34)
        self.run_btn.clicked.connect(self._rebuild)
        self.controlArea.layout().addWidget(self.run_btn)
        self.progress_bar = QProgressBar(); self.progress_bar.setVisible(False)
        self.controlArea.layout().addWidget(self.progress_bar)
        self.status_label = QLabel(""); self.status_label.setWordWrap(True)
        self.controlArea.layout().addWidget(self.status_label)

        self.panel = NetworkPanel(self, self.controlArea.layout(), self.mainArea.layout(),
                                  on_selection=self._on_selection, default_name="bibliographic_coupling")
        self.controlArea.layout().addStretch(1)

    @Inputs.data
    def set_data(self, data):
        self.Error.clear(); self.Warning.clear(); self.Information.clear()
        self._data = data
        self._df = _table_to_df(data) if data is not None else None
        self._net = None
        self.panel.clear()
        cols = networks.reference_columns(self._df.columns) if self._df is not None else []
        self.refs_combo.blockSignals(True)
        self.refs_combo.clear()
        self.refs_combo.addItems(cols)
        if self.refs_col in cols:
            self.refs_combo.setCurrentText(self.refs_col)
        elif cols:
            self.refs_col = cols[0]
        self.refs_combo.blockSignals(False)
        self._send(None)
        if data is None:
            self.Error.no_data()
        elif not cols:
            self.Error.no_refs()

    def _rebuild(self):
        self.Error.clear(); self.Warning.clear(); self.Information.clear()
        if self._df is None or self._df.empty:
            self.Error.no_data(); return
        refs = self.refs_combo.currentText()
        if not refs or refs not in self._df.columns:
            self.Error.no_refs(); return
        if self._worker is not None and self._worker.isRunning():
            return
        self.run_btn.setEnabled(False)
        self.progress_bar.setVisible(True); self.progress_bar.setRange(0, 0)
        self.status_label.setText("Computing…")
        df, top_n, thr = self._df, self.top_n, self.min_shared
        self._worker = NetWorker(lambda: networks.coupling_network(df, refs, top_n, thr))
        self._worker.finished.connect(self._on_finished, Qt.QueuedConnection)
        self._worker.start()

    def _on_finished(self, net, error):
        self.run_btn.setEnabled(True)
        self.progress_bar.setVisible(False); self.progress_bar.setRange(0, 100)
        if error or net is None:
            self.status_label.setText("Failed")
            self.Error.compute_error(error or "unknown error")
            self._send(None)
            return
        if len(net["names"]) < 2 or not net["edges"]:
            self.status_label.setText("")
            self.Warning.too_few()
            self.panel.clear()
            self._send(None)
            return
        self._net = net
        self.panel.set_network(net["names"], net["sizes"], net["edges"], attrs=net["attrs"],
                               tips=net["tips"], size_name="coupling strength")
        self.status_label.setText(f"{len(net['names'])} nodes, {len(net['edges'])} links")
        self.Information.built(len(net["names"]), len(net["edges"]))
        self._send(net)

    # ------------------------------------------------------------- outputs
    def _node_frame(self, rows=None):
        cols = self.panel.node_table()
        frame = pd.DataFrame(cols)
        return frame.iloc[rows] if rows is not None else frame

    def _send(self, net):
        if net is None:
            self.Outputs.node_data.send(None)
            self.Outputs.edge_data.send(None)
            self.Outputs.selected_nodes.send(None)
            self.Outputs.selected_documents.send(None)
            return
        self.Outputs.node_data.send(_df_to_table(self._node_frame()))
        names = net["names"]
        edges = pd.DataFrame([{"From": names[i], "To": names[j], "Weight": w}
                              for i, j, w in net["edges"]])
        self.Outputs.edge_data.send(_df_to_table(edges))
        self._on_selection(sorted(self.panel.selected))

    def _on_selection(self, nodes: List[int]):
        if self._net is None or not nodes:
            self.Outputs.selected_nodes.send(None)
            self.Outputs.selected_documents.send(None)
            return
        # groups may have changed (another method chosen): refresh the node table too
        self.Outputs.node_data.send(_df_to_table(self._node_frame()))
        self.Outputs.selected_nodes.send(_df_to_table(self._node_frame(nodes)))
        rows = sorted({r for n in nodes for r in self._net["rows"][n]})
        ok = self._data is not None and rows and max(rows) < len(self._data)
        self.Outputs.selected_documents.send(self._data[rows] if ok else None)

    def onDeleteWidget(self):
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(2000)
        super().onDeleteWidget()


if __name__ == "__main__":
    WidgetPreview(OWBibCoupling).run()
