// demo: a stranger opens the page, clicks an old file, reads what the agent did in plain words and opens the readable copy.
//   BASE_URL=http://127.0.0.1:8080 node checks/demo.cjs       the same on this Mac and on the live link
const { chromium } = require(process.env.PLAYWRIGHT || 'playwright');
const BASE = (process.env.BASE_URL || 'http://127.0.0.1:8080').replace(/\/$/, '');
const no = (expected, saw) => { throw new Error(`expected ${expected}; saw ${String(saw).replace(/\s+/g, ' ').slice(0, 240)}`); };
const SAFE = /^(application\/pdf|image\/(png|jpeg|gif)|video\/(mp4|webm)|audio\/)/;

(async () => {
  const browser = await chromium.launch({ channel: 'chrome' });
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
    page.setDefaultTimeout(10000);
    const first = await page.goto(BASE + '/', { waitUntil: 'domcontentloaded' });
    if (first.status() !== 200 || !/html/.test(first.headers()['content-type'] || '')) no('the page at ' + BASE + '/', `HTTP ${first.status()} ${first.headers()['content-type']}: ${(await first.text()).slice(0, 80)}`);

    // What the agent really wrote down, to compare the screen with.
    const api = async p => { const r = await page.request.get(BASE + p); if (!r.ok()) no('an answer from ' + p, 'HTTP ' + r.status()); return r.json(); };
    const jobs = (await api('/api/jobs')).jobs.filter(j => j.state === 'done' && j.outcome === 'rescued' && (j.copies || []).length);
    if (!jobs.length) no('at least one file the agent opened, in /api/jobs', 'none');
    const job = jobs.find(j => !j.lesson) || jobs[0];
    const steps = (await api('/api/jobs/' + job.job)).steps;
    const said = [...new Set(steps.filter(s => s.kind === 'command' && s.why).map(s => s.why))];

    const click = async name => {
      const row = page.getByText(name, { exact: true }).first();
      await row.waitFor({ state: 'visible' }).catch(() => no(`"${name}" on the first screen, to click`, 'it never showed'));
      await row.click();
    };
    await click(job.name);
    const shows = async text => page.getByText(text, { exact: false }).first().waitFor({ state: 'visible' }).then(() => true, () => false);
    if (!await shows(job.what_it_was)) no(`what the file was: "${job.what_it_was}"`, 'not on the screen after the click');
    let seen = 0;
    for (const line of said) if (await page.getByText(line, { exact: false }).first().isVisible().catch(() => false)) seen++;
    if (said.length && seen < Math.min(3, said.length)) no(`at least ${Math.min(3, said.length)} of the agent's ${said.length} own lines, such as "${said[0]}"`, `${seen} on the screen`);

    const copy = job.copies[0];
    const link = page.locator(`a[href*="/copies/${job.job}/"]`).first();
    await link.waitFor({ state: 'visible' }).catch(() => no(`a link to the copy ${copy}`, 'none on the screen'));
    const got = await page.request.get(new URL(await link.getAttribute('href'), BASE + '/').href);
    const kind = got.headers()['content-type'] || '', bytes = (await got.body()).length;
    if (!got.ok() || !SAFE.test(kind) || bytes < 500) no(`${copy} to open as a document, picture, video or sound`, `HTTP ${got.status()} ${kind}, ${bytes} bytes`);
    const picture = await page.evaluate(id => [...document.querySelectorAll('img')].some(i => i.src.includes('/previews/' + id + '/') && i.naturalWidth > 50)
      || [...document.querySelectorAll('video')].some(v => v.currentSrc.includes('/copies/' + id + '/') || [...v.querySelectorAll('source')].some(s => s.src.includes('/copies/' + id + '/'))), job.job);
    if (!picture) no('a picture of the copy, or the video itself, on the screen', 'none that loaded');

    // The second moment: a file of a kind it has seen before says so.
    const again = jobs.find(j => j.lesson);
    let second = 'no second file of a kind in this log';
    if (again) {
      await page.goto(BASE + '/', { waitUntil: 'domcontentloaded' });
      await click(again.name);
      if (!await shows(again.lesson)) no(`that ${again.name} used what it learnt from ${again.lesson}`, 'that name is not on the screen');
      second = `${again.name} (${again.seconds} s) says it learnt from ${again.lesson}`;
    }
    console.log(`PASS demo: at ${BASE} a click on ${job.name} showed what it was, ${seen} of the agent's ${said.length} lines and ${copy} (${kind}, ${bytes} bytes); ${second}`);
  } finally {
    await browser.close();
  }
})().catch(e => { console.log('FAIL demo: ' + e.message.split('\n')[0]); process.exit(1); });
