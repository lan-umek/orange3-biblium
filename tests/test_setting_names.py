"""No widget setting may carry the name of a method of Qt widgets.

A class attribute called ``metric`` (or ``width``, ``size`` ...) replaces the
method Qt calls while painting; the widget then fails to draw, or crashes.
The check reads the sources as text, so it needs neither Orange nor Qt."""
import glob
import os
import re

FORBIDDEN = {
    "metric", "width", "height", "size", "pos", "x", "y", "font", "style", "layout",
    "window", "show", "hide", "close", "update", "repaint", "event", "cursor", "palette",
    "locale", "rect", "geometry", "parent", "children", "actions", "mask", "render", "grab",
    "resize", "move", "depth", "sender", "thread", "property", "scroll", "screen",
    "done", "accept", "reject", "open", "result", "info", "warning", "error",
}
ROOT = os.path.join(os.path.dirname(__file__), "..", "orangebib")


def test_no_setting_shadows_a_qt_method():
    clashes = []
    files = glob.glob(os.path.join(ROOT, "widgets", "ow*.py")) + glob.glob(os.path.join(ROOT, "*.py"))
    for path in files:
        with open(path, encoding="utf-8") as handle:
            source = handle.read()
        for m in re.finditer(r"^\s+(\w+)\s*=\s*(?:settings\.)?(?:Setting|ContextSetting)\(",
                             source, re.M):
            if m.group(1) in FORBIDDEN:
                clashes.append(f"{os.path.basename(path)}: {m.group(1)}")
    assert not clashes, clashes
