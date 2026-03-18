## Article Analysis (Render-ready)

This repo runs your Livemint **scraper → analyzer → digest website** as a small FastAPI app.

### Run locally

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python -m spacy download en_core_web_sm
python -m textblob.download_corpora
python -m nltk.downloader punkt stopwords punkt_tab
playwright install chromium

$env:LIVEMINT_COOKIE="paste-your-livemint-cookie-here"  # optional
uvicorn app:app --reload
```

Open `http://127.0.0.1:8000/`.

### Deploy to Render

- **Recommended**: connect this GitHub repo to Render, it will auto-detect `render.yaml`.
- Set env var **`LIVEMINT_COOKIE`** in Render if you want premium article access.

### What gets saved

- Digests are stored as JSON in `data/digests/` (e.g. `digest_2026-03-18.json`).

