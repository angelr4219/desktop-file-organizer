#!/opt/miniconda3/bin/python3
"""
file_organizer.py — GUI for Angel's file sorting and GitHub sync system
"""
import sys
import os
import re
import json
import shutil
import subprocess
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path
from datetime import datetime, timedelta

import fitz  # PyMuPDF
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QTabWidget,
    QVBoxLayout, QHBoxLayout, QSplitter,
    QPushButton, QLabel, QTextEdit, QTreeWidget, QTreeWidgetItem,
    QFileDialog, QFrame, QScrollArea, QGroupBox,
    QStatusBar, QListWidget, QListWidgetItem, QMessageBox,
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QSize
from PyQt5.QtGui import QFont, QColor, QPixmap, QImage, QPalette

# ── Paths ──────────────────────────────────────────────────────────────────
HOME         = Path.home()
BASE_DIR     = HOME / "Desktop/Desktop-Angels-Mac-Mini"
SCRIPTS_DIR  = BASE_DIR / "scripts"
SORT_SCRIPT  = SCRIPTS_DIR / "sort_downloads.sh"
SYNC_SCRIPT  = SCRIPTS_DIR / "sync_repos.sh"
CLASSES_FILE = SCRIPTS_DIR / "classes.txt"
HW_DIR       = BASE_DIR / "Homework"
READINGS_DIR = BASE_DIR / "Random Readings"
MISC_DIR     = BASE_DIR / "Miscellaneous"
DOWNLOADS    = HOME / "Downloads"

# Read-aloud app (ChatGodApp file reader): reads notes / textbooks out loud with a live transcript
READER_DIR   = BASE_DIR / "Code/claude corner/ChatGodApp"
READER_URL   = "http://127.0.0.1:5050"

# ── Gruvbox palette ────────────────────────────────────────────────────────
BG     = "#282828"
BG1    = "#3c3836"
BG2    = "#504945"
FG     = "#ebdbb2"
FG1    = "#d5c4a1"
YELLOW = "#d79921"
ORANGE = "#d65d0e"
GREEN  = "#98971a"
BLUE   = "#458588"
RED    = "#cc241d"
AQUA   = "#689d6a"

STYLESHEET = f"""
QMainWindow, QWidget, QDialog {{
    background-color: {BG};
    color: {FG};
    font-family: "Menlo", "Monaco", "Courier New", monospace;
    font-size: 13px;
}}
QTabWidget::pane  {{ border: 1px solid {BG2}; background: {BG}; }}
QTabBar::tab      {{ background: {BG1}; color: {FG1}; padding: 8px 20px;
                     border: none; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ background: {BG}; color: {YELLOW};
                         border-bottom: 2px solid {YELLOW}; }}
QTabBar::tab:hover    {{ background: {BG2}; }}
QPushButton {{
    background: {BG1}; color: {FG}; border: 1px solid {BG2};
    border-radius: 4px; padding: 6px 14px;
}}
QPushButton:hover  {{ background: {BG2}; border-color: {YELLOW}; color: {YELLOW}; }}
QPushButton:disabled {{ color: {BG2}; }}
QPushButton#sort   {{ background: {GREEN}; color: {BG}; font-weight: bold; border: none; }}
QPushButton#sort:hover {{ background: #b8bb26; }}
QPushButton#sync   {{ background: {BLUE};  color: {FG}; font-weight: bold; border: none; }}
QPushButton#sync:hover {{ background: #83a598; }}
QTextEdit, QListWidget, QTreeWidget {{
    background: {BG1}; color: {FG}; border: 1px solid {BG2}; border-radius: 4px;
    selection-background-color: {BLUE};
}}
QScrollBar:vertical   {{ background: {BG1}; width: 8px; border: none; }}
QScrollBar::handle:vertical {{ background: {BG2}; border-radius: 4px; min-height: 20px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QGroupBox {{
    color: {YELLOW}; border: 1px solid {BG2}; border-radius: 6px;
    margin-top: 14px; padding-top: 6px;
}}
QGroupBox::title {{
    subcontrol-origin: margin; subcontrol-position: top left; padding: 0 6px;
}}
QSplitter::handle {{ background: {BG2}; }}
QStatusBar {{ background: {BG1}; color: {FG1}; border-top: 1px solid {BG2}; }}
QLabel#header {{ color: {YELLOW}; font-size: 14px; font-weight: bold; padding: 4px 0; }}
QFrame#dropZone {{
    border: 2px dashed {BG2}; border-radius: 8px; background: {BG1};
}}
QFrame#dropZone[active=true] {{
    border-color: {YELLOW}; background: {BG2};
}}
"""

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


# ══════════════════════════════════════════════════════════════════════════════
#  Read aloud (hands the file to the ChatGodApp reader)
# ══════════════════════════════════════════════════════════════════════════════
def _reader_alive() -> bool:
    try:
        urllib.request.urlopen(READER_URL + "/library", timeout=1)
        return True
    except Exception:
        return False


def read_aloud(path: str, on_error=None):
    """Start the reader if needed, load `path` into it, and open it in the browser."""
    def work():
        try:
            if not _reader_alive():
                py = READER_DIR / ".venv/bin/python"
                subprocess.Popen([str(py), "chat_god_app.py", "--no-browser"], cwd=READER_DIR,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                for _ in range(60):
                    time.sleep(0.25)
                    if _reader_alive():
                        break
            req = urllib.request.Request(READER_URL + "/load", data=json.dumps({"source": path}).encode(),
                                         headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=180)
            webbrowser.open(READER_URL)
        except Exception as exc:
            if on_error:
                on_error(str(exc))
    threading.Thread(target=work, daemon=True).start()


# ══════════════════════════════════════════════════════════════════════════════
#  Background script runner
# ══════════════════════════════════════════════════════════════════════════════
class ScriptRunner(QThread):
    line_out   = pyqtSignal(str)
    finished   = pyqtSignal(bool)  # True = success

    def __init__(self, cmd: list):
        super().__init__()
        self.cmd = cmd

    def run(self):
        try:
            proc = subprocess.Popen(
                self.cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1,
            )
            for raw in proc.stdout:
                self.line_out.emit(ANSI_RE.sub("", raw.rstrip()))
            proc.wait()
            self.finished.emit(proc.returncode == 0)
        except Exception as exc:
            self.line_out.emit(f"ERROR: {exc}")
            self.finished.emit(False)


# ══════════════════════════════════════════════════════════════════════════════
#  Drag-and-drop inbox
# ══════════════════════════════════════════════════════════════════════════════
class DropZone(QFrame):
    dropped = pyqtSignal(list)  # list of file paths

    def __init__(self):
        super().__init__()
        self.setObjectName("dropZone")
        self.setAcceptDrops(True)
        self.setMinimumHeight(140)

        lay = QVBoxLayout(self)
        self._hint = QLabel("⬇   Drag files here to preview destinations")
        self._hint.setAlignment(Qt.AlignCenter)
        self._hint.setStyleSheet(f"color: {FG1}; font-size: 13px; border: none;")
        lay.addWidget(self._hint)

        self._list = QListWidget()
        self._list.setVisible(False)
        lay.addWidget(self._list)

    # ── drag events ──
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._set_active(True)

    def dragLeaveEvent(self, e):
        self._set_active(False)

    def dropEvent(self, e):
        self._set_active(False)
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.dropped.emit(paths)

    def _set_active(self, on: bool):
        self.setProperty("active", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    # ── public ──
    def add_files(self, paths: list, predictions: list):
        self._hint.setVisible(False)
        self._list.setVisible(True)
        for path, pred in zip(paths, predictions):
            name = os.path.basename(path)
            item = QListWidgetItem(f"  {name}   →   {pred}")
            item.setForeground(QColor(AQUA))
            item.setData(Qt.UserRole, path)
            self._list.addItem(item)

    def get_paths(self) -> list:
        return [self._list.item(i).data(Qt.UserRole) for i in range(self._list.count())]

    def clear(self):
        self._list.clear()
        self._list.setVisible(False)
        self._hint.setVisible(True)


# ══════════════════════════════════════════════════════════════════════════════
#  Sorted-file tree widget (reused in Sort tab + Viewer tab)
# ══════════════════════════════════════════════════════════════════════════════
class FileTree(QTreeWidget):
    file_chosen = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setHeaderLabel("Sorted Files")
        self.setAnimated(True)
        self.setIconSize(QSize(16, 16))
        self.itemDoubleClicked.connect(self._on_double_click)
        self.refresh()

    def _on_double_click(self, item, _col):
        path = item.data(0, Qt.UserRole)
        if path and os.path.isfile(path):
            self.file_chosen.emit(path)

    def refresh(self):
        self.clear()
        roots = [
            ("📚  Homework",        HW_DIR),
            ("📖  Random Readings", READINGS_DIR),
            ("📦  Miscellaneous",   MISC_DIR),
        ]
        for label, path in roots:
            if not path.exists():
                continue
            top = QTreeWidgetItem([label])
            top.setForeground(0, QColor(YELLOW))
            top.setFont(0, QFont("Menlo", 13, QFont.Bold))
            self._populate(top, path)
            self.addTopLevelItem(top)
            top.setExpanded(True)

    def _populate(self, parent: QTreeWidgetItem, directory: Path):
        try:
            entries = sorted(directory.iterdir(),
                             key=lambda p: (p.is_file(), p.name.lower()))
        except PermissionError:
            return
        for entry in entries:
            if entry.name.startswith("."):
                continue
            item = QTreeWidgetItem([entry.name])
            if entry.is_dir():
                item.setForeground(0, QColor(BLUE))
                self._populate(item, entry)
            else:
                item.setData(0, Qt.UserRole, str(entry))
                ext = entry.suffix.lower()
                if ext == ".pdf":
                    item.setForeground(0, QColor(ORANGE))
                elif ext in (".tex", ".txt", ".md"):
                    item.setForeground(0, QColor(GREEN))
                else:
                    item.setForeground(0, QColor(FG1))
            parent.addChild(item)


# ══════════════════════════════════════════════════════════════════════════════
#  PDF / text document viewer
# ══════════════════════════════════════════════════════════════════════════════
class DocViewer(QWidget):
    def __init__(self):
        super().__init__()
        self._doc   = None
        self._page  = 0
        self._path  = None
        self._build()

    def _build(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)

        # ── toolbar ──
        bar = QHBoxLayout()
        self.open_btn   = QPushButton("📂  Open File")
        self.prev_btn   = QPushButton("‹  Prev")
        self.page_lbl   = QLabel("—")
        self.page_lbl.setAlignment(Qt.AlignCenter)
        self.page_lbl.setMinimumWidth(100)
        self.next_btn   = QPushButton("Next  ›")
        self.ext_btn    = QPushButton("↗  Open in Preview")
        self.read_btn   = QPushButton("🔊  Read Aloud")
        self.export_btn = QPushButton("💾  Export as PDF")

        self.open_btn.clicked.connect(self._pick_file)
        self.prev_btn.clicked.connect(self._prev)
        self.next_btn.clicked.connect(self._next)
        self.ext_btn.clicked.connect(self._open_external)
        self.read_btn.clicked.connect(self._read_aloud)
        self.read_btn.setToolTip("Read this file out loud in the reader (math is spoken properly)")
        self.export_btn.clicked.connect(self._export_pdf)

        for w in (self.open_btn, self.prev_btn, self.page_lbl,
                  self.next_btn, self.ext_btn, self.read_btn, self.export_btn):
            bar.addWidget(w)
        bar.addStretch()
        lay.addLayout(bar)

        # ── PDF scroll area ──
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setAlignment(Qt.AlignCenter)
        self.scroll.setStyleSheet(f"background: {BG1}; border: none;")
        self._img_lbl = QLabel()
        self._img_lbl.setAlignment(Qt.AlignCenter)
        self._img_lbl.setStyleSheet(f"background: {BG1}; padding: 12px;")
        self.scroll.setWidget(self._img_lbl)

        # ── plain-text view ──
        self.text_view = QTextEdit()
        self.text_view.setReadOnly(True)
        self.text_view.setFont(QFont("Menlo", 12))
        self.text_view.setVisible(False)

        lay.addWidget(self.scroll, stretch=1)
        lay.addWidget(self.text_view, stretch=1)
        self._update_nav()

    # ── public entry point ──
    def load(self, path: str):
        self._path = path
        ext = Path(path).suffix.lower()
        if ext == ".pdf":
            self._load_pdf(path)
        else:
            self._load_text(path)

    def _load_pdf(self, path: str):
        try:
            self._doc  = fitz.open(path)
            self._page = 0
            self.scroll.setVisible(True)
            self.text_view.setVisible(False)
            self._render()
        except Exception as exc:
            self._show_text(f"Could not open PDF:\n{exc}")
        self._update_nav()

    def _load_text(self, path: str):
        self._doc = None
        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
        except Exception as exc:
            text = f"Could not read file:\n{exc}"
        self._show_text(text)
        self.page_lbl.setText(Path(path).name)
        self._update_nav()

    def _show_text(self, text: str):
        self.scroll.setVisible(False)
        self.text_view.setVisible(True)
        self.text_view.setPlainText(text)

    def _render(self):
        if not self._doc:
            return
        page = self._doc[self._page]
        pix  = page.get_pixmap(matrix=fitz.Matrix(1.8, 1.8))
        img  = QImage(pix.samples, pix.width, pix.height,
                      pix.stride, QImage.Format_RGB888)
        self._img_lbl.setPixmap(QPixmap.fromImage(img))
        self.page_lbl.setText(f"Page {self._page + 1} / {len(self._doc)}")

    def _prev(self):
        if self._doc and self._page > 0:
            self._page -= 1
            self._render()
            self._update_nav()

    def _next(self):
        if self._doc and self._page < len(self._doc) - 1:
            self._page += 1
            self._render()
            self._update_nav()

    def _update_nav(self):
        has = self._doc is not None
        total = len(self._doc) if has else 0
        self.prev_btn.setEnabled(has and self._page > 0)
        self.next_btn.setEnabled(has and self._page < total - 1)
        self.ext_btn.setEnabled(self._path is not None)
        self.read_btn.setEnabled(self._path is not None)
        is_text = self._path is not None and Path(self._path).suffix.lower() != ".pdf"
        self.export_btn.setEnabled(is_text)

    def _open_external(self):
        if self._path:
            subprocess.run(["open", self._path])

    def _read_aloud(self):
        if self._path:
            read_aloud(self._path, on_error=lambda msg: print(f"Read aloud failed: {msg}"))

    def _export_pdf(self):
        if not self._path:
            return
        src = Path(self._path)
        out, _ = QFileDialog.getSaveFileName(
            self, "Save as PDF", str(src.with_suffix(".pdf")), "PDF (*.pdf)"
        )
        if not out:
            return
        try:
            text = src.read_text(encoding="utf-8", errors="replace")
            doc  = fitz.open()
            lines = text.split("\n")
            font_size = 10
            line_h    = font_size * 1.4
            margin    = 72
            page_w, page_h = 595, 842  # A4

            def new_page():
                p = doc.new_page(width=page_w, height=page_h)
                return p, margin

            page, y = new_page()
            for line in lines:
                if y + line_h > page_h - margin:
                    page, y = new_page()
                page.insert_text(
                    (margin, y), line,
                    fontsize=font_size, fontname="Courier",
                    color=(0.922, 0.859, 0.698),  # gruvbox FG on dark bg
                )
                y += line_h

            doc.save(out)
            QMessageBox.information(self, "Saved", f"PDF saved to:\n{out}")
        except Exception as exc:
            QMessageBox.warning(self, "Export Failed", str(exc))

    def _pick_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open File", str(HW_DIR),
            "Documents (*.pdf *.tex *.txt *.md);;All Files (*)"
        )
        if path:
            self.load(path)


# ══════════════════════════════════════════════════════════════════════════════
#  Main Window
# ══════════════════════════════════════════════════════════════════════════════
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Angel's File Organizer")
        self.setMinimumSize(1200, 760)
        self._runner = None
        self._build()

    def _build(self):
        tabs = QTabWidget()
        tabs.addTab(self._sort_tab(),   "  ⚙  Sort & Sync  ")
        tabs.addTab(self._classes_tab(), "  📋  Classes  ")
        tabs.addTab(self._viewer_tab(), "  📄  Document Viewer  ")
        self.setCentralWidget(tabs)

        self._status = QStatusBar()
        self.setStatusBar(self._status)
        self._status.showMessage("Ready")

    # ── Tab 1: Sort & Sync ────────────────────────────────────────────────
    def _sort_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(8)

        # Action bar
        abar = QHBoxLayout()
        self.sort_btn = QPushButton("▶  Run Sort")
        self.sort_btn.setObjectName("sort")
        self.sort_btn.setMinimumHeight(36)
        self.sort_btn.clicked.connect(self._run_sort)

        self.sync_btn = QPushButton("🔄  Sync Repos")
        self.sync_btn.setObjectName("sync")
        self.sync_btn.setMinimumHeight(36)
        self.sync_btn.clicked.connect(self._run_sync)

        self._week_lbl = QLabel(f"Week: {self._week_label()}")
        self._week_lbl.setStyleSheet(f"color: {FG1}; padding: 0 12px;")
        self._last_run = QLabel("Last run: —")
        self._last_run.setStyleSheet(f"color: {FG1};")

        abar.addWidget(self.sort_btn)
        abar.addWidget(self.sync_btn)
        abar.addStretch()
        abar.addWidget(self._week_lbl)
        abar.addWidget(self._last_run)
        lay.addLayout(abar)

        # Splitter: drop zone | file tree
        splitter = QSplitter(Qt.Horizontal)

        # Left: drop zone
        left = QGroupBox("Drag & Drop Files")
        ll = QVBoxLayout(left)
        self._drop = DropZone()
        self._drop.dropped.connect(self._on_drop)
        ll.addWidget(self._drop, stretch=1)
        btns = QHBoxLayout()
        clear_btn = QPushButton("Clear")
        clear_btn.clicked.connect(self._drop.clear)
        go_btn = QPushButton("▶  Sort These Files")
        go_btn.clicked.connect(self._sort_dropped)
        btns.addWidget(clear_btn)
        btns.addWidget(go_btn)
        ll.addLayout(btns)

        # Right: sorted file tree
        right = QGroupBox("Sorted Files")
        rl = QVBoxLayout(right)
        self._tree = FileTree()
        self._tree.file_chosen.connect(self._open_viewer)
        refresh_btn = QPushButton("↻  Refresh")
        refresh_btn.clicked.connect(self._tree.refresh)
        rl.addWidget(self._tree, stretch=1)
        rl.addWidget(refresh_btn)

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setSizes([400, 600])
        lay.addWidget(splitter, stretch=1)

        # Log
        log_grp = QGroupBox("Output Log")
        log_lay = QVBoxLayout(log_grp)
        self._log = QTextEdit()
        self._log.setReadOnly(True)
        self._log.setFont(QFont("Menlo", 11))
        self._log.setMaximumHeight(160)
        log_lay.addWidget(self._log)
        lay.addWidget(log_grp)

        return w

    # ── Tab 2: Classes ────────────────────────────────────────────────────
    def _classes_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)

        lbl = QLabel("Edit classes.txt — format:  CLASSNAME: keyword1, keyword2, ...")
        lbl.setObjectName("header")
        lay.addWidget(lbl)

        self._cls_edit = QTextEdit()
        self._cls_edit.setFont(QFont("Menlo", 13))
        if CLASSES_FILE.exists():
            self._cls_edit.setPlainText(CLASSES_FILE.read_text())
        lay.addWidget(self._cls_edit, stretch=1)

        bar = QHBoxLayout()
        reload_btn = QPushButton("↩  Reload")
        reload_btn.clicked.connect(self._reload_classes)
        save_btn = QPushButton("💾  Save")
        save_btn.clicked.connect(self._save_classes)
        bar.addWidget(reload_btn)
        bar.addWidget(save_btn)
        bar.addStretch()
        lay.addLayout(bar)
        return w

    # ── Tab 3: Document Viewer ─────────────────────────────────────────────
    def _viewer_tab(self):
        w = QWidget()
        lay = QHBoxLayout(w)

        left = QGroupBox("Files")
        left.setMaximumWidth(280)
        ll = QVBoxLayout(left)
        self._vtree = FileTree()
        self._vtree.file_chosen.connect(self._load_viewer)
        ref_btn = QPushButton("↻  Refresh")
        ref_btn.clicked.connect(self._vtree.refresh)
        ll.addWidget(self._vtree, stretch=1)
        ll.addWidget(ref_btn)

        right = QGroupBox("Viewer")
        rl = QVBoxLayout(right)
        self._viewer = DocViewer()
        rl.addWidget(self._viewer)

        lay.addWidget(left)
        lay.addWidget(right, stretch=1)
        return w

    # ── Helpers ────────────────────────────────────────────────────────────
    def _week_label(self) -> str:
        today = datetime.today()
        sun   = today - timedelta(days=(today.weekday() + 1) % 7)
        sat   = sun + timedelta(days=6)
        return f"{sun.strftime('%b %d')} – {sat.strftime('%b %d')}"

    def _append_log(self, text: str, color: str = FG):
        self._log.append(f'<span style="color:{color};">{text}</span>')
        sb = self._log.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _predict(self, filepath: str) -> str:
        fname = os.path.basename(filepath).lower()
        classes: dict[str, list] = {}
        if CLASSES_FILE.exists():
            for line in CLASSES_FILE.read_text().splitlines():
                line = line.strip()
                if not line or line.startswith("#") or ":" not in line:
                    continue
                name, kws = line.split(":", 1)
                classes[name.strip()] = [k.strip().lower() for k in kws.split(",")]

        matched = next(
            (cn for cn, kws in classes.items()
             if any(k in fname for k in kws + [cn.lower()])),
            None
        )
        is_hw = any(k in fname for k in ("hw", "homework", "solution", "sol"))
        if matched and is_hw:
            return f"Homework/…/{matched}/"
        if matched:
            return f"Random Readings/…/{matched}/"
        if any(k in fname for k in ("gmail", "lease", "payment", "enrollment", "invoice")):
            return "Miscellaneous/Personal/"
        if "cnsi" in fname:
            return "Miscellaneous/CNSI/"
        return "Miscellaneous/week-of-…/"

    # ── Script running ─────────────────────────────────────────────────────
    def _run_script(self, script: Path, label: str, after=None):
        if self._runner and self._runner.isRunning():
            self._append_log("⚠  A script is already running — please wait.", ORANGE)
            return
        self._append_log(f"\n── {label} ──", YELLOW)
        self.sort_btn.setEnabled(False)
        self.sync_btn.setEnabled(False)
        self._status.showMessage(f"Running {label}…")

        self._runner = ScriptRunner(["/bin/bash", str(script)])
        self._runner.line_out.connect(self._append_log)
        self._runner.finished.connect(lambda ok: self._script_done(label, ok, after))
        self._runner.start()

    def _script_done(self, label: str, ok: bool, after=None):
        self.sort_btn.setEnabled(True)
        self.sync_btn.setEnabled(True)
        ts = datetime.now().strftime("%H:%M:%S")
        if ok:
            self._append_log(f"✓  {label} finished at {ts}", GREEN)
            self._status.showMessage(f"{label} completed — {ts}")
            self._last_run.setText(f"Last run: {ts}")
            self._tree.refresh()
        else:
            self._append_log(f"✗  {label} failed at {ts}", RED)
            self._status.showMessage(f"{label} failed")
        if after:
            after()

    def _run_sort(self):
        self._run_script(SORT_SCRIPT, "Sort Downloads")

    def _run_sync(self):
        self._run_script(SYNC_SCRIPT, "Sync Repos")

    # ── Drop zone ──────────────────────────────────────────────────────────
    def _on_drop(self, paths: list):
        preds = [self._predict(p) for p in paths]
        self._drop.add_files(paths, preds)
        self._append_log(f"Queued {len(paths)} file(s).", AQUA)

    def _sort_dropped(self):
        paths = self._drop.get_paths()
        if not paths:
            return
        for p in paths:
            dest = DOWNLOADS / os.path.basename(p)
            if not dest.exists():
                shutil.copy2(p, dest)
                self._append_log(f"  Copied to Downloads: {os.path.basename(p)}", GREEN)
        self._run_sort()

    # ── Classes tab ────────────────────────────────────────────────────────
    def _reload_classes(self):
        if CLASSES_FILE.exists():
            self._cls_edit.setPlainText(CLASSES_FILE.read_text())

    def _save_classes(self):
        CLASSES_FILE.write_text(self._cls_edit.toPlainText())
        created = self._apply_class_folders()
        self._tree.refresh()
        self._vtree.refresh()
        msg = "classes.txt saved."
        if created:
            msg += f"\n\nCreated folders for: {', '.join(created)}"
        QMessageBox.information(self, "Saved", msg)
        self._append_log(f"classes.txt saved — folders created: {created or 'none new'}", GREEN)

    def _parse_class_names(self) -> list:
        """Return list of class names from current classes.txt."""
        names = []
        if not CLASSES_FILE.exists():
            return names
        for line in CLASSES_FILE.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or ":" not in line:
                continue
            name = line.split(":", 1)[0].strip()
            if name:
                names.append(name)
        return names

    def _current_quarter() -> str:
        m = datetime.today().month
        y = datetime.today().year
        if   m <= 3:  return f"{y}-Q1-Jan-Mar"
        elif m <= 6:  return f"{y}-Q2-Apr-Jun"
        elif m <= 9:  return f"{y}-Q3-Jul-Sep"
        else:         return f"{y}-Q4-Oct-Dec"

    def _apply_class_folders(self) -> list:
        """Create quarter subfolders for any class not yet on disk. Returns list of new names."""
        quarter = MainWindow._current_quarter()
        today   = datetime.today()
        sun     = today - timedelta(days=(today.weekday() + 1) % 7)
        week_lbl = f"week-of-{sun.strftime('%Y-%m-%d')}"

        created = []
        for cname in self._parse_class_names():
            hw_path  = HW_DIR      / quarter / cname
            rd_path  = READINGS_DIR / quarter / cname / week_lbl
            new = False
            for p in (hw_path, rd_path):
                if not p.exists():
                    p.mkdir(parents=True, exist_ok=True)
                    new = True
            if new:
                created.append(cname)
        return created

    # ── Cross-tab viewer ───────────────────────────────────────────────────
    def _open_viewer(self, path: str):
        tabs = self.centralWidget()
        tabs.setCurrentIndex(2)
        self._viewer.load(path)

    def _load_viewer(self, path: str):
        self._viewer.load(path)


# ── Entry point ────────────────────────────────────────────────────────────
def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLESHEET)
    win = MainWindow()
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
