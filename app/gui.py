"""Desktop app: shows the classifier in its own window instead of a browser.

Run with:  pythonw -m app.gui
The same web server runs inside this program on a private local port; the window
(Microsoft Edge WebView2, built into Windows) displays it. Closing the window stops
everything, including any running PDF job.
"""
import os
import socket
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG = Path(os.environ.get("LOCALAPPDATA", ROOT)) / "PDFClassifier" / "app_log.txt"


def _ensure_streams():
    """pythonw has no console: send any library output to a log file instead of crashing."""
    if sys.stdout is None or sys.stderr is None:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        f = open(LOG, "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or f
        sys.stderr = sys.stderr or f


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Api:
    """Functions the page can call when it runs inside the desktop window."""

    def __init__(self):
        self._window = None      # leading underscore: pywebview must not expose it to the page

    def save_excel(self, payload):
        import webview
        from .excel import build_excel
        base = Path(payload.get("filename") or "report").stem
        downloads = Path.home() / "Downloads"
        result = self._window.create_file_dialog(
            webview.FileDialog.SAVE,
            directory=str(downloads if downloads.exists() else Path.home()),
            save_filename=f"{base} - results.xlsx",
            file_types=("Excel files (*.xlsx)",),
        )
        if not result:
            return {"cancelled": True}
        path = result if isinstance(result, str) else result[0]
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        Path(path).write_bytes(build_excel(payload.get("rows", [])))
        return {"saved": path}


def main():
    _ensure_streams()
    os.chdir(ROOT)
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

    import uvicorn
    import webview
    from .server import app, shutdown_jobs

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):                      # wait until the server answers
        if server.started:
            break
        time.sleep(0.1)

    api = Api()
    window = webview.create_window("PDF Classifier - Tibb / Riyadat / Nazafat", f"http://127.0.0.1:{port}/",
                                   js_api=api, width=1280, height=860, min_size=(900, 600))
    api._window = window
    try:   # own taskbar identity, so Windows shows our logo instead of the Python icon
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("UmoorSehhat.PDFClassifier")
    except Exception:
        pass
    icon = ROOT / "assets" / "app.ico"
    webview.start(icon=str(icon) if icon.exists() else None)   # blocks until the window is closed

    shutdown_jobs()                           # stop a PDF job that may still be running
    server.should_exit = True


if __name__ == "__main__":                    # guard needed: worker processes re-import this module
    main()
