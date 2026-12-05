"""A dialog for editing the keyword rules of the classifier widgets (Qt)."""
from __future__ import annotations

from typing import Dict, Optional

from AnyQt.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QTabWidget, QPlainTextEdit,
                             QPushButton, QLabel, QDialogButtonBox, QFileDialog, QMessageBox)

from . import schemes as _schemes


class SchemeEditor(QDialog):
    """One tab per scheme; each line is 'Category: keyword; keyword'."""

    def __init__(self, parent, defaults: Dict[str, dict], custom: Dict[str, str],
                 hint: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Edit classification rules")
        self.resize(760, 560)
        self._defaults = defaults
        layout = QVBoxLayout(self)
        text = ("One category per line: <b>Category: keyword; keyword; …</b><br>"
                "Lines starting with # are ignored. " + hint)
        label = QLabel(text); label.setWordWrap(True)
        layout.addWidget(label)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        self._edits: Dict[str, QPlainTextEdit] = {}
        for name, scheme in defaults.items():
            edit = QPlainTextEdit()
            edit.setLineWrapMode(QPlainTextEdit.NoWrap)
            edit.setPlainText((custom or {}).get(name) or _schemes.scheme_to_text(scheme))
            self._edits[name] = edit
            self.tabs.addTab(edit, name)
        row = QHBoxLayout()
        for caption, slot in (("Reset this tab to the built-in rules", self._reset_tab),
                              ("Load from file…", self._load), ("Save to file…", self._save)):
            button = QPushButton(caption); button.clicked.connect(slot)
            row.addWidget(button)
        row.addStretch()
        layout.addLayout(row)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept); buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.result_custom: Optional[Dict[str, str]] = None

    def _current_name(self) -> str:
        return self.tabs.tabText(self.tabs.currentIndex())

    def _reset_tab(self):
        name = self._current_name()
        self._edits[name].setPlainText(_schemes.scheme_to_text(self._defaults[name]))

    def _parsed(self):
        return {name: _schemes.text_to_scheme(edit.toPlainText())[0]
                for name, edit in self._edits.items()}

    def _save(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save rules", "classification_rules.txt",
                                              "Text file (*.txt)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(_schemes.schemes_to_file_text(self._parsed()))
        except OSError as exc:
            QMessageBox.warning(self, "Save rules", f"Could not save the file: {exc}")

    def _load(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load rules", "", "Text file (*.txt);;All files (*)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8-sig") as handle:
                text = handle.read()
        except (OSError, UnicodeDecodeError) as exc:
            QMessageBox.warning(self, "Load rules", f"Could not read the file: {exc}")
            return
        loaded = _schemes.file_text_to_custom(text, list(self._edits))
        if not loaded:
            QMessageBox.warning(self, "Load rules", "No rules for these schemes were found in the file.")
            return
        for name, body in loaded.items():
            self._edits[name].setPlainText(body)

    def _accept(self):
        problems, custom = [], {}
        for name, edit in self._edits.items():
            text = edit.toPlainText()
            scheme, issues = _schemes.text_to_scheme(text)
            problems += [f"{name}, {p}" for p in issues]
            if not scheme:
                problems.append(f"{name}: no categories; the built-in rules will be used")
            # keep the text only when it differs from the built-in rules
            if scheme and scheme != self._defaults[name]:
                custom[name] = text
        if problems:
            answer = QMessageBox.question(
                self, "Edit classification rules",
                "Some lines cannot be used and will be skipped:\n\n" + "\n".join(problems[:15])
                + "\n\nContinue?", QMessageBox.Yes | QMessageBox.No)
            if answer != QMessageBox.Yes:
                return
        self.result_custom = custom
        self.accept()


def edit_schemes(parent, defaults: Dict[str, dict], custom: Dict[str, str],
                 hint: str = "") -> Optional[Dict[str, str]]:
    """Show the editor. Returns the new custom texts (scheme name -> text, only
    for schemes that differ from the built-in ones), or None when cancelled."""
    dialog = SchemeEditor(parent, defaults, custom, hint)
    if dialog.exec_() == QDialog.Accepted:
        return dialog.result_custom
    return None
