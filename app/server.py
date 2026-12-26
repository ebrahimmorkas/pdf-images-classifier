"""FastAPI web server. Run with:  .venv\\Scripts\\python.exe -m uvicorn app.server:app --port 8000

The server is deliberately lightweight: it never loads the AI models itself.
Each PDF is processed in its own worker process (app/worker.py) which exits when
the job is done or cancelled, so all memory/CPU is given back to the computer.
"""
import asyncio
import json
import multiprocessing as mp
import os
import queue as queue_mod
import shutil
import tempfile
import threading
from pathlib import Path
from urllib.parse import quote

from fastapi import Body, FastAPI, File, Form, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse

from .excel import build_excel
from .settings import load_config
from .worker import run_job

ROOT = Path(__file__).resolve().parent.parent
CONFIG = load_config(ROOT)
KEYWORDS = json.loads((ROOT / "keywords.json").read_text(encoding="utf-8"))
_JAMAATS_FILE = ROOT / "jamaats.json"
JAMAATS = json.loads(_JAMAATS_FILE.read_text(encoding="utf-8"))["jamaats"] if _JAMAATS_FILE.exists() else []
_ACTIVITIES_FILE = ROOT / "activities.json"
ACTIVITIES = json.loads(_ACTIVITIES_FILE.read_text(encoding="utf-8"))["activities"] if _ACTIVITIES_FILE.exists() else []

app = FastAPI(title="PDF Row Classifier", docs_url=None, redoc_url=None, openapi_url=None)
_ctx = mp.get_context("spawn")
_job_lock = threading.Lock()          # one PDF at a time keeps memory use predictable
_current = {"cancel": None, "proc": None}   # handles of the running job


def shutdown_jobs():
    """Stop any running PDF job immediately (used when the desktop window closes)."""
    if _current["cancel"] is not None:
        _current["cancel"].set()
    proc = _current["proc"]
    if proc is not None and proc.is_alive():
        proc.terminate()
        proc.join(timeout=5)


@app.get("/")
def index():
    page = ROOT / "static" / "index.html"
    if page.exists():                       # development copy
        return FileResponse(page)
    from . import _ui                      # installed package: page is embedded (compressed) in the code
    return HTMLResponse(_ui.page())


@app.get("/logo.png")
def logo():
    return FileResponse(ROOT / "assets" / "logo.png")


@app.get("/favicon.ico")
def favicon():
    return FileResponse(ROOT / "assets" / "app.ico")


@app.get("/api/config")
def get_config():
    # read from the JSON files - no AI model is loaded just to open the page
    return {"images_per_row": CONFIG["images_per_row"], "categories": KEYWORDS["categories"],
            "jamaats": [{"jamaat": e["jamaat"], "jamiat": e["jamiat"]} for e in JAMAATS],
            "activities": [{"name": e["name"], "category": e["category"]} for e in ACTIVITIES]}


@app.post("/api/excel")
async def excel(payload: dict = Body(...)):
    """Body: {'filename': 'report.pdf', 'rows': [{'jamaat': str, 'categories': [...], 'activity': str}, ...]}"""
    data = build_excel(payload.get("rows", []))
    base = Path(payload.get("filename") or "report").stem
    name = f"{base} - results.xlsx"
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"},
    )


@app.post("/api/classify")
async def classify(file: UploadFile = File(...), images_per_row: int = Form(None)):
    # save upload to disk in chunks - the PDF is never held fully in memory
    fd, path = tempfile.mkstemp(suffix=".pdf")
    with os.fdopen(fd, "wb") as out:
        shutil.copyfileobj(file.file, out, length=1024 * 1024)
    n = images_per_row or CONFIG["images_per_row"]

    # a new upload replaces any job still running (e.g. the user picked another PDF)
    if _current["cancel"] is not None:
        _current["cancel"].set()

    events: asyncio.Queue = asyncio.Queue()
    loop = asyncio.get_running_loop()
    cancel = _ctx.Event()

    def supervise():
        """Start the worker process, forward its results, and make sure it is gone at the end."""
        with _job_lock:
            proc = None
            try:
                if cancel.is_set():
                    return
                _current["cancel"] = cancel
                q = _ctx.Queue()
                proc = _ctx.Process(target=run_job, args=(path, n, q, cancel), daemon=True)
                proc.start()
                _current["proc"] = proc
                while True:
                    try:
                        ev = q.get(timeout=1)
                    except queue_mod.Empty:
                        if not proc.is_alive():
                            loop.call_soon_threadsafe(events.put_nowait,
                                                      {"type": "error", "message": "Processing stopped unexpectedly. Please try again."})
                            break
                        if cancel.is_set():
                            break
                        continue
                    if ev is None:
                        break
                    loop.call_soon_threadsafe(events.put_nowait, ev)
            finally:
                if proc is not None:
                    proc.join(timeout=10)            # normal exit releases everything
                    if proc.is_alive():              # cancelled / stuck: force it
                        proc.terminate()
                        proc.join(timeout=5)
                if _current["cancel"] is cancel:
                    _current["cancel"] = None
                if _current["proc"] is proc:
                    _current["proc"] = None
                try:
                    os.remove(path)                  # delete the temporary copy of the PDF
                except OSError:
                    pass
                loop.call_soon_threadsafe(events.put_nowait, None)

    threading.Thread(target=supervise, daemon=True).start()

    async def stream():
        try:
            while True:
                ev = await events.get()
                if ev is None:
                    break
                yield json.dumps(ev, ensure_ascii=False) + "\n"
        finally:
            cancel.set()        # browser closed / navigated away -> stop the worker

    return StreamingResponse(stream(), media_type="application/x-ndjson")
