"""Runs ONE PDF job in a separate process.

The heavy parts (PyTorch, CLIP, EasyOCR) are loaded only inside this process.
When the job finishes - or is cancelled - the process exits and Windows gets
back all of its memory. The web server itself never loads the AI models.
"""
import json
import os
from pathlib import Path


def _internet_ok(timeout=3) -> bool:
    """One quick check (honours proxy settings). False = no internet / blocked / too slow."""
    import urllib.error
    import urllib.request
    try:
        import ssl
        import truststore                      # use the Windows certificate store
        ctx = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except ImportError:
        ctx = None
    try:
        opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ctx))   # honours proxy env vars
        opener.open(urllib.request.Request("https://huggingface.co", method="HEAD"), timeout=timeout)
        return True
    except urllib.error.HTTPError:
        return True                            # server answered (any status) -> internet works
    except Exception:
        return False


def _ensure_streams():
    """In the desktop app there is no console: send library output to a log file instead of crashing."""
    import sys
    if sys.stdout is None or sys.stderr is None:
        log = Path(os.environ.get("LOCALAPPDATA", ".")) / "PDFClassifier" / "app_log.txt"
        log.parent.mkdir(parents=True, exist_ok=True)
        f = open(log, "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or f
        sys.stderr = sys.stderr or f


def run_job(pdf_path, images_per_row, out_queue, cancel_event):
    _ensure_streams()
    # The model update check stays ON, but if the internet is missing or failing we skip it
    # for this job and use the models already saved on this PC - the work never stops.
    if not _internet_ok():
        os.environ["HF_HUB_OFFLINE"] = "1"
        out_queue.put({"type": "status", "message": "Working offline…"})
    os.environ.setdefault("HF_HUB_ETAG_TIMEOUT", "5")
    os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "15")
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    try:
        root = Path(__file__).resolve().parent.parent
        from .settings import load_config
        config = load_config(root)
        out_queue.put({"type": "status", "message": "Preparing…"})
        from .pipeline import Pipeline          # heavy imports happen only here
        pipeline = Pipeline(root, config)
        for event in pipeline.process(pdf_path, images_per_row):
            if cancel_event.is_set():
                break
            out_queue.put(event)
    except Exception:                            # details go to the log, a plain message to the screen
        import traceback
        traceback.print_exc()
        out_queue.put({"type": "error", "message": "Something went wrong while processing this PDF. Please try again."})
    finally:
        out_queue.put(None)                      # end-of-job marker; process then exits
