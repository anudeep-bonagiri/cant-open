// Ordinary family file names are long and have spaces. Does the first phone screen still hold, with nothing cut off at the side?
// The names below are made up. They are a test tool and are never shown to anyone.
//   BASE_URL=http://127.0.0.1:8080 node scripts/long_names.cjs
const { chromium } = require(process.env.PLAYWRIGHT || 'playwright');
const BASE = (process.env.BASE_URL || 'http://127.0.0.1:8080').replace(/\/$/, '');
const NAMES = ['Grandma letter to the family Christmas 1998.wps', 'Dad resume final copy old.wps', 'Summer trip to the lake 1999.cwk', 'Recipe box from Aunt Jo.wpd', 'Kids school play video.rm',
  'Letter to the bank about the house 1997.doc', 'Letter to the school about the house 1997.doc', 'Tax notes for the year we moved.wk1', 'averyveryverylongfilenamewithnospacesatall_final.swf', 'Church newsletter March 2001.pub',
  'To do.txt', 'a b c d e f.doc', 'Birthday card for Mom.cwk', 'QSO.DOC'];
const TWO = Array.from({ length: 14 }, (_, i) => `Tax ${1988 + i}.wps`);
const log = (n, two) => (two ? TWO : NAMES).slice(0, n).flatMap((name, i) => ({ job: 'job' + i, name, at: 1767000000 + i, state: 'done', outcome: 'rescued', seconds: 42, copies: [name.replace(/\.\w+$/, /\.(rm|swf)$/.test(name) ? '.mp4' : '.pdf')], what_it_was: 'A letter.', why: '', first_bytes: '1d 7d', as_text: 'De\u00e0r M\u00f3m', bytes: 6016, lesson: null, tried_lesson: null, kind: '' }));

(async () => {
  const browser = await chromium.launch({ channel: 'chrome' });
  let bad = 0;
  const say = (ok, line) => { if (!ok) bad++; console.log((ok ? 'PASS ' : 'FAIL ') + line); };
  // Each screen is its own page, so they run at the same time.
  await Promise.all([[1, 390, 844], [4, 390, 844], [8, 390, 844], [14, 390, 844], [8, 390, 667], [8, 360, 740], [8, 1280, 800], [8, 390, 844, 1], [14, 390, 844, 1]].map(async ([n, w, h, two]) => {
    const page = await browser.newPage({ viewport: { width: w, height: h }, isMobile: w < 500, hasTouch: w < 500 });
    const jobs = log(n, two);
    await page.route(/\/api\/jobs$/, r => r.fulfill({ contentType: 'application/json', body: JSON.stringify({ jobs, recorded: false, also_box: [], opened_again: [] }) }));
    await page.route(/\/api\/jobs\/./, r => r.fulfill({ contentType: 'application/json', body: '{"steps": [{"n": 1, "kind": "command", "why": "Reading.", "command": "ls", "exit": 0}]}' }));
    await page.goto(BASE + '/');
    await page.locator('.page.in').waitFor();
    await page.waitForTimeout(1200);
    const see = () => page.evaluate(() => {
      const seen = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && r.top < innerHeight && r.bottom > 0 && s.visibility !== 'hidden' && +s.opacity > 0; };
      const words = [], off = [], cut = [];
      const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let t; (t = walk.nextNode());) {
        const p = t.parentElement;
        if (!t.textContent.trim() || !seen(p) || p.closest('script, style')) continue;
        words.push(...t.textContent.trim().split(/\s+/));
        const range = document.createRange();
        range.selectNodeContents(t);
        for (const c of range.getClientRects()) if (c.left < -1 || c.right > innerWidth + 1) { off.push(t.textContent.trim().slice(0, 40)); break; }
        if (p.scrollWidth > p.clientWidth + 1 && getComputedStyle(p).display !== 'inline' && getComputedStyle(p).overflow === 'hidden') cut.push(t.textContent.trim().slice(0, 40));
      }
      for (const e of document.querySelectorAll('.go, .what, .page, .open, .plate, .stage, .front, .status, .label')) if (seen(e)) { const r = e.getBoundingClientRect(); if (r.left < -4 || r.right > innerWidth + 4) off.push(`${e.className} to ${Math.round(r.right)} px`); }
      return { words: words.length, off, cut };
    });
    const at = `${n} ${two ? 'two-word' : 'long'} names at ${w}x${h}`;
    const a = await see();
    say(!a.off.length, `${at}: nothing past the edge${a.off.length ? ', saw ' + a.off.slice(0, 4).join(' | ') : ''}`);
    say(!a.cut.length, `${at}: no words clipped${a.cut.length ? ', saw ' + a.cut.slice(0, 4).join(' | ') : ''}`);
    if (w < 500) say(a.words <= 60, `${at}: ${a.words} words on the first screen, 60 at most`);
    const labels = await page.locator('.name').allInnerTexts();
    say(new Set(labels).size === labels.length, `${at}: every label is different: ${labels.join(', ')}`);
    for (const j of jobs) if (!await page.getByText(j.name, { exact: true }).first().isVisible().catch(() => false)) say(false, `${at}: the whole name "${j.name}" can be read somewhere on the page`);
    if (n > 1) {
      const was = await page.locator('.page .open').getAttribute('aria-label');
      await page.locator('#go').click();
      await page.waitForFunction(b => { const o = document.querySelector('.page.in .open'); return o && o.getAttribute('aria-label') !== b; }, was, { timeout: 8000 }).then(() => 0, () => say(false, `${at}: the main button pulls the next disk`));
      await page.waitForTimeout(1200);
      const b = await see();
      say(!b.off.length && !b.cut.length && (w > 500 || b.words <= 60), `${at}, next disk: ${b.words} words, ${b.off.length} past the edge, ${b.cut.length} clipped ${[...b.off, ...b.cut].slice(0, 3).join(' | ')}`);
    }
    await page.close();
  }));
  await browser.close();
  process.exit(bad ? 1 : 0);
})().catch(e => { console.log('FAIL ' + e.message.split('\n')[0]); process.exit(1); });
