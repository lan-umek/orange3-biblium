"""A network view shared by the network widgets (Qt, pyqtgraph).

It draws a network given as node names, node sizes and edges, and adds what
every network widget needs: a choice of how nodes are divided into groups,
labels, colouring by group or by a numeric attribute (an overlay, e.g. by
average year, with a legend), selecting nodes by clicking, saving the picture
and exporting the network (Pajek, GraphML, GEXF, CSV).

A widget creates one ``NetworkPanel``, calls ``set_network`` when it has
computed its network, and receives the selected nodes through ``on_selection``.
The panel keeps its options in the attributes ``net_partition``,
``net_show_labels``, ``net_label_top``, ``net_color_by`` and ``net_font`` of
the widget, which declares them as settings to have them saved.
"""
from __future__ import annotations

import logging
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pyqtgraph as pg
from AnyQt.QtCore import Qt
from AnyQt.QtGui import QColor, QFont
from AnyQt.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QGridLayout,
                             QGroupBox, QLabel, QPushButton, QSpinBox, QVBoxLayout)

from orangebib import netexport
from orangebib.plotexport import save_widget_image

logger = logging.getLogger(__name__)

PALETTE = ["#4a90d9", "#e8743b", "#5aa454", "#c0504d", "#8064a2", "#1aa8a8",
           "#d9a441", "#9b59b6", "#16a085", "#e74c3c", "#2c3e50", "#f39c12",
           "#7f8c8d", "#2ecc71", "#d35400", "#34495e"]
GROUPS = "Groups"


def ramp_color(t: float) -> QColor:
    """Colour of the overlay scale for ``t`` in 0..1: blue (low, old) through
    green to yellow (high, recent), the scale usual for overlay maps."""
    stops = [(0.0, (68, 1, 84)), (0.25, (59, 82, 139)), (0.5, (33, 145, 140)),
             (0.75, (94, 201, 98)), (1.0, (253, 231, 37))]
    t = float(min(1.0, max(0.0, t)))
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        if t <= t1:
            f = (t - t0) / (t1 - t0) if t1 > t0 else 0.0
            return QColor(*[int(round(a + (b - a) * f)) for a, b in zip(c0, c1)])
    return QColor(*stops[-1][1])


class NetworkPanel:
    def __init__(self, owner, control_layout, main_layout,
                 on_selection: Optional[Callable[[List[int]], None]] = None,
                 default_name: str = "network", directed: bool = False):
        self.owner = owner
        self.on_selection = on_selection
        self.default_name = default_name
        self.directed = directed
        self.names: List[str] = []
        self.sizes: List[float] = []
        self.edges: List[Tuple[int, int, float]] = []
        self.attrs: Dict[str, Sequence[Any]] = {}
        self.tips: List[str] = []
        self.pos: Dict[int, Tuple[float, float]] = {}
        self.groups: List[int] = []
        self.selected: set = set()
        self.hidden: set = set()
        self._fixed_positions = False

        # ---- picture
        self.graph = pg.PlotWidget(background="w")
        self.graph.hideAxis("bottom"); self.graph.hideAxis("left")
        self.graph.setAspectLocked(True)
        self._scatter = pg.ScatterPlotItem(hoverable=True)
        self._scatter.sigClicked.connect(self._clicked)
        self._tip = pg.TextItem(color="k", fill=pg.mkBrush(255, 255, 220, 235), anchor=(0, 1))
        self._tip.setZValue(100); self._tip.hide()
        self.graph.scene().sigMouseMoved.connect(self._hover)
        main_layout.addWidget(self.graph)
        self.legend = QLabel("")
        self.legend.setWordWrap(True)
        main_layout.addWidget(self.legend)

        # ---- options
        box = QGroupBox("Network view")
        lay = QVBoxLayout(box)
        grid = QGridLayout()
        grid.addWidget(QLabel("Groups by:"), 0, 0)
        self.partition_combo = QComboBox()
        self.partition_combo.addItems(netexport.PARTITION_METHODS)
        self.partition_combo.setCurrentText(self._get("net_partition", "Louvain"))
        self.partition_combo.setToolTip("How the nodes are divided into groups (communities)")
        self.partition_combo.currentTextChanged.connect(self._on_partition)
        grid.addWidget(self.partition_combo, 0, 1)
        grid.addWidget(QLabel("Colour by:"), 1, 0)
        self.color_combo = QComboBox()
        self.color_combo.addItem(GROUPS)
        self.color_combo.setToolTip("Groups, or an overlay by a numeric property of the nodes "
                                    "(for instance the average publication year)")
        self.color_combo.currentTextChanged.connect(self._on_color)
        grid.addWidget(self.color_combo, 1, 1)
        grid.addWidget(QLabel("Labels for top:"), 2, 0)
        self.label_spin = QSpinBox()
        self.label_spin.setRange(0, 1000)
        self.label_spin.setSpecialValueText("all nodes")
        self.label_spin.setValue(int(self._get("net_label_top", 30)))
        self.label_spin.setToolTip("Label only this many of the largest nodes (0 = all)")
        self.label_spin.valueChanged.connect(lambda v: self._set_and_draw("net_label_top", v))
        grid.addWidget(self.label_spin, 2, 1)
        grid.addWidget(QLabel("Label size:"), 3, 0)
        self.font_spin = QSpinBox()
        self.font_spin.setRange(5, 24)
        self.font_spin.setValue(int(self._get("net_font", 8)))
        self.font_spin.valueChanged.connect(lambda v: self._set_and_draw("net_font", v))
        grid.addWidget(self.font_spin, 3, 1)
        lay.addLayout(grid)
        self.labels_cb = QCheckBox("Show labels")
        self.labels_cb.setChecked(bool(self._get("net_show_labels", True)))
        self.labels_cb.toggled.connect(lambda c: self._set_and_draw("net_show_labels", c))
        lay.addWidget(self.labels_cb)
        self.isolated_cb = QCheckBox("Hide isolated nodes")
        self.isolated_cb.setToolTip("Leave out the nodes that have no link to any other node.")
        self.isolated_cb.setChecked(bool(self._get("net_hide_isolated", False)))
        self.isolated_cb.toggled.connect(lambda c: self._set_filter("net_hide_isolated", c))
        lay.addWidget(self.isolated_cb)
        self.largest_cb = QCheckBox("Largest connected component only")
        self.largest_cb.setToolTip("Show only the largest group of nodes that are linked, "
                                   "directly or through other nodes.")
        self.largest_cb.setChecked(bool(self._get("net_largest_only", False)))
        self.largest_cb.toggled.connect(lambda c: self._set_filter("net_largest_only", c))
        lay.addWidget(self.largest_cb)
        self.sel_label = QLabel("Click a node to select it; Ctrl+click adds to the selection.")
        self.sel_label.setWordWrap(True)
        self.sel_label.setStyleSheet("color: #555;")
        lay.addWidget(self.sel_label)
        clear = QPushButton("Clear selection")
        clear.clicked.connect(self.clear_selection)
        lay.addWidget(clear)
        export = QPushButton("Export network…")
        export.setToolTip("Pajek (.net with .clu and .vec), GraphML, GEXF (Gephi) or CSV")
        export.clicked.connect(self.export)
        lay.addWidget(export)
        image = QPushButton("Save image…")
        image.clicked.connect(lambda: save_widget_image(self.owner, self.graph, self.default_name))
        lay.addWidget(image)
        control_layout.addWidget(box)
        self.box = box

    # ------------------------------------------------------------ settings
    def _get(self, name, default):
        return getattr(self.owner, name, default)

    def _set_and_draw(self, name, value):
        try:
            setattr(self.owner, name, value)
        except Exception:  # noqa: BLE001
            pass
        self.draw()

    def _on_partition(self, text):
        try:
            setattr(self.owner, "net_partition", text)
        except Exception:  # noqa: BLE001
            pass
        self._repartition()
        self.draw()
        self._notify()

    def _on_color(self, text):
        if text:
            try:
                setattr(self.owner, "net_color_by", text)
            except Exception:  # noqa: BLE001
                pass
            self.draw()

    # ---------------------------------------------------------------- data
    def _set_filter(self, name, value):
        try:
            setattr(self.owner, name, value)
        except Exception:  # noqa: BLE001
            pass
        self._apply_filter(relayout=True)
        self.draw()
        self._notify()

    def _apply_filter(self, relayout=False):
        """Work out which nodes are hidden (isolated ones, or everything
        outside the largest component). The nodes keep their numbers."""
        n = len(self.names)
        keep = netexport.visible_nodes(
            n, self.edges, hide_isolated=self.isolated_cb.isChecked(),
            largest_only=self.largest_cb.isChecked())
        self.hidden = set(range(n)) - set(keep)
        self.selected -= self.hidden
        if relayout and not self._fixed_positions and n:
            # spread the nodes that remain over the whole picture
            self.pos = self._layout(keep if self.hidden else None)

    def clear(self):
        self.names, self.sizes, self.edges, self.attrs, self.tips = [], [], [], {}, []
        self.pos, self.groups, self.selected = {}, [], set()
        self.hidden = set()
        self.graph.clear()
        self.legend.setText("")

    def set_network(self, names: Sequence[str], sizes: Sequence[float],
                    edges: Sequence[Tuple[int, int, float]],
                    attrs: Optional[Dict[str, Sequence[Any]]] = None,
                    tips: Optional[Sequence[str]] = None,
                    positions: Optional[Dict[int, Tuple[float, float]]] = None,
                    size_name: str = "size"):
        """Show a network. ``attrs`` are further properties of the nodes
        (name -> one value per node); the numeric ones are offered for
        colouring and all are exported. ``tips`` are hover texts."""
        self.names = [str(n) for n in names]
        self.sizes = [float(s) if s == s else 0.0 for s in sizes]
        self.edges = [(int(i), int(j), float(w)) for i, j, w in edges]
        self.attrs = dict(attrs or {})
        self.size_name = size_name
        self.tips = list(tips) if tips is not None else []
        self.selected = set()
        self.hidden = set()
        self._fixed_positions = bool(positions)
        self.pos = dict(positions) if positions else {}
        self._apply_filter(relayout=False)
        if not positions:
            self.pos = self._layout(sorted(set(range(len(self.names))) - self.hidden)
                                    if self.hidden else None)
        self._repartition()
        numeric = [k for k, v in self.attrs.items()
                   if all(isinstance(x, (int, float, np.integer, np.floating))
                          and not isinstance(x, bool) for x in v)]
        wanted = self._get("net_color_by", GROUPS)
        self.color_combo.blockSignals(True)
        self.color_combo.clear()
        self.color_combo.addItems([GROUPS] + numeric)
        self.color_combo.setCurrentText(wanted if wanted in numeric else GROUPS)
        self.color_combo.blockSignals(False)
        self.draw()

    def _layout(self, only=None):
        """Positions of the nodes; with ``only`` (a list of node numbers) the
        layout is computed for those nodes and the rest are parked at 0, 0."""
        n = len(self.names)
        try:
            import networkx as nx
            G = nx.Graph()
            members = set(range(n)) if only is None else set(only)
            G.add_nodes_from(sorted(members))
            for i, j, w in self.edges:
                if i in members and j in members:
                    G.add_edge(i, j, weight=w)
            # A spring layout of the whole network lets separate parts drift
            # apart and squeezes the main one into a small heap. So: the
            # largest connected component is laid out on its own and fills
            # the picture; every other component (a pair, a single node) gets
            # a small layout of its own on a ring around it.
            comp = netexport.components(n, [e for e in self.edges
                                            if e[0] in members and e[1] in members])
            groups: Dict[int, List[int]] = {}
            for i in sorted(members):
                groups.setdefault(comp[i], []).append(i)
            ordered = sorted(groups.values(), key=lambda g: (-len(g), g[0]))
            out = {i: (0.0, 0.0) for i in range(n)}

            def place(nodes, cx, cy, radius):
                if len(nodes) == 1:
                    out[nodes[0]] = (cx, cy)
                    return
                H = G.subgraph(nodes)
                pos = nx.spring_layout(H, weight="weight", seed=42,
                                       k=1.3 / max(len(nodes), 1) ** 0.5)
                xs = np.array([pos[v][0] for v in nodes], dtype=float)
                ys = np.array([pos[v][1] for v in nodes], dtype=float)
                mx, my = float(xs.mean()), float(ys.mean())
                span = float(np.sqrt(((xs - mx) ** 2 + (ys - my) ** 2).max())) or 1.0
                for v, x, y in zip(nodes, xs, ys):
                    out[v] = (cx + radius * (x - mx) / span, cy + radius * (y - my) / span)

            if ordered:
                place(ordered[0], 0.0, 0.0, 1.0)
                rest = ordered[1:]
                for k, nodes in enumerate(rest):
                    angle = 2 * np.pi * k / max(len(rest), 1)
                    small = min(0.12, 0.03 * len(nodes) ** 0.5 + 0.02)
                    place(nodes, 1.25 * float(np.cos(angle)), 1.25 * float(np.sin(angle)), small)
            return out
        except Exception:  # noqa: BLE001 - no networkx: a circle
            return {i: (float(np.cos(2 * np.pi * i / max(n, 1))),
                        float(np.sin(2 * np.pi * i / max(n, 1)))) for i in range(n)}

    def _repartition(self):
        try:
            self.groups = netexport.partition(len(self.names), self.edges,
                                              self.partition_combo.currentText())
        except Exception:  # noqa: BLE001
            logger.warning("partition failed", exc_info=True)
            self.groups = [0] * len(self.names)

    # ---------------------------------------------------------------- draw
    def _colors(self):
        by = self.color_combo.currentText()
        n = len(self.names)
        if by and by != GROUPS and by in self.attrs:
            vals = np.array([float(v) if v == v else np.nan for v in self.attrs[by]], dtype=float)
            known = vals[~np.isnan(vals)]
            if len(known):
                lo, hi = float(known.min()), float(known.max())
                rng = (hi - lo) or 1.0
                ramp = "".join(f'<span style="color:{ramp_color(k / 11).name()}">█</span>'
                               for k in range(12))
                self.legend.setText(f"<b>Colour — {by}:</b> {lo:.4g} {ramp} {hi:.4g}"
                                    f"&nbsp;&nbsp;&nbsp;<b>Size:</b> {self.size_name}")
                return [ramp_color((v - lo) / rng) if v == v else QColor("#bbbbbb") for v in vals]
        counts: Dict[int, int] = {}
        for g in self.groups:
            counts[g] = counts.get(g, 0) + 1
        shown = sorted(counts)[:12]
        self.legend.setText("<b>Groups:</b> " + "&nbsp;&nbsp;".join(
            f'<span style="color:{PALETTE[g % len(PALETTE)]}">■</span> {g + 1} ({counts[g]})'
            for g in shown) + (" …" if len(counts) > len(shown) else "")
            + f"&nbsp;&nbsp;&nbsp;<b>Size:</b> {self.size_name}")
        return [QColor(PALETTE[self.groups[i] % len(PALETTE)]) if i < len(self.groups)
                else QColor(PALETTE[0]) for i in range(n)]

    def draw(self):
        self.graph.clear()
        n = len(self.names)
        if n == 0:
            return
        hidden = getattr(self, "hidden", set())
        xs, ys = [], []
        for i, j, _w in self.edges:
            if i in hidden or j in hidden:
                continue
            if i in self.pos and j in self.pos:
                xs.extend([self.pos[i][0], self.pos[j][0], np.nan])
                ys.extend([self.pos[i][1], self.pos[j][1], np.nan])
        if xs:
            self.graph.addItem(pg.PlotCurveItem(
                x=np.array(xs), y=np.array(ys),
                pen=pg.mkPen((150, 150, 150, 110), width=1), connect="finite"))
        colors = self._colors()
        smax = max(self.sizes) if self.sizes and max(self.sizes) > 0 else 1.0
        spots = []
        for i in range(n):
            if i in hidden:
                continue
            sel = i in self.selected
            spots.append({"pos": self.pos.get(i, (0.0, 0.0)), "data": i,
                          "size": 8 + 24 * (self.sizes[i] / smax),
                          "brush": pg.mkBrush(colors[i]),
                          "pen": pg.mkPen("k", width=2.5) if sel else pg.mkPen("w", width=0.6)})
        self._scatter.setData(spots)
        self.graph.addItem(self._scatter)
        if self.labels_cb.isChecked():
            top = self.label_spin.value()
            order = sorted((i for i in range(n) if i not in hidden), key=lambda i: -self.sizes[i])
            labelled = set(order if top == 0 else order[:top]) | self.selected
            font = QFont(); font.setPointSize(self.font_spin.value())
            for i in labelled:
                text = pg.TextItem(self.names[i][:40], color=(40, 40, 40), anchor=(0.5, 1.2))
                text.setFont(font)
                text.setPos(*self.pos.get(i, (0.0, 0.0)))
                self.graph.addItem(text)
        self.graph.addItem(self._tip)
        self.graph.getViewBox().autoRange()

    # ----------------------------------------------------------- mouse
    def _hover(self, p):
        if not self.names:
            return
        vb = self.graph.getPlotItem().vb
        if not self.graph.sceneBoundingRect().contains(p):
            self._tip.hide(); return
        mp = vb.mapSceneToView(p)
        pts = self._scatter.pointsAt(mp)
        if len(pts):
            i = pts[0].data()
            text = self.tips[i] if i < len(self.tips) else self.names[i]
            if i < len(self.groups):
                text += f"\ngroup {self.groups[i] + 1}"
            self._tip.setText(text)
            self._tip.setPos(mp.x(), mp.y()); self._tip.show()
        else:
            self._tip.hide()

    def _clicked(self, _scatter, pts, *_):
        if not len(pts):
            return
        i = pts[0].data()
        if bool(QApplication.keyboardModifiers() & Qt.ControlModifier):
            self.selected ^= {i}
        else:
            self.selected = set() if self.selected == {i} else {i}
        self.draw()
        self._notify()

    def clear_selection(self):
        self.selected = set()
        self.draw()
        self._notify()

    def select_group(self, group: int):
        self.selected = {i for i, g in enumerate(self.groups)
                         if g == group and i not in self.hidden}
        self.draw()
        self._notify()

    def _notify(self):
        n = len(self.selected)
        self.sel_label.setText(
            f"{n} node(s) selected." if n else
            "Click a node to select it; Ctrl+click adds to the selection.")
        if self.on_selection is not None:
            try:
                self.on_selection(sorted(self.selected))
            except Exception:  # noqa: BLE001
                logger.exception("selection handler failed")

    # ---------------------------------------------------------- export
    def node_table(self):
        """Nodes with their size, group and further properties (a dict of
        columns, for building an output table)."""
        cols: Dict[str, List[Any]] = {"Node": list(self.names),
                                      self.size_name.capitalize(): list(self.sizes),
                                      "Group": [g + 1 for g in self.groups]}
        degree = [0] * len(self.names)
        strength = [0.0] * len(self.names)
        for i, j, w in self.edges:
            degree[i] += 1; degree[j] += 1
            strength[i] += w; strength[j] += w
        cols["Degree"] = degree
        cols["Link strength"] = strength
        for k, v in self.attrs.items():
            cols.setdefault(k, list(v))
        return cols

    def export(self):
        if not self.names:
            return
        path, chosen = QFileDialog.getSaveFileName(
            self.owner, "Export network", self.default_name, netexport.FILE_FILTER)
        if not path:
            return
        import os
        if not os.path.splitext(path)[1]:
            path += next((ext for label, ext in netexport.FORMATS if label == chosen), ".net")
        attrs = {self.size_name: list(self.sizes)}
        attrs.update({k: list(v) for k, v in self.attrs.items()})
        try:
            hidden = getattr(self, "hidden", set())
            if hidden:          # export what is shown
                keep = [i for i in range(len(self.names)) if i not in hidden]
                edges, remap = netexport.subnetwork(keep, self.edges)
                written = netexport.export_network(
                    path, [self.names[i] for i in keep], edges,
                    {k: [v[i] for i in keep] for k, v in attrs.items()},
                    groups=[self.groups[i] for i in keep] if self.groups else None,
                    positions={remap[i]: self.pos[i] for i in keep if i in self.pos},
                    directed=self.directed)
            else:
                written = netexport.export_network(
                    path, self.names, self.edges, attrs, groups=self.groups,
                    positions=self.pos, directed=self.directed)
            self.sel_label.setText("Written: " + ", ".join(os.path.basename(p) for p in written))
        except Exception as exc:  # noqa: BLE001
            logger.exception("network export failed")
            self.sel_label.setText(f"Export failed: {exc}")
