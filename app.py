import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from article_analysis.scrape_livemint import scrape_livemint_homepage
from article_analysis.storage import (
    DIGEST_DIR,
    get_latest_digest_path,
    list_digests,
    load_digest,
    save_digest,
)
from article_analysis.analyzer import build_digest_from_links


app = FastAPI(title="Article Analysis")

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


_job_lock = threading.Lock()
_job_state: dict[str, Any] = {
    "running": False,
    "started_at": None,
    "finished_at": None,
    "error": None,
    "phase": "idle",
    "current": 0,
    "total": 0,
    "url": None,
}


def _run_job(max_articles: int, today_only: bool, delay: float):
    with _job_lock:
        _job_state["running"] = True
        _job_state["started_at"] = datetime.now().isoformat()
        _job_state["finished_at"] = None
        _job_state["error"] = None
        _job_state["phase"] = "starting"
        _job_state["current"] = 0
        _job_state["total"] = 0
        _job_state["url"] = None

    try:
        cookie = os.getenv("LIVEMINT_COOKIE", "")
        with _job_lock:
            _job_state["phase"] = "scraping"
        links_payload = scrape_livemint_homepage(cookie=cookie)

        def on_progress(p: dict[str, Any]):
            with _job_lock:
                _job_state["phase"] = p.get("phase") or _job_state["phase"]
                _job_state["current"] = int(p.get("current") or 0)
                _job_state["total"] = int(p.get("total") or 0)
                _job_state["url"] = p.get("url")

        digest_payload = build_digest_from_links(
            links_payload=links_payload,
            cookie=cookie,
            today_only=today_only,
            max_articles=max_articles,
            delay=delay,
            progress_cb=on_progress,
        )
        with _job_lock:
            _job_state["phase"] = "saving"
        save_digest(digest_payload)
    except Exception as e:
        with _job_lock:
            _job_state["error"] = str(e)
    finally:
        with _job_lock:
            _job_state["running"] = False
            _job_state["finished_at"] = datetime.now().isoformat()
            _job_state["phase"] = "idle"


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    latest_path = get_latest_digest_path()
    latest = load_digest(latest_path) if latest_path else None
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "latest": latest,
            "digests": list_digests(limit=30),
            "job": dict(_job_state),
        },
    )


@app.get("/digest/{date}", response_class=HTMLResponse)
def view_digest(date: str, request: Request):
    path = DIGEST_DIR / f"digest_{date}.json"
    digest = load_digest(path)
    if not digest:
        return RedirectResponse("/", status_code=302)
    return templates.TemplateResponse("digest.html", {"request": request, "digest": digest})


@app.post("/run")
def run_now(
    max_articles: int = Form(25),
    today_only: bool = Form(False),
    delay: float = Form(0.35),
):
    with _job_lock:
        if _job_state.get("running"):
            return RedirectResponse("/", status_code=303)

    t = threading.Thread(target=_run_job, args=(max_articles, today_only, delay), daemon=True)
    t.start()
    # Give the thread a moment to flip state for UI.
    time.sleep(0.05)
    return RedirectResponse("/", status_code=303)


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/status")
def status():
    with _job_lock:
        return dict(_job_state)

