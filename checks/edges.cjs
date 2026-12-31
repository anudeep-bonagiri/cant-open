// edges: what a judge tries next, on a phone 390 px wide: a short first screen, one button that works, the same click twice,
// a wrong address, an empty log, and the agent not answering.
//   BASE_URL=http://127.0.0.1:8080 node checks/edges.cjs
const { chromium } = require(process.env.PLAYWRIGHT || 'playwright');
const BASE = (process.env.BASE_URL || 'http://127.0.0.1:8080').replace(/\/$/, '');
const no = (expected, saw) => { throw new Error(`expected ${expected}; saw ${String(saw).replace(/\s+/g, ' ').slice(0, 240)}`); };
const body = page => page.evaluate(() => document.body.innerText.trim());

(async () => {
  const browser = await chromium.launch({ channel: 'chrome' });
  try {
    const phone = () => browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
    let page = await phone();
    page.setDefaultTimeout(8000);
    const first = await page.goto(BASE + '/', { waitUntil: 'networkidle' });
    if (first.status() !== 200 || !/html/.test(first.headers()['content-type'] || '')) no('the page at ' + BASE + '/', `HTTP ${first.status()} ${first.headers()['content-type']}`);

    // 1. The first phone screen: nothing off the side, at most 110 words, one main button.
    // It was 60 until the judge review of 2026-12-31 asked for the two numbers, the recording line and the Before and After labels up here.
    const screen = await page.evaluate(() => {
      const words = [], seen = el => { const r = el.getBoundingClientRect(), s = getComputedStyle(el); return r.width > 0 && r.height > 0 && r.top < innerHeight && r.bottom > 0 && s.visibility !== 'hidden' && +s.opacity > 0; };
      const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let n; (n = walk.nextNode());) if (n.textContent.trim() && seen(n.parentElement)) words.push(...n.textContent.trim().split(/\s+/));
      const buttons = [...document.querySelectorAll('button, a[href], [role=button]')].filter(seen).map(b => ({ text: b.innerText.trim().slice(0, 40), h: b.getBoundingClientRect().height }));
      return { wide: document.scrollingElement.scrollWidth, words: words.length, buttons };
    });
    if (screen.wide > 390) no('nothing wider than the 390 px phone screen', screen.wide + ' px');
    if (screen.words < 5 || screen.words > 110) no('5 to 110 words on the first phone screen', screen.words + ' words');
    const main = screen.buttons.filter(b => b.h >= 44);
    if (!main.length) no('a main button at least 44 px tall on the first phone screen', JSON.stringify(screen.buttons).slice(0, 160));

    // 2. The main button works, and pressing it twice does not show anything twice.
    const before = await body(page);
    const button = page.locator('button, a[href], [role=button]').filter({ hasText: main[0].text }).first();
    await button.tap();
    await page.waitForFunction(b => document.body.innerText.trim() !== b, before).catch(() => no(`the button "${main[0].text}" to change the screen`, 'nothing changed in 8 s'));
    await page.waitForTimeout(2500);
    const once = (await body(page)).split('\n').map(l => l.trim()).filter(l => l.length > 30);
    if (await button.isVisible().catch(() => false)) await button.tap();
    await page.waitForTimeout(2500);
    const twice = (await body(page)).split('\n').map(l => l.trim()).filter(l => l.length > 30);
    const doubled = twice.find(l => twice.filter(x => x === l).length > once.filter(x => x === l).length);
    if (doubled) no('the same lines after a second press', `"${doubled}" more often than before`);
    await page.close();

    // 3. A wrong address is a page with a way home, not raw data.
    page = await phone();
    await page.goto(BASE + '/no-such-page', { waitUntil: 'domcontentloaded' });
    const home = await page.locator('a[href="/"], a[href="./"], a[href="' + BASE + '/"]').count();
    if (!home) no('a wrong address to show a link back to the first page', (await body(page)) || 'an empty page');
    await page.close();

    // 4. Nothing has come in yet: the page says where to put a file.
    page = await phone();
    await page.route('**/api/jobs', r => r.fulfill({ contentType: 'application/json', body: '{"jobs": []}' }));
    await page.goto(BASE + '/', { waitUntil: 'networkidle' });
    const empty = await body(page);
    if (!/\bBox\b/.test(empty) || /undefined|null|NaN/.test(empty)) no('an empty log to say that files come in through Box, with no "undefined" on the screen', empty || 'an empty page');
    await page.close();

    // 5. The agent does not answer: the page says so, and shows the files by itself once it answers again.
    page = await phone();
    page.setDefaultTimeout(8000);
    await page.route('**/api/**', r => r.abort());
    await page.goto(BASE + '/', { waitUntil: 'domcontentloaded' });
    const alert = page.locator('[role=alert], [role=status]').filter({ hasText: /\w+ \w+/ }).first();
    await alert.waitFor({ state: 'visible' }).catch(async () => no('a plain line saying the agent cannot be reached (role alert or status)', (await body(page)) || 'an empty page'));
    const says = (await alert.innerText()).trim();
    await page.unroute('**/api/**');
    const jobs = (await (await page.request.get(BASE + '/api/jobs')).json()).jobs;
    if (!jobs.length) no('at least one file in /api/jobs to come back to', 'none');
    const again = page.getByRole('button', { name: /again|retry/i }).first();
    if (await again.isVisible().catch(() => false)) await again.tap();
    await page.getByText(jobs[0].name, { exact: true }).first().waitFor({ state: 'visible', timeout: 20000 }).catch(() => no(`${jobs[0].name} back on the screen within 20 s of the agent answering again`, 'it did not come back'));

    console.log(`PASS edges: at 390 px, ${screen.words} words and the button "${main[0].text}" on the first screen, ${screen.wide} px wide; a second press added nothing; a wrong address leads home; an empty log points to Box; with the agent down it said "${says.slice(0, 70)}" and came back`);
  } finally {
    await browser.close();
  }
})().catch(e => { console.log('FAIL edges: ' + e.message.split('\n')[0]); process.exit(1); });
