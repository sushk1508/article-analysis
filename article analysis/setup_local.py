"""
One-time setup script for the local analyzer.
Run this once before using analyzer_local.py

Usage:
    python setup_local.py
"""

import subprocess
import sys

def run(cmd):
    print(f"\n>>> {cmd}")
    result = subprocess.run(cmd, shell=True)
    if result.returncode != 0:
        print(f"⚠️  Command failed (may be okay if already installed): {cmd}")

print("="*55)
print("  Livemint Local Analyzer — One-Time Setup")
print("="*55)

# 1. pip packages
run(f"{sys.executable} -m pip install newspaper3k nltk textblob spacy lxml lxml_html_clean Pillow")

# 2. NLTK data
print("\n>>> Downloading NLTK data...")
import nltk
for pkg in ["punkt", "stopwords", "punkt_tab"]:
    nltk.download(pkg, quiet=False)

# 3. spaCy model
run(f"{sys.executable} -m spacy download en_core_web_sm")

# 4. TextBlob corpora
run(f"{sys.executable} -m textblob.download_corpora")

print("\n" + "="*55)
print("✅ Setup complete!")
print("\nNow run:")
print('  python analyzer_local.py --input "your_livemint_links.json"')
print("="*55)