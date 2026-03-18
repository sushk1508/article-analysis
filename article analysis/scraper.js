// ============================================================
// STEP 1: LIVEMINT TODAY'S ARTICLE LINK EXTRACTOR
// Paste in browser console on https://www.livemint.com/
// Requires: You are logged in with premium account
// Output: Downloads livemint_links_YYYY-MM-DD.json
// ============================================================

(function extractTodaysLinks() {
  const today = new Date();
  const todayStr = today.toISOString().slice(0, 10); // "2026-03-18"

  // Formats Livemint uses in URLs: /2026/03/18/ or /20260318
  const urlDatePatterns = [
    todayStr.replace(/-/g, '/'),   // 2026/03/18
    todayStr.replace(/-/g, ''),    // 20260318
    todayStr,                       // 2026-03-18
  ];

  const seen = new Set();
  const articles = [];

  const selectors = [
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
    'h1 a, h2 a, h3 a, h4 a',
    'figure a',
    '[class*="headline"] a',
    '[class*="story"] a',
    '[class*="article"] a',
    '[class*="card"] a',
    '[class*="listingNew"] a',
  ];

  document.querySelectorAll(selectors.join(', ')).forEach(a => {
    const href = a.href;
    const text = a.innerText?.trim();

    const isLivemint = href && href.includes('livemint.com');
    const hasPath = href?.split('livemint.com')[1]?.length > 2;
    const notJs = !href?.includes('javascript:');
    const notHome = !href?.endsWith('livemint.com/');
    const notMedia = !/\.(jpg|jpeg|png|gif|pdf|mp4|webp)(\?|$)/i.test(href);
    const notNav = !/\/(tag|topic|author|search|login|subscribe)\//i.test(href);

    if (isLivemint && hasPath && notJs && notHome && notMedia && notNav && !seen.has(href)) {
      seen.add(href);

      // Check if URL contains today's date (strong signal = today's article)
      const isToday = urlDatePatterns.some(p => href.includes(p));

      // Check meta/time tags near this anchor for published date
      const nearestTime = a.closest('article, [class*="card"], [class*="story"], li')
        ?.querySelector('time, [class*="date"], [class*="time"]')?.textContent?.trim() || '';

      articles.push({
        title: text || '(no title)',
        url: href,
        isToday,
        dateHint: nearestTime,
        section: href.match(/livemint\.com\/([^/]+)/)?.[1] || 'unknown',
        premium: (
          a.closest('[class*="premium"], [class*="lock"], [class*="pro"]') !== null ||
          !!a.querySelector('[class*="lock"], [class*="premium"]') ||
          !!document.querySelector(`a[href="${href}"] ~ [class*="lock"]`)
        ),
        extractedAt: today.toISOString(),
      });
    }
  });

  // Sort: today's articles first, then the rest
  articles.sort((a, b) => Number(b.isToday) - Number(a.isToday));

  const todayCount = articles.filter(a => a.isToday).length;
  console.log(`\n✅ Total links found: ${articles.length}`);
  console.log(`📅 Confirmed today (${todayStr}): ${todayCount}`);
  console.log(`❓ Unconfirmed date (may still be today): ${articles.length - todayCount}\n`);
  console.table(articles.slice(0, 20));

  // ── Download JSON ──
  const json = JSON.stringify({ extractedAt: today.toISOString(), date: todayStr, articles }, null, 2);
  const jsonBlob = new Blob([json], { type: 'application/json' });
  const jsonLink = document.createElement('a');
  jsonLink.href = URL.createObjectURL(jsonBlob);
  jsonLink.download = `livemint_links_${todayStr}.json`;
  jsonLink.click();
  URL.revokeObjectURL(jsonLink.href);

  // ── Download CSV ──
  const csvHeader = 'title,url,section,isToday,premium,dateHint,extractedAt\n';
  const csvRows = articles.map(a =>
    `"${a.title.replace(/"/g, '""')}","${a.url}","${a.section}","${a.isToday}","${a.premium}","${a.dateHint.replace(/"/g, '""')}","${a.extractedAt}"`
  ).join('\n');
  const csvBlob = new Blob([csvHeader + csvRows], { type: 'text/csv' });
  const csvLink = document.createElement('a');
  csvLink.href = URL.createObjectURL(csvBlob);
  csvLink.download = `livemint_links_${todayStr}.csv`;
  setTimeout(() => { csvLink.click(); URL.revokeObjectURL(csvLink.href); }, 500);

  copy(json);
  console.log('📋 JSON copied to clipboard + both files downloaded!');
  console.log('➡️  Now run: python pipeline.py --input livemint_links_' + todayStr + '.json');

  return articles;
})();