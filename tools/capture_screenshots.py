#!/usr/bin/env python3
"""Capture one PNG per Biblium widget into docs/_static/img/<module>.png.

Each widget renders in its OWN subprocess (a hard crash in one cannot abort the
run). System fonts are loaded so control labels are readable, and an optional
sample dataset is fed to widgets that accept a "Data" input so views populate.

Run with ORANGE's Python::

    "%LOCALAPPDATA%\\Programs\\Orange\\python.exe" tools/capture_screenshots.py

Without an argument the OpenAlex sample that ships with Biblium is loaded
(through the Bibliographic Data widget) and given to every widget that has a
"Data" input; a file readable by Orange can be given instead. After the data
arrive, the widget's own run button is pressed and its computation awaited, so
that the pictures show results. Widgets that would go to the internet are
shown with their controls only.
"""
import os
import sys
import glob
import subprocess
import importlib.util

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# Make Qt find fonts (Orange's bundled Qt often ships none) so labels render.
for _fdir in (r"C:\Windows\Fonts", "/usr/share/fonts",
              "/System/Library/Fonts", os.path.expanduser("~/.fonts")):
    if os.path.isdir(_fdir):
        os.environ.setdefault("QT_QPA_FONTDIR", _fdir)
        break

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WIDGETS = os.path.join(ROOT, "orangebib", "widgets")
OUT = os.path.join(ROOT, "docs", "_static", "img")
os.makedirs(OUT, exist_ok=True)
REPORT = os.path.join(HERE, "capture_report.txt")


def _ensure_fonts(app):
    from AnyQt.QtGui import QFont, QFontDatabase
    loaded = False
    fdir = os.environ.get("QT_QPA_FONTDIR", "")
    for ttf in ("arial.ttf", "segoeui.ttf", "tahoma.ttf", "calibri.ttf",
                "DejaVuSans.ttf"):
        p = os.path.join(fdir, ttf)
        if os.path.exists(p):
            QFontDatabase.addApplicationFont(p)
            loaded = True
    fams = QFontDatabase().families() if hasattr(QFontDatabase, "families") \
        else QFontDatabase.families()
    fam = "Arial" if "Arial" in fams else (fams[0] if fams else "")
    if fam:
        app.setFont(QFont(fam, 9))
    return loaded


def _capture_one(path, data_path):
    import faulthandler
    faulthandler.enable()          # a crash then says where it happened
    from AnyQt.QtWidgets import QApplication
    from AnyQt.QtCore import Qt
    try:
        QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    except Exception:
        pass
    app = QApplication.instance() or QApplication(sys.argv[:1])
    try:
        _ensure_fonts(app)
    except Exception:
        pass

    name = "owdoc_" + os.path.basename(path)[:-3]
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    from Orange.widgets.widget import OWWidget
    cls = None
    for obj in vars(mod).values():
        if isinstance(obj, type) and issubclass(obj, OWWidget) \
                and obj.__module__ == mod.__name__ and getattr(obj, "name", None):
            cls = obj
            break
    if cls is None:
        return 2

    w = cls()
    base = os.path.basename(path)[:-3]
    fed = False
    if data_path and os.path.exists(data_path) and hasattr(w, "set_data") \
            and base not in NO_DATA:
        try:
            data = _load_table(data_path)
            w.set_data(data)
            if hasattr(w, "handleNewSignals"):
                w.handleNewSignals()
            fed = True
        except Exception:
            pass
    if fed and base not in NO_RUN and not os.environ.get("BIBLIUM_NORUN"):
        try:
            _press_run(w, app)
        except Exception:
            pass
    # show off-screen so the layout is fully realised (subprocess-isolated, so a
    # paint crash in one widget cannot abort the whole run), then size the widget
    # to its content before grabbing so nothing is clipped.
    w.show()
    app.processEvents()
    try:
        w.adjustSize()
    except Exception:
        pass
    sh = w.sizeHint()
    # A widget whose size hint is enormous cannot be painted into one picture
    # (the picture would be empty and grabbing it crashes): keep to a size a
    # screen could show.
    width = min(max(1100, sh.width()), 2000)
    height = min(max(780, sh.height()), 1400)
    print("size hint %dx%d -> picture %dx%d" % (sh.width(), sh.height(), width, height),
          file=sys.stderr, flush=True)
    w.resize(width, height)
    app.processEvents()
    if w.width() > 2400 or w.height() > 1800:
        # the layout insists on more room than a picture can have
        ms = w.minimumSizeHint()
        print("layout minimum %dx%d, window became %dx%d; forcing %dx%d"
              % (ms.width(), ms.height(), w.width(), w.height(), width, height),
              file=sys.stderr, flush=True)
        w.setFixedSize(width, height)
        app.processEvents()
    print("window %dx%d" % (w.width(), w.height()), file=sys.stderr, flush=True)
    for _ in range(4):
        app.processEvents()
    out_png = os.path.join(OUT, os.path.basename(path)[:-3] + ".png")
    pix = w.grab()
    pix.save(out_png)
    try:
        w.close()
    except Exception:
        pass
    return 0 if os.path.exists(out_png) else 3


# Widgets that fetch from the internet, write files or need other inputs: they
# get no data, or get data but are not run.
NO_DATA = {"owbibliographicdata"}
NO_RUN = {"owopenalexenrichment", "owsemanticscholar", "owoafinder", "owaltmetrics",
          "owaidescribe", "owreferencediversity", "owreportgenerator", "owopenscience",
          "owdeduplicate", "owintegrityaudit", "owdashboard", "owliteraturematrix",
          "owcitationpatterns", "owresearchgaps"}
RUN_BUTTONS = ("run_btn", "compute_btn", "analyze_btn", "analyse_btn", "plot_btn",
               "apply_btn", "generate_btn", "build_btn", "detect_btn", "commit_btn")


def _load_table(data_path):
    if data_path.endswith(".pkl"):
        import pickle
        with open(data_path, "rb") as handle:
            return pickle.load(handle)
    from Orange.data import Table
    return Table(data_path)


def _press_run(w, app, wait_s=60):
    """Press the widget's run button (or call commit) and wait for its worker."""
    import time
    button = next((getattr(w, n) for n in RUN_BUTTONS
                   if getattr(w, n, None) is not None and hasattr(getattr(w, n), "click")), None)
    if button is not None:
        if button.isEnabled():
            button.click()
    elif callable(getattr(w, "commit", None)):
        try:
            w.commit()
        except TypeError:
            pass
    end = time.time() + wait_s
    while time.time() < end:
        app.processEvents()
        worker = getattr(w, "_worker", None) or getattr(w, "worker", None)
        running = False
        try:
            running = worker is not None and worker.isRunning()
        except Exception:
            running = False
        if not running:
            break
        time.sleep(0.05)
    for _ in range(20):
        app.processEvents()
        time.sleep(0.02)


def _make_sample(out_path):
    """The OpenAlex sample shipped with Biblium, loaded by Bibliographic Data
    exactly as a user would get it, saved as a pickled Orange table."""
    from AnyQt.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(sys.argv[:1])
    sys.path.insert(0, ROOT)
    from orangebib.widgets.owbibliographicdata import OWBibliographicData
    w = OWBibliographicData()
    got = {}
    w.Outputs.data.send = lambda table, *a, **k: got.__setitem__("data", table)
    w.selected_sample = "openalex"
    w._load_data()
    for _ in range(50):
        app.processEvents()
    if got.get("data") is None:
        return 4
    import pickle
    with open(out_path, "wb") as handle:
        pickle.dump(got["data"], handle)
    return 0


def _run_parent(data_path):
    if not data_path:
        import tempfile
        sample = os.path.join(tempfile.gettempdir(), "biblium_capture_sample.pkl")
        r = subprocess.run([sys.executable, os.path.abspath(__file__)],
                           env=dict(os.environ, BIBLIUM_MAKE_SAMPLE=sample),
                           capture_output=True, text=True, timeout=600)
        if r.returncode == 0 and os.path.exists(sample):
            data_path = sample
            print("sample data:", sample)
        else:
            print("could not load the Biblium sample; widgets are captured without data")
            print((r.stderr or "").strip()[-400:])
    files = sorted(glob.glob(os.path.join(WIDGETS, "ow*.py")))
    only = {s.strip() for s in os.environ.get("BIBLIUM_ONLY", "").split(",") if s.strip()}
    if only:                       # e.g. BIBLIUM_ONLY=owgeographic,owracebar
        files = [f for f in files if os.path.basename(f)[:-3] in only]
    results = []
    for f in files:
        base = os.path.basename(f)[:-3]
        env = dict(os.environ, BIBLIUM_ONE=f)
        if data_path:
            env["BIBLIUM_DATA"] = data_path
        r = None
        try:
            r = subprocess.run([sys.executable, os.path.abspath(__file__)],
                               env=env, capture_output=True, text=True,
                               timeout=300)
            code = r.returncode
        except subprocess.TimeoutExpired:
            code = -9
        png = os.path.join(OUT, base + ".png")
        if code != 0:
            # the computation or its picture failed off-screen: take the
            # widget with its data but without running it
            try:
                r2 = subprocess.run([sys.executable, os.path.abspath(__file__)],
                                    env=dict(env, BIBLIUM_NORUN="1"), capture_output=True,
                                    text=True, timeout=300)
                if r2.returncode == 0:
                    code = 0
                    print("   (", base, "captured without running it )")
            except subprocess.TimeoutExpired:
                pass
        if code == 0 and os.path.exists(png):
            results.append(("ok", base, ""))
            print("captured", base)
        else:
            err = "exit %s" % code
            try:
                lines = [ln for ln in r.stderr.splitlines()
                         if ln.strip() and not ln.startswith("QPainter::")]
                if lines:
                    err = "\n    " + "\n    ".join(ln[:200] for ln in lines[-40:])
            except Exception:
                pass
            results.append(("FAILED", base, "exit=%s %s" % (code, err)))
            print("FAILED", base, "-> exit", code)

    ok = sum(1 for s, _, _ in results if s == "ok")
    fail = len(results) - ok
    with open(REPORT, "w", encoding="utf-8") as fh:
        fh.write("captured=%d failed=%d  (data=%s)\n\n" % (ok, fail, data_path or "none"))
        for status, base, err in results:
            if status != "ok":
                fh.write("%s\t%s\t%s\n" % (status, base, err))
    print("\nDone: %d captured, %d failed -> %s" % (ok, fail, OUT))
    print("report ->", REPORT)
    failed = [b for s, b, _ in results if s != "ok"]
    if failed:
        print("FAILED widgets:", ", ".join(failed))


def main():
    one = os.environ.get("BIBLIUM_ONE")
    data_path = os.environ.get("BIBLIUM_DATA")
    if not data_path and len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
        data_path = sys.argv[1]
    if os.environ.get("BIBLIUM_MAKE_SAMPLE"):
        sys.exit(_make_sample(os.environ["BIBLIUM_MAKE_SAMPLE"]))
    if one:
        sys.exit(_capture_one(one, data_path))
    _run_parent(data_path)


if __name__ == "__main__":
    main()
