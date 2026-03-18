"""
Livemint Finance Digest — LOCAL Analyzer (Zero API Keys)
=========================================================
Uses the same core approach as github.com/Oxlac/AI-News-Summariser:
  - newspaper3k  → article fetch + parse + built-in NLP summary
  - NLTK         → sentence tokenization, keyword extraction
  - TextBlob     → sentiment polarity
  - spaCy        → named entity recognition (companies, orgs, money)
  + Custom finance intelligence layer (keyword scoring, sector tagging,
    action flag detection, impact scoring) — all rule-based, 100% local.

No Claude API. No OpenAI. No cost. Runs fully offline after install.

Install:
    pip install newspaper3k nltk textblob spacy
    python -m nltk.downloader punkt stopwords
    python -m spacy download en_core_web_sm
    python -m textblob.download_corpora

Usage:
    python analyzer_local.py --input livemint_links_2026-03-18.json
    python analyzer_local.py --input livemint_links_2026-03-18.json --max 60 --today-only
"""

import argparse
import json
import re
import sys
import time
import logging
import os
import subprocess
import webbrowser
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Optional

# ── Lazy imports (check at runtime with helpful errors) ─────────────────────
def check_deps():
    missing = []
    for pkg, install in [
        ("newspaper", "newspaper3k"),
        ("nltk", "nltk"),
        ("textblob", "textblob"),
        ("spacy", "spacy"),
    ]:
        try:
            __import__(pkg)
        except ImportError:
            missing.append(install)
    if missing:
        print("\n❌ Missing dependencies. Run:\n")
        print(f"   pip install {' '.join(missing)}")
        if "nltk" in missing or "nltk" not in missing:
            print("   python -m nltk.downloader punkt stopwords")
        if "spacy" in missing or "spacy" not in missing:
            print("   python -m spacy download en_core_web_sm")
        print("   python -m textblob.download_corpora\n")
        sys.exit(1)

check_deps()

import nltk
import spacy
from newspaper import Article, Config
from textblob import TextBlob

# Download NLTK data silently if missing
for resource in ["punkt", "stopwords", "punkt_tab"]:
    try:
        nltk.data.find(f"tokenizers/{resource}")
    except LookupError:
        nltk.download(resource, quiet=True)

try:
    nlp = spacy.load("en_core_web_sm")
except OSError:
    print("❌ spaCy model missing. Run:  python -m spacy download en_core_web_sm")
    sys.exit(1)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════
# FINANCE INTELLIGENCE LAYER
# ═══════════════════════════════════════════════════════════════════════════

SECTOR_KEYWORDS = {
    "Banking & Finance":    ["bank", "nbfc", "rbi", "credit", "loan", "npa", "deposit", "lending", "microfinance", "fintech", "payment"],
    "Oil & Gas":            ["crude", "oil", "gas", "petrol", "petroleum", "opec", "brent", "refinery", "ongc", "ioc", "bpcl", "gail", "ril"],
    "IT & Technology":      ["it ", "software", "tech", "infosys", "tcs", "wipro", "hcl", "digital", "saas", "cloud", "ai ", "semiconductor"],
    "Pharma & Healthcare":  ["pharma", "drug", "medicine", "healthcare", "hospital", "fda", "dcgi", "generic", "biotech", "api "],
    "Auto & EV":            ["auto", "car", "vehicle", "ev ", "electric vehicle", "byd", "tata motors", "maruti", "ola electric", "battery"],
    "FMCG & Retail":        ["fmcg", "consumer", "retail", "fmcg", "hindustan unilever", "itc", "nestle", "dabur", "godrej", "marico"],
    "Infrastructure":       ["infrastructure", "roads", "highway", "capex", "nhia", "construction", "cement", "steel", "l&t"],
    "Real Estate":          ["real estate", "housing", "property", "realty", "reit", "dlf", "prestige", "lodha"],
    "Commodities":          ["gold", "silver", "copper", "metal", "commodity", "zinc", "aluminium", "coal", "iron ore"],
    "Aviation":             ["airline", "aviation", "indigo", "air india", "spicejet", "airport", "aircraft"],
    "Telecom":              ["telecom", "jio", "airtel", "vi ", "vodafone", "spectrum", "5g", "tower"],
    "Power & Energy":       ["power", "electricity", "solar", "renewable", "wind energy", "ntpc", "adani green", "tata power"],
    "IPO & Capital Markets":["ipo", "drhp", "listing", "sebi", "nse", "bse", "fii", "dii", "fpi", "sensex", "nifty", "equity market"],
    "Macro & Policy":       ["rbi", "gdp", "inflation", "cpi", "wpi", "fiscal", "budget", "policy", "fed", "fomc", "rate cut", "repo"],
    "Startups & VC":        ["startup", "funding", "venture capital", "series ", "unicorn", "valuation", "acquisition", "merger"],
}

ACTION_FLAG_RULES = {
    "earnings_beat":      ["beat estimates", "above estimates", "profit rises", "revenue up", "strong results", "q4 beat", "surpassed"],
    "earnings_miss":      ["miss estimates", "below estimates", "profit falls", "revenue down", "weak results", "disappoints"],
    "guidance_raised":    ["raises guidance", "raised outlook", "upgrades forecast", "higher guidance", "raises target"],
    "guidance_cut":       ["cuts guidance", "lowers outlook", "downgrades forecast", "reduces target", "warns on"],
    "acquisition":        ["acquires", "acquisition", "takeover", "buys stake", "merger", "buys majority", "deal signed"],
    "ipo_filing":         ["files drhp", "ipo filing", "plans ipo", "ipo bound", "listing plans", "files for ipo"],
    "regulatory_action":  ["sebi order", "rbi action", "fine imposed", "regulatory", "notice issued", "ban on", "penalty"],
    "management_change":  ["ceo resigns", "new ceo", "appoints", "steps down", "joins as", "quits", "new md"],
    "policy_change":      ["rate cut", "rate hike", "policy change", "new policy", "cabinet clears", "government approves"],
    "macro_data":         ["gdp data", "inflation data", "cpi data", "trade data", "iip data", "pmi", "fomc", "fed decision"],
    "debt_concern":       ["debt", "default", "npa", "insolvency", "nclt", "restructuring", "cash crunch", "credit risk"],
    "sector_catalyst":    ["sector boost", "industry growth", "sector tailwind", "positive for sector", "sector rally"],
    "result_due":         ["results due", "to announce results", "board meeting", "q4 results", "to report earnings"],
    "dividend":           ["dividend", "interim dividend", "buyback", "bonus shares", "special dividend"],
    "fundraise":          ["raises", "fundraise", "funding round", "qip", "rights issue", "fpo", "ncd"],
}

BEARISH_PHRASES = [
    "falls", "drops", "declines", "slumps", "tumbles", "plunges", "crash",
    "loss", "losses", "deficit", "debt", "npa", "default", "warning",
    "concern", "risk", "pressure", "weak", "miss", "cut", "lower", "below",
    "sell", "downgrade", "wipeout", "bearish", "correction", "volatile",
    "tension", "conflict", "war", "sanctions", "ban", "penalty", "fine",
]
BULLISH_PHRASES = [
    "rises", "gains", "surges", "rallies", "jumps", "soars", "record",
    "profit", "growth", "beat", "strong", "upgrade", "buy", "target raised",
    "expansion", "investment", "acquisition", "positive", "bullish", "outperform",
    "opportunity", "recovery", "rebound", "turnaround", "higher", "above",
]

HIGH_IMPACT_TRIGGERS = [
    "rbi", "sebi", "fed", "fomc", "budget", "sensex", "nifty", "fii", "fpi",
    "ipo", "earnings", "results", "merger", "acquisition", "policy", "rate",
    "crude", "rupee", "gdp", "inflation", "quarterly", "annual",
]

KNOWN_TICKERS = {
    "reliance": ("RELIANCE", "NSE"), "tata steel": ("TATASTEEL", "NSE"),
    "infosys": ("INFY", "NSE"), "tcs": ("TCS", "NSE"),
    "wipro": ("WIPRO", "NSE"), "hdfc bank": ("HDFCBANK", "NSE"),
    "icici bank": ("ICICIBANK", "NSE"), "sbi": ("SBIN", "NSE"),
    "axis bank": ("AXISBANK", "NSE"), "kotak": ("KOTAKBANK", "NSE"),
    "maruti": ("MARUTI", "NSE"), "bajaj": ("BAJFINANCE", "NSE"),
    "adani": ("ADANIENT", "NSE"), "zomato": ("ZOMATO", "NSE"),
    "eternal": ("ETERNAL", "NSE"), "ola electric": ("OLAELEC", "NSE"),
    "nazara": ("NAZARA", "NSE"), "vedanta": ("VEDL", "NSE"),
    "gail": ("GAIL", "NSE"), "ongc": ("ONGC", "NSE"),
    "ntpc": ("NTPC", "NSE"), "bhel": ("BHEL", "NSE"),
    "itc": ("ITC", "NSE"), "hul": ("HINDUNILVR", "NSE"),
    "sun pharma": ("SUNPHARMA", "NSE"), "dr reddy": ("DRREDDY", "NSE"),
    "cipla": ("CIPLA", "NSE"), "divi": ("DIVISLAB", "NSE"),
    "nvidia": ("NVDA", "NASDAQ"), "apple": ("AAPL", "NASDAQ"),
    "micron": ("MU", "NASDAQ"), "tesla": ("TSLA", "NASDAQ"),
    "byd": ("BYD", "HK"), "macy": ("M", "NYSE"),
}


# ═══════════════════════════════════════════════════════════════════════════
# CORE ANALYSIS FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════════

def is_article_url(url: str) -> bool:
    if not url:
        return False
    if not re.search(r"-\d{13,}\.html$", url):
        return False
    bad = [r"/premium\?", r"\?q=", r"/tag/", r"/topic/", r"/author/", r"/search", r"/login"]
    return not any(re.search(p, url) for p in bad)


def fetch_article(url: str, session_cookie: str = "") -> Optional[dict]:
    """Fetch article using newspaper3k (same as Oxlac/AI-News-Summariser)."""
    config = Config()
    config.browser_user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    config.request_timeout = 15
    config.fetch_images = False
    if session_cookie:
        config.headers = {
            "Cookie": session_cookie,
            "User-Agent": config.browser_user_agent,
            "Referer": "https://www.livemint.com/",
        }

    try:
        article = Article(url, config=config, language="en")
        article.download()
        article.parse()

        if not article.text or len(article.text.strip()) < 150:
            log.warning(f"  ↳ Thin content ({len(article.text or '')} chars), skipping")
            return None

        # newspaper3k built-in NLP: keyword extraction + summary
        article.nlp()

        return {
            "url": url,
            "title": article.title or "",
            "text": article.text.strip(),
            "authors": article.authors,
            "publish_date": article.publish_date.isoformat() if article.publish_date else None,
            "keywords": article.keywords,          # newspaper3k extracted keywords
            "newspaper_summary": article.summary,  # newspaper3k NLP summary
            "char_count": len(article.text),
        }
    except Exception as e:
        log.warning(f"  ↳ Fetch failed: {e}")
        return None


def extract_sentences(text: str, n: int = 5) -> list[str]:
    """Extract top N most informative sentences (finance-keyword weighted)."""
    try:
        sentences = nltk.sent_tokenize(text)
    except Exception:
        sentences = [s.strip() for s in text.split(".") if len(s.strip()) > 30]

    if not sentences:
        return []

    # Score each sentence by finance keyword density
    all_keywords = [kw for kws in SECTOR_KEYWORDS.values() for kw in kws]
    scored = []
    for sent in sentences:
        sl = sent.lower()
        score = sum(1 for kw in all_keywords if kw in sl)
        # Bonus for numbers/percentages (financial data)
        score += len(re.findall(r"\d+\.?\d*\s*(?:%|cr|crore|lakh|billion|million|rs\.?|₹)", sl))
        scored.append((score, sent))

    scored.sort(key=lambda x: -x[0])
    # Return top N, preserving original order
    top_sents = {s for _, s in scored[:n]}
    return [s for s in sentences if s in top_sents][:n]


def get_sentiment(text: str, title: str) -> tuple[str, str]:
    """TextBlob polarity + finance phrase override."""
    combined = f"{title} {text[:2000]}".lower()

    bull_score = sum(1 for p in BULLISH_PHRASES if p in combined)
    bear_score = sum(1 for p in BEARISH_PHRASES if p in combined)

    # TextBlob polarity as tiebreaker
    blob = TextBlob(text[:1500])
    
    polarity = blob.sentiment.polarity  # -1 to +1

    delta = bull_score - bear_score
    if delta >= 3 or (delta >= 1 and polarity > 0.1):
        sentiment = "bullish"
        reason = f"{bull_score} bullish signals vs {bear_score} bearish; polarity={polarity:.2f}"
    elif delta <= -3 or (delta <= -1 and polarity < -0.1):
        sentiment = "bearish"
        reason = f"{bear_score} bearish signals vs {bull_score} bullish; polarity={polarity:.2f}"
    elif abs(delta) <= 1 and abs(polarity) < 0.05:
        sentiment = "neutral"
        reason = f"Balanced signals (bull={bull_score}, bear={bear_score}); polarity={polarity:.2f}"
    else:
        sentiment = "mixed"
        reason = f"Mixed signals (bull={bull_score}, bear={bear_score}); polarity={polarity:.2f}"

    return sentiment, reason


def detect_sectors(text: str, title: str) -> list[str]:
    combined = f"{title} {text[:3000]}".lower()
    found = []
    for sector, keywords in SECTOR_KEYWORDS.items():
        hits = sum(1 for kw in keywords if kw in combined)
        if hits >= 1:
            found.append((hits, sector))
    found.sort(reverse=True)
    return [s for _, s in found[:3]]


def detect_action_flags(text: str, title: str) -> list[str]:
    combined = f"{title} {text[:3000]}".lower()
    flags = []
    for flag, phrases in ACTION_FLAG_RULES.items():
        if any(p in combined for p in phrases):
            flags.append(flag)
    return flags


def extract_companies(text: str, title: str) -> list[dict]:
    """Use spaCy NER to find ORG entities, then match to known tickers."""
    combined = f"{title}. {text[:3000]}"
    doc = nlp(combined)

    orgs = list({ent.text.strip() for ent in doc.ents if ent.label_ == "ORG" and len(ent.text.strip()) > 2})
    orgs = orgs[:8]  # cap

    result = []
    seen = set()
    combined_lower = combined.lower()

    # First: match known tickers
    for name, (ticker, exchange) in KNOWN_TICKERS.items():
        if name in combined_lower and ticker not in seen:
            seen.add(ticker)
            result.append({"name": name.title(), "ticker": ticker, "exchange": exchange})

    # Then: add spaCy ORGs not already matched
    for org in orgs:
        org_lower = org.lower()
        if not any(org_lower in k or k in org_lower for k in KNOWN_TICKERS):
            if org not in seen:
                seen.add(org)
                result.append({"name": org, "ticker": "", "exchange": ""})

    return result[:6]


def score_market_impact(text: str, title: str, sectors: list, flags: list) -> tuple[str, str]:
    combined = f"{title} {text[:2000]}".lower()
    score = 0
    reasons = []

    # High-impact triggers
    hits = [t for t in HIGH_IMPACT_TRIGGERS if t in combined]
    score += len(hits)
    if hits:
        reasons.append(f"key triggers: {', '.join(hits[:3])}")

    # More action flags = higher impact
    score += len(flags)
    if flags:
        reasons.append(f"{len(flags)} action flags")

    # Numbers/crore/billion = market-moving data
    data_points = re.findall(r"₹?\d+[\.,]?\d*\s*(?:crore|lakh|billion|million|%|\brs\b)", combined)
    score += min(len(data_points), 3)
    if data_points:
        reasons.append(f"{len(data_points)} financial data points")

    if score >= 6:
        return "high", "; ".join(reasons)
    elif score >= 3:
        return "medium", "; ".join(reasons) if reasons else "moderate signals"
    else:
        return "low", "limited market-moving signals"


def compute_relevance_score(text: str, title: str, sectors: list, flags: list, companies: list) -> int:
    combined = f"{title} {text[:2000]}".lower()
    score = 0
    score += min(len(sectors) * 2, 4)
    score += min(len(flags), 3)
    score += min(len([c for c in companies if c.get("ticker")]), 2)
    # Finance density
    finance_words = sum(1 for kw in [kw for kws in SECTOR_KEYWORDS.values() for kw in kws] if kw in combined)
    score += min(finance_words // 3, 3)
    return min(score, 10)


def build_summary(newspaper_summary: str, key_sentences: list, title: str) -> str:
    """Combine newspaper3k summary with our top finance sentences."""
    if newspaper_summary and len(newspaper_summary) > 100:
        base = newspaper_summary.strip()
    elif key_sentences:
        base = " ".join(key_sentences[:3])
    else:
        base = title

    # Clean up
    base = re.sub(r"\s+", " ", base).strip()
    if len(base) > 600:
        base = base[:600].rsplit(" ", 1)[0] + "..."
    return base


def rewrite_headline(title: str, companies: list, flags: list, sentiment: str) -> str:
    """Generate a crisp analyst-style headline."""
    if not title:
        return ""
    # Strip Livemint boilerplate
    cleaned = re.sub(r"\s*[-–|]\s*(livemint|mint|bloomberg|reuters).*$", "", title, flags=re.IGNORECASE).strip()
    # Truncate to ~80 chars
    if len(cleaned) > 80:
        cleaned = cleaned[:77] + "..."
    return cleaned


def is_finance_relevant(text: str, title: str, section: str) -> tuple[bool, int]:
    finance_sections = {
        "markets", "companies", "economy", "industry", "money",
        "mutual-fund", "ipo", "banking", "finance", "stock-market",
        "budget", "market", "commodities", "global",
    }
    if section in finance_sections:
        return True, 7

    combined = f"{title} {text[:1500]}".lower()
    all_kws = [kw for kws in SECTOR_KEYWORDS.values() for kw in kws]
    hits = sum(1 for kw in all_kws if kw in combined)
    return (hits >= 2, min(hits * 2, 10))


# ═══════════════════════════════════════════════════════════════════════════
# MAIN ANALYZE FUNCTION
# ═══════════════════════════════════════════════════════════════════════════

def analyze_article_local(article_data: dict, section: str = "") -> dict:
    """Full local analysis — no API calls."""
    title = article_data.get("title", "")
    text = article_data.get("text", "")
    newspaper_summary = article_data.get("newspaper_summary", "")
    newspaper_keywords = article_data.get("keywords", [])

    relevant, rel_score = is_finance_relevant(text, title, section)

    sectors = detect_sectors(text, title)
    flags = detect_action_flags(text, title)
    companies = extract_companies(text, title)
    sentiment, sent_reason = get_sentiment(text, title)
    impact, impact_reason = score_market_impact(text, title, sectors, flags)
    key_sentences = extract_sentences(text, n=4)
    summary = build_summary(newspaper_summary, key_sentences, title)
    headline = rewrite_headline(title, companies, flags, sentiment)
    relevance_score = compute_relevance_score(text, title, sectors, flags, companies)

    # Key facts: combine newspaper keywords + extracted numbers
    numbers = re.findall(r"(?:₹|rs\.?\s*)?\d+[\.,]?\d*\s*(?:crore|lakh|billion|million|%|bps)[^.]*\.", text[:3000], re.IGNORECASE)
    key_facts = list(dict.fromkeys(numbers[:3] + key_sentences[:2]))[:5]
    key_facts = [f.strip() for f in key_facts if len(f.strip()) > 15]

    # Tags: newspaper keywords + top sector keywords
    tags = list(dict.fromkeys(newspaper_keywords[:4] + sectors[:2]))[:6]

    return {
        "is_finance_relevant": relevant,
        "relevance_score": relevance_score,
        "headline_rewrite": headline,
        "summary": summary,
        "key_facts": key_facts,
        "companies_mentioned": companies,
        "sectors": sectors,
        "sentiment": sentiment,
        "sentiment_reasoning": sent_reason,
        "market_impact": impact,
        "market_impact_reasoning": impact_reason,
        "action_flags": flags,
        "tags": tags,
        "_analyzer": "local_nlp",
    }


# ═══════════════════════════════════════════════════════════════════════════
# HTML REPORT (same design as pipeline.py)
# ═══════════════════════════════════════════════════════════════════════════

def generate_html_report(digest: list, date_str: str, output_path: str):
    def sc(s): return {"bullish":"#16a34a","bearish":"#dc2626","neutral":"#6b7280","mixed":"#d97706"}.get(s,"#6b7280")
    def badge(i):
        c = {"high":"#fef2f2|#dc2626","medium":"#fffbeb|#d97706","low":"#f0fdf4|#16a34a"}.get(i,"#f3f4f6|#6b7280")
        bg,fg = c.split("|")
        return f'<span style="background:{bg};color:{fg};padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600;text-transform:uppercase">{i}</span>'

    cards = ""
    for item in digest:
        a = item.get("analysis", {})
        comp_html = "".join(
            f'<span style="background:#eff6ff;color:#1d4ed8;padding:2px 8px;border-radius:4px;font-size:11px;margin-right:4px">'
            f'{c["name"]}{" (" + c["ticker"] + ")" if c.get("ticker") else ""}</span>'
            for c in a.get("companies_mentioned", [])[:4]
        )
        tag_html = " ".join(f'<span style="background:#f3f4f6;color:#374151;padding:2px 6px;border-radius:4px;font-size:11px">{t}</span>' for t in a.get("tags",[])[:5])
        flag_html = " ".join(f'<span style="background:#fef3c7;color:#92400e;padding:2px 6px;border-radius:4px;font-size:11px;font-weight:600">{f.replace("_"," ")}</span>' for f in a.get("action_flags",[]))
        facts_html = "".join(f"<li style='margin:4px 0;font-size:13px;color:#374151'>{f}</li>" for f in a.get("key_facts",[]))

        cards += f"""
        <div style="background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:20px;margin-bottom:16px;border-left:4px solid {sc(a.get('sentiment','neutral'))}">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px">
            <div style="flex:1">
              <a href="{item['url']}" target="_blank" style="color:#111827;text-decoration:none;font-size:15px;font-weight:600;line-height:1.4">{a.get('headline_rewrite') or item.get('title','')}</a>
              <div style="font-size:11px;color:#9ca3af;margin-top:4px">{item.get('section','').upper()} · {(item.get('publish_date') or item.get('extractedAt',''))[:10]}</div>
              <div style="width:{a.get('relevance_score',0)*10}%;height:3px;background:#3b82f6;border-radius:2px;margin-top:4px"></div>
            </div>
            <div style="display:flex;flex-direction:column;gap:4px;align-items:flex-end;min-width:80px">
              {badge(a.get('market_impact','low'))}
              <span style="font-size:12px;color:{sc(a.get('sentiment','neutral'))};font-weight:600">{a.get('sentiment','').upper()}</span>
            </div>
          </div>
          <p style="margin:12px 0 8px;font-size:13px;color:#374151;line-height:1.6">{a.get('summary','')}</p>
          {"<ul style='margin:8px 0;padding-left:18px'>" + facts_html + "</ul>" if facts_html else ""}
          <div style="margin-top:10px;display:flex;flex-wrap:wrap;gap:6px">{comp_html}{flag_html}{tag_html}</div>
          <div style="margin-top:8px;font-size:11px;color:#9ca3af">{a.get('sentiment_reasoning','')} · {a.get('market_impact_reasoning','')}</div>
        </div>"""

    total = len(digest)
    bullish = sum(1 for d in digest if d.get("analysis",{}).get("sentiment")=="bullish")
    bearish = sum(1 for d in digest if d.get("analysis",{}).get("sentiment")=="bearish")
    high_impact = sum(1 for d in digest if d.get("analysis",{}).get("market_impact")=="high")

    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Livemint Finance Digest (Local) — {date_str}</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#f9fafb;color:#111827}}
.header{{background:#0f172a;color:white;padding:24px 40px}}
.header h1{{font-size:22px;font-weight:600}}
.header p{{font-size:13px;color:#94a3b8;margin-top:4px}}
.badge{{display:inline-block;background:#1e293b;color:#94a3b8;font-size:11px;padding:2px 8px;border-radius:4px;margin-left:8px}}
.stats{{display:flex;gap:16px;padding:20px 40px;background:white;border-bottom:1px solid #e5e7eb;flex-wrap:wrap}}
.stat{{background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:12px 20px;text-align:center}}
.stat-val{{font-size:24px;font-weight:700;color:#0f172a}}
.stat-lbl{{font-size:11px;color:#64748b;margin-top:2px}}
.content{{max-width:860px;margin:0 auto;padding:24px 20px}}
.section-title{{font-size:13px;font-weight:600;color:#6b7280;text-transform:uppercase;letter-spacing:.05em;margin:24px 0 12px}}
</style></head><body>
<div class="header">
  <h1>📊 Livemint Finance Digest <span class="badge">LOCAL · NO API</span></h1>
  <p>{date_str} · {total} articles · {high_impact} high-impact · Powered by Newspaper3k + NLTK + spaCy + TextBlob</p>
</div>
<div class="stats">
  <div class="stat"><div class="stat-val">{total}</div><div class="stat-lbl">Articles</div></div>
  <div class="stat"><div class="stat-val" style="color:#16a34a">{bullish}</div><div class="stat-lbl">Bullish</div></div>
  <div class="stat"><div class="stat-val" style="color:#dc2626">{bearish}</div><div class="stat-lbl">Bearish</div></div>
  <div class="stat"><div class="stat-val" style="color:#d97706">{high_impact}</div><div class="stat-lbl">High Impact</div></div>
</div>
<div class="content"><div class="section-title">Today's Finance Intelligence</div>{cards}</div>
</body></html>"""

    Path(output_path).write_text(html, encoding="utf-8")
    log.info(f"HTML report saved: {output_path}")


# ═══════════════════════════════════════════════════════════════════════════
# MAIN PIPELINE
# ═══════════════════════════════════════════════════════════════════════════

def run_pipeline(input_file: str, session_cookie: str = "", today_only: bool = False,
                 max_articles: int = 10, output_dir: str = "output", delay: float = 0.5,
                 open_report: bool = False, browser: str = "brave", brave_path: str = ""):

    input_data = json.loads(Path(input_file).read_text(encoding="utf-8"))
    digest_payload = build_digest_payload(
        input_data=input_data,
        session_cookie=session_cookie,
        today_only=today_only,
        max_articles=max_articles,
        delay=delay,
    )
    date_str = digest_payload["date"]

    Path(output_dir).mkdir(exist_ok=True)
    json_out = f"{output_dir}/local_digest_{date_str}.json"
    html_out = f"{output_dir}/local_digest_{date_str}.html"

    Path(json_out).write_text(
        json.dumps(digest_payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    generate_html_report(digest_payload["articles"], date_str, html_out)

    log.info(f"\n{'='*50}")
    log.info(f"✅ Done! {len(digest_payload['articles'])} articles analyzed  (0 API calls, $0 cost)")
    log.info(f"📄 JSON : {json_out}")
    log.info(f"🌐 HTML : {html_out}")
    log.info(f"❌ Failed fetches: {digest_payload.get('failed', 0)}")

    if open_report:
        _open_html_report(html_out, browser=browser, brave_path=brave_path)


def _open_html_report(html_path: str, browser: str = "brave", brave_path: str = ""):
    p = Path(html_path).resolve()
    if not p.exists():
        return

    file_url = p.as_uri()

    if browser.lower() != "brave":
        webbrowser.open(file_url)
        return

    candidates = []
    if brave_path:
        candidates.append(brave_path)
    candidates.extend(
        [
            r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
            r"C:\Program Files (x86)\BraveSoftware\Brave-Browser\Application\brave.exe",
            "brave",
        ]
    )

    for exe in candidates:
        try:
            if exe.lower().endswith(".exe") and not Path(exe).exists():
                continue
            subprocess.Popen([exe, file_url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except Exception:
            continue

    # Fallback to default browser
    webbrowser.open(file_url)


def build_digest_payload(
    input_data: dict | list,
    session_cookie: str = "",
    today_only: bool = False,
    max_articles: int = 60,
    delay: float = 0.5,
    progress_cb=None,
) -> dict:
    """
    Core pipeline that returns a digest payload (useful for web apps).
    Accepts either:
      - dict with {"date": "...", "articles": [...]}
      - raw list of article metadata objects
    """
    articles_meta = input_data.get("articles", input_data) if isinstance(input_data, dict) else input_data
    date_str = input_data.get("date", datetime.now().strftime("%Y-%m-%d")) if isinstance(input_data, dict) else datetime.now().strftime("%Y-%m-%d")

    log.info(f"Loaded {len(articles_meta)} links")

    articles_meta = [a for a in articles_meta if is_article_url(a.get("url", ""))]
    log.info(f"After URL filter: {len(articles_meta)} real articles")

    if today_only:
        articles_meta = [a for a in articles_meta if a.get("isToday", False)]
        log.info(f"After today-only filter: {len(articles_meta)}")

    articles_meta = articles_meta[:max_articles]
    log.info(f"Processing {len(articles_meta)} articles (local NLP, no API)\n")

    digest = []
    failed = 0

    total = len(articles_meta)
    for i, meta in enumerate(articles_meta, 1):
        url = meta.get("url", "")
        section = meta.get("section", "")
        log.info(f"[{i}/{len(articles_meta)}] {url[:80]}")
        if progress_cb:
            try:
                progress_cb(
                    {
                        "phase": "analyzing",
                        "current": i,
                        "total": total,
                        "url": url,
                        "section": section,
                    }
                )
            except Exception:
                pass

        article_data = fetch_article(url, session_cookie)
        if not article_data:
            failed += 1
            continue

        analysis = analyze_article_local(article_data, section)

        if not analysis["is_finance_relevant"] and analysis["relevance_score"] < 2:
            log.info("  ↳ Skipped (not finance relevant)")
            continue

        digest.append(
            {
                "url": url,
                "title": article_data["title"],
                "section": section,
                "publish_date": article_data.get("publish_date"),
                "extractedAt": meta.get("extractedAt", ""),
                "analysis": analysis,
            }
        )
        log.info(
            f"  ↳ ✓ {analysis['sentiment'].upper()} | {analysis['market_impact']} impact | score={analysis['relevance_score']} | flags={analysis['action_flags']}"
        )
        time.sleep(delay)

    digest.sort(key=lambda x: x.get("analysis", {}).get("relevance_score", 0), reverse=True)

    return {
        "date": date_str,
        "generated_at": datetime.now().isoformat(),
        "analyzer": "local_nlp_no_api",
        "total_analyzed": len(digest),
        "failed": failed,
        "articles": digest,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Livemint Local Finance Digest (no API)")
    parser.add_argument("--input", required=True, help="Path to livemint_links_YYYY-MM-DD.json")
    parser.add_argument("--cookie", default="", help="Livemint session cookie (for premium articles)")
    parser.add_argument("--today-only", action="store_true")
    parser.add_argument("--max", type=int, default=10)
    parser.add_argument("--output-dir", default="output")
    parser.add_argument("--delay", type=float, default=0.5)
    parser.add_argument("--open", action="store_true", help="Open generated HTML report when done")
    parser.add_argument("--browser", default="brave", help="Browser to open report (brave|default)")
    parser.add_argument("--brave-path", default="", help="Optional full path to brave.exe")
    args = parser.parse_args()

    run_pipeline(
        args.input,
        args.cookie,
        args.today_only,
        args.max,
        args.output_dir,
        args.delay,
        args.open,
        args.browser,
        args.brave_path,
    )