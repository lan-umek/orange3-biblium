# -*- coding: utf-8 -*-
"""
Methodology Classifier Widget
============================
Classify the research methodology of each paper from its abstract/title:
paradigm (quantitative / qualitative / mixed), study designs, data sources,
statistical and qualitative methods, software and sample sizes.

The categories and their search patterns are shown as a tree that the user
can tick, edit and extend (see ``orangebib.ruleclassifier``). The built-in
patterns come from ``biblium.addons.methodology_classifier`` and from the
schemes of the Research Classifier. The dominant paradigm of a document is
decided by Biblium's ``classify_paradigm``.
"""

import logging
from typing import Optional

import numpy as np
import pandas as pd

from AnyQt.QtCore import Qt, QThread, pyqtSignal
from AnyQt.QtWidgets import (QLabel, QComboBox, QPushButton, QGridLayout, QProgressBar,
                              QTabWidget, QWidget, QVBoxLayout, QApplication)

import pyqtgraph as pg

from Orange.data import Table, Domain, ContinuousVariable, StringVariable
from Orange.widgets import gui, settings
from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.widgets.utils.widgetpreview import WidgetPreview

try:
    from biblium.addons.methodology_classifier import analyze_methodology_corpus
    HAS_BIBLIUM = True
except Exception:  # noqa: BLE001
    HAS_BIBLIUM = False
    analyze_methodology_corpus = None

try:
    from orangebib.widgets.owresearchclassifier import (
        THEORIES, DESIGNS, CONTRIBUTIONS, _compile as _compile_scheme)
    HAS_SCHEMES = True
except Exception:  # noqa: BLE001
    THEORIES = DESIGNS = CONTRIBUTIONS = {}
    _compile_scheme = None
    HAS_SCHEMES = False

from orangebib.ruleclassifier import RuleClassifierMixin

logger = logging.getLogger(__name__)

# Biblium's own keyword tables (matched as lower-case substrings). The names on
# the left are the tabs of the rule editor; the pristine copies allow a reset.
_BIBLIUM_TABLES = {
    "Paradigms": "PARADIGM_KEYWORDS",
    "Study designs": "STUDY_DESIGN_KEYWORDS",
    "Data sources": "DATA_SOURCE_KEYWORDS",
    "Statistical methods": "STATISTICAL_METHODS",
    "Qualitative methods": "QUALITATIVE_METHODS",
    "Software": "SOFTWARE_KEYWORDS",
}
_KEYWORD_SCHEMES = {"Theories & Frameworks": THEORIES, "Research Design": DESIGNS,
                    "Contribution Type": CONTRIBUTIONS}
_BIBLIUM_DEFAULTS = {}
try:
    import copy as _copy
    import biblium.addons.methodology_classifier as _mc
    for _title, _attr in _BIBLIUM_TABLES.items():
        _table = getattr(_mc, _attr, None)
        if isinstance(_table, dict):
            _BIBLIUM_DEFAULTS[_title] = _copy.deepcopy(_table)
except Exception:  # noqa: BLE001
    _mc = None


def _apply_biblium_rules(custom):
    """Put the edited (or the built-in) keyword tables into Biblium's classifier."""
    if _mc is None:
        return
    from orangebib.schemes import effective_schemes
    eff = effective_schemes(_BIBLIUM_DEFAULTS, custom or {})
    for title, attr in _BIBLIUM_TABLES.items():
        table = getattr(_mc, attr, None)
        if not isinstance(table, dict) or title not in eff:
            continue
        new = {str(k).strip().lower().replace(" ", "_"): [str(w).lower() for w in kws]
               for k, kws in eff[title].items()}
        if title == "Paradigms":      # the classifier needs these three names
            for key in ("quantitative", "qualitative", "mixed_methods"):
                new.setdefault(key, list(_BIBLIUM_DEFAULTS[title].get(key, [])))
        table.clear()
        table.update(new)

TEXT_CANDIDATES = ["Processed Abstract", "Abstract", "AB",
                   "Processed Title", "Title", "TI"]


def _nice(name) -> str:
    """Human-readable method/paradigm label (no underscores)."""
    return str(name).replace('_', ' ').strip().title()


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
    for c in df.columns:  # flatten list-valued cells
        if df[c].apply(lambda v: isinstance(v, (list, tuple))).any():
            df[c] = df[c].apply(
                lambda v: "; ".join(map(str, v)) if isinstance(v, (list, tuple)) else v)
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
        M[:, i] = [("" if (v is None or (isinstance(v, float) and v != v)) else str(v))
                   for v in df[c]]
    return Table.from_numpy(domain, X, metas=M)


def _as_pattern(keyword: str) -> str:
    """Biblium's keywords are matched anywhere in the text; as a rule here a
    keyword matches from the start of a word: long keywords get an open ending
    (ethnograph -> ethnograph*), short ones (ols, sem, rct) stay whole words."""
    kw = str(keyword).strip()
    if not kw:
        return ""
    last = kw.split()[-1]
    return kw + "*" if (len(last) > 4 and last.isalpha()) else kw


def _biblium_schemes():
    """Biblium's keyword tables as {group: {category: [patterns]}}."""
    out = {}
    for title, table in _BIBLIUM_DEFAULTS.items():
        scheme = {}
        for key, kws in table.items():
            pats = list(dict.fromkeys(p for p in (_as_pattern(k) for k in kws) if p))
            if pats:
                scheme[_nice(key)] = pats
        if scheme:
            out[title] = scheme
    return out


class OWMethodology(RuleClassifierMixin, OWWidget):
    """Classify research methodology by rules the user can see, tick and edit."""

    name = "Methodology Classifier"
    description = ("Research paradigm, study designs, data sources, statistical and "
                   "qualitative methods and software of each paper, found by editable "
                   "search patterns")
    icon = "icons/methodology.svg"
    priority = 390
    keywords = ["methodology", "paradigm", "quantitative", "qualitative", "methods",
                "design", "classifier", "regex", "rules"]
    category = "Biblium"

    class Inputs:
        data = Input("Data", Table, doc="Bibliographic data (needs Abstract/Title)")

    class Outputs:
        per_document = Output("Per-document", Table, default=True,
                              doc="Input data + an indicator column per category + Paradigm")
        paradigms = Output("Paradigms", Table, doc="Paradigm distribution")
        methods = Output("Methods", Table, doc="Category frequencies")
        selected = Output("Selected Documents", Table,
                          doc="Documents of the bars (or the overlap cell) clicked")

    text_source = settings.Setting(0)
    rule_tree = settings.Setting(None)
    one_chart = settings.Setting(False)
    # kept so that workflows saved by earlier versions still open
    text_col = settings.Setting("")
    use_theories = settings.Setting(True)
    use_designs = settings.Setting(True)
    use_contrib = settings.Setting(False)
    custom_schemes = settings.Setting({})

    want_main_area = True
    resizing_enabled = True

    DEFAULT_CHECKED_GROUPS = ("Study designs", "Data sources", "Statistical methods",
                              "Qualitative methods", "Software")

    class Error(OWWidget.Error):
        no_data = Msg("No input data")
        no_scheme = Msg("Tick at least one category")
        no_text = Msg("No suitable text column found")
        compute_error = Msg("{}")

    class Information(OWWidget.Information):
        done = Msg("Classified {} papers")

    def __init__(self):
        super().__init__()
        from orangebib.uihelp import visible_scrollbar; visible_scrollbar(self)
        self._data = None
        self._df = None
        self._build_rule_controls()

    def _default_schemes(self):
        schemes = _biblium_schemes()
        if HAS_SCHEMES:
            schemes.update(_KEYWORD_SCHEMES)
        return schemes

    @Inputs.data
    def set_data(self, data):
        self.Error.clear()
        self._data = data
        self._df = _table_to_df(data) if data is not None else None
        if data is None:
            self.Error.no_data()
            self._entries = []
            self._draw()
            self._emit(None, [], None)
            self.summary_label.setText("No data")
            return
        self._classify()

    def _paradigms(self):
        """Dominant paradigm of every document, by Biblium's scoring of its
        paradigm keywords; None when Biblium's classifier is not available."""
        if _mc is None or not hasattr(_mc, "classify_paradigm"):
            return None
        texts = self._build_text()
        if texts is None:
            return None
        out = []
        for t in texts:
            try:
                out.append(_nice(_mc.classify_paradigm(t)[0]) if t else "Unknown")
            except Exception:  # noqa: BLE001
                out.append("Unknown")
        return out

    def _emit(self, out_df, entries, rows):
        if rows is None:                 # a new classification
            paradigm_table = None
            if out_df is not None:
                paradigms = self._paradigms()
                if paradigms is not None and len(paradigms) == len(out_df):
                    out_df = out_df.copy()
                    out_df["Paradigm"] = paradigms
                    self._out_df = out_df
                    counts = pd.Series(paradigms).value_counts()
                    paradigm_table = pd.DataFrame({
                        "Paradigm": counts.index, "Documents": counts.values,
                        "Share (%)": (100 * counts.values / max(len(paradigms), 1)).round(2)})
                    known = paradigm_table[paradigm_table["Paradigm"] != "Unknown"]
                    self.summary_label.setText(
                        self.summary_label.text() + "<br><b>Paradigm:</b> "
                        + (", ".join(f"{r['Paradigm']} {r['Share (%)']:.1f}%"
                                     for _, r in known.iterrows()) or "not recognised")
                        + f"; unknown {100 - known['Share (%)'].sum():.1f}%.")
            self.Outputs.per_document.send(_df_to_table(out_df) if out_df is not None else None)
            self.Outputs.paradigms.send(_df_to_table(paradigm_table))
            cats = self.categories_frame() if entries else None
            self.Outputs.methods.send(_df_to_table(cats) if cats is not None else None)
            self.Outputs.selected.send(None)
            if out_df is not None:
                self.Information.done(len(out_df))
            return
        ok = self._data is not None and rows and max(rows) < len(self._data)
        self.Outputs.selected.send(self._data[rows] if ok else None)


if __name__ == "__main__":
    WidgetPreview(OWMethodology).run()
