"""Saving a plot or any part of a window as an image (Qt)."""
from __future__ import annotations

import logging

from AnyQt.QtWidgets import QFileDialog, QPushButton, QMessageBox

logger = logging.getLogger(__name__)


def save_widget_image(parent, target, default_name: str = "figure") -> str:
    """Ask for a file and save ``target`` to it. PNG (at twice the screen
    resolution) and JPG work for every widget; SVG and PDF-quality vector
    output for pyqtgraph plots. Returns the path, or '' when cancelled."""
    path, chosen = QFileDialog.getSaveFileName(
        parent, "Save image", f"{default_name}.png",
        "PNG image (*.png);;SVG vector image (*.svg);;JPEG image (*.jpg)")
    if not path:
        return ""
    low = path.lower()
    if not low.endswith((".png", ".svg", ".jpg", ".jpeg")):
        path += ".svg" if "svg" in chosen.lower() else (".jpg" if "jp" in chosen.lower() else ".png")
        low = path.lower()
    try:
        plot_item = target.getPlotItem() if hasattr(target, "getPlotItem") else None
        if low.endswith(".svg") and plot_item is not None:
            from pyqtgraph.exporters import SVGExporter
            SVGExporter(plot_item).export(path)
        elif plot_item is not None:
            from pyqtgraph.exporters import ImageExporter
            exporter = ImageExporter(plot_item)
            exporter.parameters()["width"] = max(int(target.width() * 2), 1600)
            exporter.export(path)
        else:
            if low.endswith(".svg"):
                path = path[:-4] + ".png"       # no vector form of a plain widget
            target.grab().save(path)
    except Exception as exc:  # noqa: BLE001
        logger.exception("saving the image failed")
        try:                                     # last resort: a screenshot of the widget
            target.grab().save(path if not low.endswith(".svg") else path[:-4] + ".png")
        except Exception:  # noqa: BLE001
            QMessageBox.warning(parent, "Save image", f"Could not save the image: {exc}")
            return ""
    return path


def add_save_image_button(layout, parent, target, default_name: str = "figure",
                          text: str = "Save image…") -> QPushButton:
    """A button that saves ``target`` (a plot, or a callable returning the
    widget to save) as an image; added to ``layout``."""
    button = QPushButton(text)
    button.setToolTip("Save the picture as PNG, SVG or JPG")

    def _save():
        widget = target() if callable(target) else target
        if widget is not None:
            save_widget_image(parent, widget, default_name)

    button.clicked.connect(_save)
    layout.addWidget(button)
    return button


def ask_network_file(parent, default_name: str = "network") -> str:
    """Ask where to save a network. The format follows the chosen file type:
    Pajek (.net, with .clu and .vec files next to it), GraphML, GEXF or CSV.
    Returns the path with its extension, or '' when cancelled."""
    from . import netexport
    path, chosen = QFileDialog.getSaveFileName(
        parent, "Export network", default_name, netexport.FILE_FILTER)
    if not path:
        return ""
    known = tuple(ext for _, ext in netexport.FORMATS)
    if not path.lower().endswith(known):
        path += next((ext for label, ext in netexport.FORMATS if label == chosen), ".net")
    return path


def add_export_network_button(layout, parent, exporter, default_name: str = "network",
                              text: str = "Export network…") -> QPushButton:
    """A button that asks for a file and calls ``exporter(path)``, which writes
    the network and returns the list of files written (or raises)."""
    button = QPushButton(text)
    button.setToolTip("Save the network for Pajek (.net with .clu and .vec), "
                      "as GraphML, as GEXF for Gephi, or as CSV tables of nodes and edges")

    def _export():
        path = ask_network_file(parent, default_name)
        if not path:
            return
        try:
            written = exporter(path)
        except Exception as exc:  # noqa: BLE001
            logger.exception("network export failed")
            QMessageBox.warning(parent, "Export network", f"Could not export the network: {exc}")
            return
        if not written:
            QMessageBox.information(parent, "Export network",
                                    "There is no network to export yet. Build it first.")
        else:
            import os
            QMessageBox.information(
                parent, "Export network",
                "Written:\n" + "\n".join(os.path.basename(str(w)) for w in written))

    button.clicked.connect(_export)
    layout.addWidget(button)
    return button
