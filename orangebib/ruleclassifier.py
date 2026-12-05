"""Common machinery of the rule-based classifier widgets (Qt, Orange).

The user sees a tree of groups > categories > subcategories with tick boxes,
ticks what interests them, edits the search patterns of every entry (keywords
or regular expressions), adds entries of their own, and gets one bar chart per
group (or one chart for all, coloured by group), the overlap between
categories, and the documents of the bars they click.

``RuleClassifierMixin`` supplies the controls, the classification and the
pictures; the widget supplies the built-in rules and sends the outputs.
"""
from __future__ import annotations

import copy
import logging
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import (QTreeWidget, QTreeWidgetItem, QPushButton, QHBoxLayout, QVBoxLayout,
                             QLabel, QComboBox, QDialog, QLineEdit, QPlainTextEdit,
                             QDialogButtonBox, QMessageBox, QFileDialog, QTabWidget,
                             QApplication, QInputDialog, QCheckBox, QWidget)

import pyqtgraph as pg

from Orange.widgets import gui

from . import schemes as _schemes
from .plotexport import save_widget_image

logger = logging.getLogger(__name__)

PALETTE = ["#4a90d9", "#e67e22", "#5aa454", "#9b59b6", "#e74c3c", "#16a085",
           "#f1c40f", "#7f8c8d", "#d35400", "#2c3e50"]
SELECTED = "#111827"

TEXT_SOURCES = ["Title + Abstract + Keywords", "Abstract", "Title",
                "Author Keywords", "Index Keywords"]
_TEXT_COLUMNS = {
    "Title": ["Title", "TI", "Document Title", "title"],
    "Abstract": ["Abstract", "Processed Abstract", "AB", "abstract"],
    "Author Keywords": ["Author Keywords", "Keywords", "DE"],
    "Index Keywords": ["Index Keywords", "Keywords Plus", "ID"],
}

PATTERN_HELP = (
    "One pattern per line. A plain pattern is a keyword or phrase: it matches whole "
    "words, capitals do not matter, and <b>*</b> stands for any ending "
    "(<i>govern*</i> finds governance, governing …). A line that starts with "
    "<b>re:</b> is a regular expression, for example "
    "<i>re:mixed[- ]methods?</i> or <i>re:\\bn\\s*=\\s*\\d+</i>.")


class NodeDialog(QDialog):
    """Name and patterns of one group, category or subcategory."""

    def __init__(self, parent, title, name="", patterns=None, with_patterns=True):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(520, 380 if with_patterns else 120)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Name:"))
        self.name_edit = QLineEdit(name)
        lay.addWidget(self.name_edit)
        self.patterns_edit = None
        if with_patterns:
            lay.addWidget(QLabel("Search patterns:"))
            self.patterns_edit = QPlainTextEdit("\n".join(patterns or []))
            lay.addWidget(self.patterns_edit)
            note = QLabel("<small>" + PATTERN_HELP + "<br>An entry without patterns only "
                          "collects the documents of its subcategories.</small>")
            note.setWordWrap(True)
            lay.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept); buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def patterns(self) -> List[str]:
        if self.patterns_edit is None:
            return []
        return [p.strip() for p in self.patterns_edit.toPlainText().splitlines() if p.strip()]

    def _accept(self):
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, self.windowTitle(), "Give it a name.")
            return
        problems = _schemes.check_patterns(self.patterns())
        if problems:
            QMessageBox.warning(self, self.windowTitle(),
                                "These regular expressions are faulty:\n\n" + "\n".join(problems))
            return
        self.accept()


class RuleClassifierMixin:
    """See the module docstring. The widget must define the settings
    ``text_source`` (int), ``rule_tree`` (None or the tree), ``one_chart``
    (bool), the attributes ``_data`` and ``_df``, the method
    ``_default_schemes()`` returning {group: {category: [patterns]}} and
    ``_emit(out_df, entries, selected_rows)``."""

    DEFAULT_CHECKED_GROUPS = None        # None = all groups ticked at first

    # ------------------------------------------------------------ controls
    def _build_rule_controls(self):
        self._entries: List[dict] = []
        self._selected_labels: set = set()
        self._charts: List = []
        self._filling = False

        sbox = gui.widgetBox(self.controlArea, "Text")
        row = QHBoxLayout()
        row.addWidget(QLabel("Search in:"))
        self.src_combo = QComboBox(); self.src_combo.addItems(TEXT_SOURCES)
        self.src_combo.setCurrentIndex(min(max(int(self.text_source), 0), len(TEXT_SOURCES) - 1))
        self.src_combo.currentIndexChanged.connect(self._on_source)
        row.addWidget(self.src_combo)
        sbox.layout().addLayout(row)

        box = gui.widgetBox(self.controlArea, "What to look for")
        hint = QLabel("<small>Tick the groups, categories and subcategories you are "
                      "interested in. Double-click an entry to see and change its search "
                      "patterns.</small>")
        hint.setWordWrap(True)
        box.layout().addWidget(hint)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Category", "Patterns"])
        self.tree.setColumnWidth(0, 210)
        self.tree.setMinimumHeight(260)
        self.tree.itemChanged.connect(self._on_item_changed)
        self.tree.itemDoubleClicked.connect(lambda *_: self._edit_node())
        box.layout().addWidget(self.tree)
        for captions in ((("Add group…", self._add_group), ("Add category…", self._add_child),
                          ("Edit…", self._edit_node), ("Remove", self._remove_node)),
                         (("Tick all", lambda: self._tick_all(True)),
                          ("Untick all", lambda: self._tick_all(False)),
                          ("Load…", self._load_rules), ("Save…", self._save_rules),
                          ("Built-in", self._reset_rules))):
            line = QHBoxLayout()
            for caption, slot in captions:
                button = QPushButton(caption); button.clicked.connect(slot)
                if caption == "Add category…":
                    button.setToolTip("Adds a category to the selected group, or a "
                                      "subcategory to the selected category.")
                if caption == "Built-in":
                    button.setToolTip("Discard all changes and return to the built-in rules.")
                line.addWidget(button)
            box.layout().addLayout(line)

        vbox = gui.widgetBox(self.controlArea, "Pictures")
        self.one_chart_cb = QCheckBox("All groups in one chart, a colour for each group")
        self.one_chart_cb.setToolTip("Unticked: one chart per group, each in its own tab.")
        self.one_chart_cb.setChecked(bool(self.one_chart))
        self.one_chart_cb.toggled.connect(self._on_one_chart)
        vbox.layout().addWidget(self.one_chart_cb)
        image = QPushButton("Save image…")
        image.clicked.connect(lambda: save_widget_image(
            self, self.view_tabs.currentWidget(), "classification"))
        vbox.layout().addWidget(image)

        self.run_btn = QPushButton("Classify"); self.run_btn.setMinimumHeight(34)
        self.run_btn.clicked.connect(self._classify)
        self.controlArea.layout().addWidget(self.run_btn)
        self.status_label = QLabel(""); self.status_label.setWordWrap(True)
        self.controlArea.layout().addWidget(self.status_label)
        self.controlArea.layout().addStretch(1)

        self.summary_label = QLabel("No data"); self.summary_label.setWordWrap(True)
        self.mainArea.layout().addWidget(self.summary_label)
        self.view_tabs = QTabWidget()
        self.mainArea.layout().addWidget(self.view_tabs)
        self.click_label = QLabel("Click a bar to select its documents (Ctrl+click for several); "
                                  "in the overlap, click a cell for the documents in both categories.")
        self.click_label.setStyleSheet("color: #555;")
        self.click_label.setWordWrap(True)
        self.mainArea.layout().addWidget(self.click_label)

        if not self.rule_tree:
            self.rule_tree = _schemes.make_tree(self._default_schemes(),
                                                self.DEFAULT_CHECKED_GROUPS)
        self._fill_tree()
        from .uihelp import visible_scrollbar
        visible_scrollbar(self)

    # ---------------------------------------------------------------- tree
    def _fill_tree(self):
        self._filling = True
        self.tree.clear()
        # Qt would copy a dict stored in an item, so the items hold a number
        # and the nodes themselves are kept here
        self._node_map: Dict[int, dict] = {}

        def add(parent, node, depth):
            item = QTreeWidgetItem(parent, [node["name"],
                                            "; ".join(node.get("patterns") or [])])
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(0, Qt.Checked if node.get("checked", True) else Qt.Unchecked)
            item.setToolTip(0, node["name"])
            item.setToolTip(1, "\n".join(node.get("patterns") or []) or "(no patterns of its own)")
            key = len(self._node_map) + 1
            self._node_map[key] = node
            item.setData(0, Qt.UserRole, key)
            if depth == 0:
                font = item.font(0); font.setBold(True); item.setFont(0, font)
            for child in node.get("children") or []:
                add(item, child, depth + 1)
            return item

        for group in self.rule_tree:
            top = add(self.tree.invisibleRootItem(), group, 0)
            top.setExpanded(bool(group.get("checked", True)))
        self._filling = False

    def _node_of(self, item) -> Optional[dict]:
        if item is None:
            return None
        return getattr(self, "_node_map", {}).get(item.data(0, Qt.UserRole))

    def _on_item_changed(self, item, column):
        if self._filling or column != 0:
            return
        node = self._node_of(item)
        if node is None:
            return
        on = item.checkState(0) == Qt.Checked
        node["checked"] = on
        # ticking a group or a category ticks what is under it, and unticking unticks
        self._filling = True

        def spread(it):
            for k in range(it.childCount()):
                child = it.child(k)
                child.setCheckState(0, Qt.Checked if on else Qt.Unchecked)
                self._node_of(child)["checked"] = on
                spread(child)
        spread(item)
        if on:                              # a ticked entry needs its parents ticked
            parent = item.parent()
            while parent is not None:
                parent.setCheckState(0, Qt.Checked)
                self._node_of(parent)["checked"] = True
                parent = parent.parent()
        self._filling = False
        self._rules_changed()

    def _rules_changed(self, refill=False):
        if not refill:
            self.rule_tree = self._tree_from_items()
        if refill:
            self._fill_tree()
        if self._df is not None and not self._df.empty:
            self._classify()

    def _tree_from_items(self) -> List[dict]:
        root = self.tree.invisibleRootItem()
        return [self._node_of(root.child(i)) for i in range(root.childCount())]

    def _tick_all(self, on):
        def walk(node):
            node["checked"] = on
            for child in node.get("children") or []:
                walk(child)
        for group in self.rule_tree:
            walk(group)
        self._rules_changed(refill=True)

    def _add_group(self):
        dialog = NodeDialog(self, "New group", with_patterns=False)
        if dialog.exec_() != QDialog.Accepted:
            return
        self.rule_tree = self._tree_from_items()
        self.rule_tree.append(_schemes.make_node(dialog.name_edit.text()))
        self._rules_changed(refill=True)

    def _add_child(self):
        item = self.tree.currentItem()
        if item is None:
            QMessageBox.information(self, "Add category",
                                    "Select the group (for a category) or the category "
                                    "(for a subcategory) it belongs to.")
            return
        parent = self._node_of(item)
        kind = "category" if item.parent() is None else "subcategory"
        dialog = NodeDialog(self, f"New {kind} in '{parent['name']}'")
        if dialog.exec_() != QDialog.Accepted:
            return
        parent.setdefault("children", []).append(
            _schemes.make_node(dialog.name_edit.text(), dialog.patterns()))
        parent["checked"] = True
        self.rule_tree = self._tree_from_items()
        self._rules_changed(refill=True)

    def _edit_node(self):
        item = self.tree.currentItem()
        node = self._node_of(item)
        if node is None:
            return
        is_group = item.parent() is None
        dialog = NodeDialog(self, f"Edit '{node['name']}'", node["name"],
                            node.get("patterns") or [], with_patterns=not is_group)
        if dialog.exec_() != QDialog.Accepted:
            return
        node["name"] = dialog.name_edit.text().strip()
        if not is_group:
            node["patterns"] = dialog.patterns()
        self.rule_tree = self._tree_from_items()
        self._rules_changed(refill=True)

    def _remove_node(self):
        item = self.tree.currentItem()
        node = self._node_of(item)
        if node is None:
            return
        if QMessageBox.question(self, "Remove", f"Remove '{node['name']}' and everything under it?",
                                QMessageBox.Yes | QMessageBox.No) != QMessageBox.Yes:
            return
        self.rule_tree = self._tree_from_items()
        if item.parent() is None:
            self.rule_tree = [g for g in self.rule_tree if g is not node]
        else:
            siblings = self._node_of(item.parent())["children"]
            siblings[:] = [c for c in siblings if c is not node]
        self._rules_changed(refill=True)

    def _reset_rules(self):
        if QMessageBox.question(self, "Built-in rules",
                                "Discard all your changes to the rules?",
                                QMessageBox.Yes | QMessageBox.No) != QMessageBox.Yes:
            return
        self.rule_tree = _schemes.make_tree(self._default_schemes(), self.DEFAULT_CHECKED_GROUPS)
        self._rules_changed(refill=True)

    def _save_rules(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save rules", "classification_rules.txt",
                                              "Text file (*.txt)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(_schemes.tree_to_text(self._tree_from_items()))
        except OSError as exc:
            QMessageBox.warning(self, "Save rules", f"Could not save the file: {exc}")

    def _load_rules(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load rules", "",
                                              "Text file (*.txt);;All files (*)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8-sig") as handle:
                tree, problems = _schemes.text_to_tree(handle.read())
        except (OSError, UnicodeDecodeError) as exc:
            QMessageBox.warning(self, "Load rules", f"Could not read the file: {exc}")
            return
        if not tree:
            QMessageBox.warning(self, "Load rules", "No rules were found in the file.")
            return
        if problems:
            QMessageBox.warning(self, "Load rules", "Some lines were skipped or are faulty:\n\n"
                                + "\n".join(problems[:15]))
        self.rule_tree = tree
        self._rules_changed(refill=True)

    # ------------------------------------------------------------ settings
    def _on_source(self, index):
        self.text_source = index
        if self._df is not None and not self._df.empty:
            self._classify()

    def _on_one_chart(self, on):
        self.one_chart = bool(on)
        self._draw()

    # ---------------------------------------------------------------- text
    def _build_text(self) -> Optional[pd.Series]:
        df = self._df

        def clean(v):
            s = "" if v is None else str(v).strip()
            return "" if s.lower() in ("nan", "none", "<na>") else s

        def find(kind):
            return next((c for c in _TEXT_COLUMNS[kind] if c in df.columns), None)

        source = TEXT_SOURCES[min(max(int(self.text_source), 0), len(TEXT_SOURCES) - 1)]
        if source in _TEXT_COLUMNS:
            col = find(source)
            return df[col].map(clean) if col else None
        cols = [c for c in (find(k) for k in _TEXT_COLUMNS) if c]
        if not cols:
            return None
        return df[cols].apply(lambda r: " ".join(clean(x) for x in r), axis=1)

    # ------------------------------------------------------------ classify
    def _classify(self):
        self.Error.clear(); self.Information.clear()
        if self._df is None or self._df.empty:
            self.Error.no_data(); return
        tree = self._tree_from_items()
        self.rule_tree = tree
        texts = self._build_text()
        if texts is None:
            self.Error.no_text(); return
        entries = _schemes.classify_tree(tree, texts.tolist())
        if not entries:
            self.Error.no_scheme()
            self._entries = []
            self._draw()
            self._emit(None, [], None)
            return
        self._entries = entries
        self._selected_labels = set()
        out = self._df.copy()
        anyrows = set()
        flags = {}
        for e in entries:
            if e["rows"]:
                column = np.zeros(len(out), dtype=int)
                column[sorted(e["rows"])] = 1
                flags[e["label"]] = column
                anyrows |= e["rows"]
        any_col = np.zeros(len(out), dtype=int)
        any_col[sorted(anyrows)] = 1
        flags["Matches any"] = any_col
        out = pd.concat([out, pd.DataFrame(flags, index=out.index)], axis=1)
        found = sum(1 for e in entries if e["rows"])
        self.summary_label.setText(
            f"<b>{len(out)}</b> documents · <b>{len(entries)}</b> ticked categories, "
            f"<b>{found}</b> of them found · {len(anyrows)} documents "
            f"({100 * len(anyrows) / max(len(out), 1):.1f}%) match at least one.")
        self.status_label.setText(f"Done — {found} categories found")
        self._out_df = out
        self._draw()
        self._emit(out, entries, None)

    def categories_frame(self) -> pd.DataFrame:
        n = len(self._df) if self._df is not None else 0
        return pd.DataFrame([{
            "Group": e["group"], "Category": " > ".join(e["path"]), "Level": e["level"],
            "Documents": len(e["rows"]),
            "Share (%)": round(100 * len(e["rows"]) / n, 2) if n else 0.0}
            for e in self._entries],
            columns=["Group", "Category", "Level", "Documents", "Share (%)"])

    # --------------------------------------------------------------- draw
    def _draw(self):
        current = self.view_tabs.tabText(self.view_tabs.currentIndex()) \
            if self.view_tabs.count() else ""
        old = [self.view_tabs.widget(i) for i in range(self.view_tabs.count())]
        self.view_tabs.clear()
        for widget in old:
            widget.deleteLater()
        self._charts = []
        entries = [e for e in self._entries]
        if not entries:
            return
        groups = list(dict.fromkeys(e["group"] for e in entries))
        color_of = {g: PALETTE[i % len(PALETTE)] for i, g in enumerate(groups)}
        if self.one_chart:
            self._add_chart("All groups", entries, color_of, show_group=True)
        else:
            for g in groups:
                self._add_chart(g, [e for e in entries if e["group"] == g], color_of,
                                show_group=False)
        self._add_overlap(entries)
        for i in range(self.view_tabs.count()):
            if self.view_tabs.tabText(i).replace("&&", "&") == current.replace("&&", "&"):
                self.view_tabs.setCurrentIndex(i)
                break

    def _add_chart(self, title, entries, color_of, show_group):
        plot = pg.PlotWidget(background="w")
        plot.getPlotItem().showGrid(x=False, y=False)
        plot.getPlotItem().setMenuEnabled(False)
        plot.setLabel("bottom", "Documents")
        # categories by frequency, each followed by its subcategories
        ordered: List[dict] = []
        tops = [e for e in entries if e["level"] == 1]
        if not show_group:
            tops.sort(key=lambda e: -len(e["rows"]))
        for top in tops:
            ordered.append(top)
            ordered += [e for e in entries if e["level"] > 1 and e["group"] == top["group"]
                        and e["path"][0] == top["path"][0]]
        ys = list(range(len(ordered)))
        widths = [float(len(e["rows"])) for e in ordered]
        brushes = []
        for e in ordered:
            color = pg.mkColor(SELECTED if e["label"] in self._selected_labels
                               else color_of[e["group"]] if show_group else PALETTE[0])
            if e["level"] > 1 and e["label"] not in self._selected_labels:
                color.setAlpha(140)
            brushes.append(pg.mkBrush(color))
        plot.addItem(pg.BarGraphItem(x0=0, y=ys, height=0.65, width=widths, brushes=brushes))
        for y, w in zip(ys, widths):
            text = pg.TextItem(f"{int(w)}", color=(60, 60, 60), anchor=(0, 0.5))
            text.setPos(w, y)
            plot.addItem(text)
        ticks = []
        for y, e in zip(ys, ordered):
            name = e["path"][-1] if e["level"] > 1 else e["path"][0]
            name = ("   " * (e["level"] - 1) + ("↳ " if e["level"] > 1 else "") + name)
            if show_group and e["level"] == 1:
                name = f"{e['group']}: {name}"
            ticks.append((y, name[:48]))
        plot.getAxis("left").setTicks([ticks])
        plot.getAxis("left").setWidth(260)
        plot.setYRange(-1, len(ordered))
        plot.setXRange(0, (max(widths) if widths else 1) * 1.12 + 1)
        plot.getViewBox().invertY(True)
        if show_group:
            legend = plot.addLegend(offset=(-10, 10))
            for g, c in color_of.items():
                legend.addItem(pg.PlotDataItem(pen=pg.mkPen(c, width=8)), g)
        plot.scene().sigMouseClicked.connect(
            lambda ev, p=plot, labels=[e["label"] for e in ordered]: self._bar_clicked(ev, p, labels))
        self._charts.append(plot)
        self.view_tabs.addTab(plot, title[:28].replace("&", "&&"))   # & would be a shortcut mark

    def _bar_clicked(self, ev, plot, labels):
        point = plot.getPlotItem().vb.mapSceneToView(ev.scenePos())
        i = int(round(point.y()))
        if not (0 <= i < len(labels)):        # a click on the name counts too
            return
        label = labels[i]
        if bool(QApplication.keyboardModifiers() & Qt.ControlModifier):
            self._selected_labels ^= {label}
        else:
            self._selected_labels = set() if self._selected_labels == {label} else {label}
        rows = set()
        for e in self._entries:
            if e["label"] in self._selected_labels:
                rows |= e["rows"]
        self._send_rows(sorted(rows), ", ".join(sorted(self._selected_labels)))
        from AnyQt.QtCore import QTimer
        QTimer.singleShot(0, self._draw)        # redraw after the click has been handled

    def _add_overlap(self, entries):
        found = sorted((e for e in entries if e["rows"]), key=lambda e: -len(e["rows"]))[:30]
        if len(found) < 2:
            return
        n = len(found)
        matrix = np.zeros((n, n))
        for a in range(n):
            for b in range(n):
                union = len(found[a]["rows"] | found[b]["rows"])
                matrix[a, b] = len(found[a]["rows"] & found[b]["rows"]) / union if union else 0.0
        plot = pg.PlotWidget(background="w")
        plot.getPlotItem().setMenuEnabled(False)
        shown = matrix.copy()
        np.fill_diagonal(shown, 0.0)
        image = pg.ImageItem(shown)
        try:
            image.setColorMap(pg.colormap.get("viridis"))
        except Exception:  # noqa: BLE001
            pass
        plot.addItem(image)
        names = [(" > ".join(e["path"]))[:30] for e in found]
        ticks = [(i + 0.5, names[i]) for i in range(n)]
        plot.getAxis("left").setTicks([ticks])
        plot.getAxis("left").setWidth(220)
        plot.getAxis("bottom").setTicks([[(i + 0.5, str(i + 1)) for i in range(n)]])
        plot.setLabel("bottom", "Categories, numbered in the order of the rows "
                                "(Jaccard overlap: lighter = more shared documents)")
        plot.getViewBox().invertY(True)
        plot.scene().sigMouseClicked.connect(
            lambda ev, p=plot, f=found, m=matrix: self._cell_clicked(ev, p, f, m))
        self.view_tabs.addTab(plot, "Overlap")

    def _cell_clicked(self, ev, plot, found, matrix):
        point = plot.getPlotItem().vb.mapSceneToView(ev.scenePos())
        a, b = int(point.x()), int(point.y())
        if not (0 <= a < len(found) and 0 <= b < len(found)) or point.x() < 0 or point.y() < 0:
            return
        rows = sorted(found[a]["rows"] & found[b]["rows"])
        what = (f"{found[a]['label']}" if a == b else
                f"{found[a]['label']}  AND  {found[b]['label']} (Jaccard {matrix[a, b]:.2f})")
        self._selected_labels = set()
        self._send_rows(rows, what)

    def _send_rows(self, rows, what=""):
        self.click_label.setText(
            f"{len(rows)} documents selected: {what}" if rows else
            "Click a bar to select its documents (Ctrl+click for several); in the overlap, "
            "click a cell for the documents in both categories.")
        self._emit(getattr(self, "_out_df", None), self._entries, rows)
