"""Small interface helpers shared by the widgets (Qt)."""
from __future__ import annotations

from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import QScrollArea

_BAR_STYLE = """
QScrollBar:vertical { width: 15px; background: #eceff1; margin: 0; }
QScrollBar::handle:vertical { background: #90a4ae; min-height: 36px; border-radius: 6px;
                              margin: 2px; }
QScrollBar::handle:vertical:hover { background: #607d8b; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


def visible_scrollbar(widget) -> None:
    """Make sure the control area of ``widget`` can be scrolled with a clearly
    visible bar at its side when it is taller than the window. Does nothing
    when the control area is not inside a scroll area."""
    try:
        area = getattr(widget, "left_side", None)
        if not isinstance(area, QScrollArea):
            w = getattr(widget, "controlArea", None)
            while w is not None and not isinstance(w, QScrollArea):
                w = w.parentWidget()
            area = w
        if area is None:
            return
        area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        area.verticalScrollBar().setStyleSheet(_BAR_STYLE)
    except Exception:  # noqa: BLE001  (cosmetic only)
        pass
