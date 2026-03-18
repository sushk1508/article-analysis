## Livemint Article Analysis (Static / CLI)

Two-step workflow:

1) **Scrape links** (creates `livemint_links_YYYY-MM-DD.json`)
2) **Analyze links** using your existing `analyzer_local.py`

### Setup (one time)

```powershell
cd "C:\Users\DELL\pythonfiles"
pip install -r requirements.txt

python -m nltk.downloader punkt stopwords punkt_tab
python -m spacy download en_core_web_sm
python -m textblob.download_corpora
```

If you get a permissions error installing packages, use:

```powershell
pip install --user -r requirements.txt
```

### Step 1: Scrape links

```powershell
cd "C:\Users\DELL\pythonfiles\article analysis"
python scraper.py
```

Optional (premium / logged-in):

```powershell
python scraper.py --cookie "paste-your-livemint-cookie-here"
```

### Step 2: Analyze

```powershell
python analyzer_local.py --input "livemint_links_YYYY-MM-DD.json"
```

Open the HTML automatically in Brave:

```powershell
python analyzer_local.py --input "livemint_links_YYYY-MM-DD.json" --open
```

Outputs:
- `output/local_digest_YYYY-MM-DD.json`
- `output/local_digest_YYYY-MM-DD.html`

