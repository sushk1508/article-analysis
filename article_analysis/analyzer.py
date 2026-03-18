from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any


def _load_local_analyzer_module():
    """
    Your original analyzer lives in a folder with a space (`article analysis/`),
    which isn't importable as a normal Python package. We load it by file path.
    """
    repo_root = Path(__file__).resolve().parents[1]
    analyzer_path = repo_root / "article analysis" / "analyzer_local.py"
    if not analyzer_path.exists():
        raise FileNotFoundError(f"Missing analyzer at: {analyzer_path}")

    spec = importlib.util.spec_from_file_location("analyzer_local", str(analyzer_path))
    if not spec or not spec.loader:
        raise RuntimeError("Failed to load analyzer_local module spec")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_ANALYZER = None


def build_digest_from_links(
    links_payload: dict[str, Any],
    cookie: str = "",
    today_only: bool = False,
    max_articles: int = 25,
    delay: float = 0.35,
    progress_cb=None,
) -> dict[str, Any]:
    """
    links_payload shape:
      {"date": "YYYY-MM-DD", "extractedAt": "...", "articles": [{title,url,section,isToday,...}, ...]}
    """
    global _ANALYZER
    if _ANALYZER is None:
        _ANALYZER = _load_local_analyzer_module()

    # analyzer_local.build_digest_payload returns {"date", "generated_at", "articles", ...}
    return _ANALYZER.build_digest_payload(
        input_data=links_payload,
        session_cookie=cookie,
        today_only=today_only,
        max_articles=max_articles,
        delay=delay,
        progress_cb=progress_cb,
    )

