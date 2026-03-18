from __future__ import annotations

import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
DIGEST_DIR = REPO_ROOT / "data" / "digests"
DIGEST_DIR.mkdir(parents=True, exist_ok=True)


def _digest_path_for_date(date_str: str) -> Path:
    return DIGEST_DIR / f"digest_{date_str}.json"


def save_digest(payload: dict[str, Any]) -> Path:
    date_str = payload.get("date") or "unknown"
    path = _digest_path_for_date(date_str)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def load_digest(path: Path | None) -> dict[str, Any] | None:
    if not path or not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def get_latest_digest_path() -> Path | None:
    paths = sorted(DIGEST_DIR.glob("digest_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    return paths[0] if paths else None


def list_digests(limit: int = 30) -> list[dict[str, Any]]:
    paths = sorted(DIGEST_DIR.glob("digest_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
    out: list[dict[str, Any]] = []
    for p in paths:
        try:
            payload = json.loads(p.read_text(encoding="utf-8"))
            out.append(
                {
                    "date": payload.get("date") or p.stem.replace("digest_", ""),
                    "total_analyzed": payload.get("total_analyzed", 0),
                    "failed": payload.get("failed", 0),
                    "path": p.name,
                    "generated_at": payload.get("generated_at"),
                }
            )
        except Exception:
            continue
    return out

