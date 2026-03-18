from __future__ import annotations

from datetime import datetime
from typing import Any

from playwright.sync_api import sync_playwright


SELECTORS = [
    'a[href*="/markets/"]',
    'a[href*="/companies/"]',
    'a[href*="/economy/"]',
    'a[href*="/industry/"]',
    'a[href*="/money/"]',
    'a[href*="/news/"]',
    'a[href*="/politics/"]',
    'a[href*="/technology/"]',
    'a[href*="/science/"]',
    'a[href*="/mutual-fund/"]',
    'a[href*="/budget/"]',
    'a[href*="/insurance/"]',
    'a[href*="/ipo/"]',
    'a[href*="/banking/"]',
    'a[href*="/finance/"]',
    'a[href*="/stock-market/"]',
    "h1 a, h2 a, h3 a, h4 a",
    "figure a",
    '[class*="headline"] a',
    '[class*="story"] a',
    '[class*="article"] a',
    '[class*="card"] a',
    '[class*="listingNew"] a',
]


def scrape_livemint_homepage(cookie: str = "", url: str = "https://www.livemint.com/") -> dict[str, Any]:
    """
    Server-side version of your browser-console scraper.
    Returns: {"extractedAt": "...", "date": "YYYY-MM-DD", "articles": [...]}
    """
    now = datetime.utcnow()
    today_str = now.strftime("%Y-%m-%d")
    url_date_patterns = [
        today_str.replace("-", "/"),  # 2026/03/18
        today_str.replace("-", ""),  # 20260318
        today_str,  # 2026-03-18
    ]

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            extra_http_headers={"Cookie": cookie} if cookie else None,
        )
        page = context.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(1500)

        js = """
        (selectors) => {
          const seen = new Set();
          const articles = [];
          document.querySelectorAll(selectors.join(', ')).forEach(a => {
            const href = a.href;
            const text = a.innerText?.trim();
            const isLivemint = href && href.includes('livemint.com');
            const hasPath = href?.split('livemint.com')[1]?.length > 2;
            const notJs = !href?.includes('javascript:');
            const notHome = !href?.endsWith('livemint.com/');
            const notMedia = !/\\.(jpg|jpeg|png|gif|pdf|mp4|webp)(\\?|$)/i.test(href);
            const notNav = !/\\/(tag|topic|author|search|login|subscribe)\\//i.test(href);
            if (isLivemint && hasPath && notJs && notHome && notMedia && notNav && !seen.has(href)) {
              seen.add(href);
              const nearestTime = a.closest('article, [class*="card"], [class*="story"], li')
                ?.querySelector('time, [class*="date"], [class*="time"]')?.textContent?.trim() || '';
              articles.push({
                title: text || '(no title)',
                url: href,
                dateHint: nearestTime,
                section: href.match(/livemint\\.com\\/([^/]+)/)?.[1] || 'unknown',
              });
            }
          });
          return articles;
        }
        """
        raw_articles: list[dict[str, Any]] = page.evaluate(js, SELECTORS)

        context.close()
        browser.close()

    # decorate with isToday + extractedAt
    extracted_at = datetime.utcnow().isoformat() + "Z"
    articles = []
    seen = set()
    for a in raw_articles:
        href = (a.get("url") or "").strip()
        if not href or href in seen:
            continue
        seen.add(href)
        is_today = any(p in href for p in url_date_patterns)
        articles.append(
            {
                "title": a.get("title") or "(no title)",
                "url": href,
                "isToday": is_today,
                "dateHint": a.get("dateHint") or "",
                "section": a.get("section") or "unknown",
                "premium": False,
                "extractedAt": extracted_at,
            }
        )

    # today's first
    articles.sort(key=lambda x: int(bool(x.get("isToday"))), reverse=True)
    return {"extractedAt": extracted_at, "date": today_str, "articles": articles}

