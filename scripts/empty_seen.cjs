// With an empty log, is every word of the "files come in through Box" note really on the screen, not under the box front?
//   BASE_URL=http://127.0.0.1:8080 node scripts/empty_seen.cjs
const { chromium } = require(process.env.PLAYWRIGHT || 'playwright');
const BASE = (process.env.BASE_URL || 'http://127.0.0.1:8080').replace(/\/$/, '');
(async () => {
  const browser = await chromium.launch({ channel: 'chrome' });
  let bad = 0;
  for (const [w, h] of [[390, 844], [390, 667], [1280, 800]]) {
    const page = await browser.newPage({ viewport: { width: w, height: h }, isMobile: w < 500, hasTouch: w < 500 });
    await page.route('**/api/jobs', r => r.fulfill({ contentType: 'application/json', body: '{"jobs": []}' }));
    await page.goto(BASE + '/', { waitUntil: 'networkidle' });
    await page.waitForTimeout(800);
    const saw = await page.evaluate(() => {
      const note = document.querySelector('.empty'), text = note && note.firstChild, covered = [];
      if (!text) return { words: 0, covered: ['no note'] };
      const re = /\S+/g;
      let m, words = 0;
      while ((m = re.exec(text.textContent))) {
        words++;
        const range = document.createRange();
        range.setStart(text, m.index);
        range.setEnd(text, m.index + m[0].length);
        for (const c of range.getClientRects()) for (const x of [c.left + 1, c.right - 1]) for (const y of [c.top + 1, c.bottom - 1])
          if (document.elementFromPoint(x, y) !== note && !covered.includes(m[0])) covered.push(m[0]);
      }
      return { words, covered, box: /\bBox\b/.test(text.textContent) };
    });
    const ok = saw.words > 0 && saw.box && !saw.covered.length;
    if (!ok) bad++;
    console.log(`${ok ? 'PASS' : 'FAIL'} empty note at ${w}x${h}: ${saw.words} words, ${saw.covered.length} covered or off the screen${saw.covered.length ? ': ' + saw.covered.join(' ') : ''}`);
    await page.close();
  }
  await browser.close();
  process.exit(bad ? 1 : 0);
})();
