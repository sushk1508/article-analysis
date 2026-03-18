"""
Livemint Link Scraper (STATIC / CLI)
===================================
Downloads today's Livemint article links into:
  livemint_links_YYYY-MM-DD.json

This replaces the browser-console `scraper.js` step.

Usage:
  python scraper.py
  python scraper.py --max 200
  python scraper.py --out livemint_links_2026-03-18.json
  python scraper.py --cookie "livemint_session_cookie_here"

Notes:
  - If you have a premium account, passing the cookie can help the site return
    richer content in HTML, but this script mainly extracts links.
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup


DEFAULT_URL = "https://www.livemint.com/"


def _today_patterns(date_str: str) -> list[str]:
    # Livemint sometimes uses /YYYY/MM/DD/ or /YYYYMMDD or /YYYY-MM-DD
    return [
        date_str.replace("-", "/"),
        date_str.replace("-", ""),
        date_str,
    ]


def _normalize_url(href: str) -> str:
    href = (href or "").strip()
    if not href:
        return ""
    if href.startswith("//"):
        return "https:" + href
    if href.startswith("/"):
        return "https://www.livemint.com" + href
    return href


def _is_good_link(url: str) -> bool:
    if not url or "livemint.com" not in url:
        return False
    if url.endswith("livemint.com/"):
        return False
    if "javascript:" in url:
        return False
    if re.search(r"\.(jpg|jpeg|png|gif|pdf|mp4|webp)(\?|$)", url, re.I):
        return False
    if re.search(r"/(tag|topic|author|search|login|subscribe)/", url, re.I):
        return False
    return True


def scrape_links(url: str = DEFAULT_URL, cookie: str = "", max_links: int = 250) -> dict[str, Any]:
    now = datetime.utcnow()
    date_str = now.strftime("%Y-%m-%d")
    patterns = _today_patterns(date_str)

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.livemint.com/",
    }
    if cookie:
        headers["Cookie"] = cookie

    resp = requests.get(url, headers=headers, timeout=30)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "lxml")

    seen: set[str] = set()
    articles: list[dict[str, Any]] = []

    for a in soup.find_all("a"):
        href = _normalize_url(a.get("href", ""))
        if not _is_good_link(href):
            continue
        if href in seen:
            continue
        seen.add(href)

        title = (a.get_text(" ", strip=True) or "(no title)").strip()
        section = "unknown"
        m = re.search(r"livemint\.com/([^/]+)/", href)
        if m:
            section = m.group(1)

        is_today = any(p in href for p in patterns)
        articles.append(
            {
                "title": title,
                "url": href,
                "isToday": is_today,
                "dateHint": "",
                "section": section,
                "premium": False,
                "extractedAt": now.isoformat() + "Z",
            }
        )
        if len(articles) >= max_links:
            break

    # Sort: today's articles first
    articles.sort(key=lambda x: int(bool(x.get("isToday"))), reverse=True)

    return {"extractedAt": now.isoformat() + "Z", "date": date_str, "articles": articles}


def main():
    parser = argparse.ArgumentParser(description="Scrape Livemint homepage links into a JSON file")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--max", type=int, default=250, dest="max_links")
    parser.add_argument("--cookie", default="", help="Optional Livemint session cookie")
    parser.add_argument("--out", default="", help="Output JSON path (default: livemint_links_YYYY-MM-DD.json)")
    args = parser.parse_args()

    payload = scrape_links(url=args.url, cookie=args.cookie, max_links=args.max_links)
    date_str = payload["date"]
    out_path = Path(args.out) if args.out else Path(f"livemint_links_{date_str}.json")
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    today_count = sum(1 for a in payload["articles"] if a.get("isToday"))
    print(f"✅ Saved: {out_path}")
    print(f"🔗 Total links: {len(payload['articles'])}")
    print(f"📅 Today ({date_str}): {today_count}")


if __name__ == "__main__":
    main()

