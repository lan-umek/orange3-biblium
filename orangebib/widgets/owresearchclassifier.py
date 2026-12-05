# -*- coding: utf-8 -*-
"""
Research Classifier Widget
=========================
Keyword-based classification of documents against several built-in schemes:

* **Theories & Frameworks** (TAM, RBV, institutional theory, NPM, …)
* **Research Design** (survey, case study, experiment, mixed methods, review, …)
* **Contribution Type** (empirical, theoretical, review, methodological, …)

For each chosen scheme the widget adds binary indicator columns to the data
(e.g. ``Theory: Resource-Based View`` = 0/1), plus an overall ``Matches any``
flag. It also shows a category-frequency bar chart and a Jaccard co-occurrence
heatmap; clicking a bar or a heatmap cell sends the matching documents onward.

Classification can run on Title + Abstract + Keywords (default) or a chosen
text column.
"""

import re
import logging
from typing import Optional, List

import numpy as np
import pandas as pd

from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import (QLabel, QComboBox, QPushButton, QGridLayout,
                             QTabWidget, QWidget, QVBoxLayout,
                             QApplication)

import pyqtgraph as pg

from Orange.data import Table, Domain, ContinuousVariable, StringVariable
from Orange.widgets import gui, settings
from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.widgets.utils.widgetpreview import WidgetPreview

from orangebib.ruleclassifier import RuleClassifierMixin

logger = logging.getLogger(__name__)


# =============================================================================
# Built-in classification schemes (category -> keyword patterns; * = wildcard)
# =============================================================================

THEORIES = {
    "Technology Acceptance Model (TAM)": ["technology acceptance", "TAM", "perceived usefulness", "perceived ease of use"],
    "UTAUT": ["UTAUT", "unified theory of acceptance"],
    "Theory of Planned Behavior": ["planned behavior", "planned behaviour", "TPB", "theory of reasoned action"],
    "Resource-Based View": ["resource-based", "resource based view", "RBV", "VRIN"],
    "Dynamic Capabilities": ["dynamic capabilit*"],
    "Institutional Theory": ["institutional theor*", "institutional logic*", "isomorphism", "legitimacy theor*"],
    "Stakeholder Theory": ["stakeholder theor*"],
    "Agency Theory": ["agency theor*", "principal-agent", "principal agent"],
    "Transaction Cost Economics": ["transaction cost*"],
    "Diffusion of Innovations": ["diffusion of innovation*", "rogers* diffusion"],
    "New Public Management": ["new public management", "NPM"],
    "New Public Governance": ["new public governance", "public value*", "collaborative governance"],
    "Social Capital Theory": ["social capital"],
    "Contingency Theory": ["contingency theor*"],
    "Complexity Theory": ["complexity theor*", "complex adaptive system*"],
    "Systems Theory": ["systems theor*", "general system* theory"],
    "Actor-Network Theory": ["actor-network", "actor network theor*", "ANT"],
    "Grounded Theory": ["grounded theor*"],
    "Self-Determination Theory": ["self-determination theor*", "SDT"],
    "Game Theory": ["game theor*", "nash equilibrium"],
    "Network Theory": ["network theor*", "social network analysis"],
}

DESIGNS = {
    "Survey": ["survey", "questionnaire", "respondent*"],
    "Experiment": ["experiment*", "randomi*ed controlled", "RCT", "treatment group", "control group"],
    "Quasi-experiment": ["quasi-experiment*", "natural experiment", "difference-in-difference*"],
    "Case Study": ["case stud*"],
    "Longitudinal": ["longitudinal", "panel data", "cohort stud*"],
    "Cross-sectional": ["cross-sectional", "cross sectional"],
    "Ethnography": ["ethnograph*", "participant observation", "field stud*"],
    "Action Research": ["action research"],
    "Mixed Methods": ["mixed method*", "mixed-method*"],
    "Systematic Review": ["systematic review", "PRISMA", "scoping review"],
    "Meta-analysis": ["meta-analysis", "meta analysis", "meta-analytic"],
    "Bibliometric": ["bibliometric*", "scientometric*", "co-citation", "co-word"],
    "Simulation/Modeling": ["simulation", "agent-based model*", "monte carlo", "computational model*"],
    "Content Analysis": ["content analysis", "thematic analysis", "discourse analysis"],
    "Comparative": ["comparative stud*", "cross-country", "cross-national"],
    "Interviews": ["interview*", "focus group*", "semi-structured"],
}

CONTRIBUTIONS = {
    "Empirical": ["empirical", "we find", "results show", "data were collected", "findings"],
    "Theoretical/Conceptual": ["conceptual", "theoretical contribution", "we propose a framework", "propositions", "we theorize"],
    "Review": ["literature review", "systematic review", "review of", "state of the art", "we review"],
    "Methodological": ["we propose a method", "new method", "methodological contribution", "novel approach to measur*", "new measure*"],
    "Case Study": ["case stud*"],
    "Commentary/Editorial": ["editorial", "commentary", "viewpoint", "opinion piece"],
}

SCHEMES = [
    ("Theory: ", "Theories & Frameworks", THEORIES),
    ("Design: ", "Research Design", DESIGNS),
    ("Contribution: ", "Contribution Type", CONTRIBUTIONS),
]

TEXT_SOURCES = ["Title + Abstract + Keywords", "Abstract", "Title",
                "Author Keywords", "Index Keywords"]


def _table_to_df(table: Optional[Table]) -> pd.DataFrame:
    if table is None or len(table) == 0:
        return pd.DataFrame()
    data = {}
    for var in list(table.domain.attributes) + list(table.domain.class_vars) + list(table.domain.metas):
        try:
            col = table.get_column(var)
        except Exception:  # noqa: BLE001
            continue
        if getattr(var, "is_discrete", False):
            vals = var.values
            data[var.name] = [vals[int(v)] if (v == v and 0 <= int(v) < len(vals)) else ""
                              for v in col]
        else:
            data[var.name] = col
    return pd.DataFrame(data)


def _df_to_table(df: Optional[pd.DataFrame]) -> Optional[Table]:
    if df is None or df.empty:
        return None
    attrs, metas, X, M = [], [], [], []
    for c in df.columns:
        s = pd.to_numeric(df[c], errors="coerce")
        if s.notna().mean() > 0.95 and pd.api.types.is_numeric_dtype(df[c]):
            attrs.append(ContinuousVariable(str(c))); X.append(s.fillna(0).values)
        else:
            metas.append(StringVariable(str(c))); M.append(df[c].astype(str).values)
    n = len(df)
    Xa = np.column_stack(X) if X else np.empty((n, 0))
    Ma = np.column_stack(M) if M else np.empty((n, 0), dtype=object)
    return Table.from_numpy(Domain(attrs, metas=metas), Xa, metas=Ma)


def _compile(keywords: List[str]):
    pats = []
    for kw in keywords:
        kw = kw.strip()
        if not kw:
            continue
        esc = re.escape(kw).replace(r"\*", r"\w*")
        pats.append(re.compile(r"\b" + esc + r"\b", re.IGNORECASE))
    return pats


class OWResearchClassifier(RuleClassifierMixin, OWWidget):
    """Classify documents by rules the user can see, tick and edit."""

    name = "Research Classifier"
    description = ("Classifies documents by theory/framework, research design and "
                   "contribution type, or by categories of your own, with editable "
                   "search patterns (keywords or regular expressions)")
    icon = "icons/research_classifier.svg"
    priority = 395
    keywords = ["theory", "framework", "research design", "contribution",
                "classifier", "methodology", "binary", "keywords", "regex", "rules"]
    category = "Biblium"

    class Inputs:
        data = Input("Data", Table, doc="Bibliographic data")

    class Outputs:
        data = Output("Data", Table, default=True, doc="Input data + binary indicator columns")
        categories = Output("Categories", Table, doc="Category frequencies")
        selected = Output("Selected Documents", Table,
                          doc="Documents of the bars (or the overlap cell) clicked")

    text_source = settings.Setting(0)
    rule_tree = settings.Setting(None)       # groups > categories > subcategories
    one_chart = settings.Setting(False)
    # kept so that workflows saved by earlier versions still open
    use_theory = settings.Setting(True)
    use_design = settings.Setting(True)
    use_contribution = settings.Setting(False)
    custom_schemes = settings.Setting({})

    want_main_area = True
    resizing_enabled = True

    DEFAULT_CHECKED_GROUPS = ("Theories & Frameworks", "Research Design")

    class Error(OWWidget.Error):
        no_data = Msg("No input data")
        no_scheme = Msg("Tick at least one category")
        no_text = Msg("No suitable text column found")

    class Information(OWWidget.Information):
        done = Msg("{} documents classified into {} categories")

    def __init__(self):
        super().__init__()
        from orangebib.uihelp import visible_scrollbar; visible_scrollbar(self)
        self._data = None
        self._df = None
        self._build_rule_controls()

    def _default_schemes(self):
        return {name: scheme for (_prefix, name, scheme) in SCHEMES}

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

    def _emit(self, out_df, entries, rows):
        if rows is None:                 # a new classification
            self.Outputs.data.send(_df_to_table(out_df) if out_df is not None else None)
            cats = self.categories_frame() if entries else None
            self.Outputs.categories.send(_df_to_table(cats) if cats is not None else None)
            self.Outputs.selected.send(None)
            if out_df is not None:
                self.Information.done(len(out_df), sum(1 for e in entries if e["rows"]))
            return
        ok = self._data is not None and rows and max(rows) < len(self._data)
        self.Outputs.selected.send(self._data[rows] if ok else None)


if __name__ == "__main__":
    WidgetPreview(OWResearchClassifier).run()
