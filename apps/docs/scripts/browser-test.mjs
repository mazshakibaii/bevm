// Browser checks against the static export. Serves out/ with a plain file server, or set DOCS_URL to a deployed site.
//   npm run build && npm run test:browser
// Set CHROMIUM to a Chrome or Chromium binary. Set SHOTS to a directory to keep screenshots.
import assert from 'node:assert/strict';
import { existsSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { chromium } from 'playwright-core';
import { readPages } from './pages.mjs';
import { serve } from './serve.mjs';

const canonicalOrigin = 'https://bevm.aorta.network';
const pages = readPages();
const routes = pages.map((page) => page.url);
const executablePath =
  process.env.CHROMIUM ||
  ['/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser'].find((path) => existsSync(path));
const shots = process.env.SHOTS;
if (shots) mkdirSync(shots, { recursive: true });

const server = process.env.DOCS_URL ? null : await serve(0);
const origin = new URL(process.env.DOCS_URL || `http://127.0.0.1:${server.address().port}`).origin;

/** Words in table cells that the browser split across lines. */
const brokenWords = (cells) => {
  const failures = [];
  for (const cell of cells) {
    const walker = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
    const range = document.createRange();
    while (walker.nextNode()) {
      const node = walker.currentNode;
      for (const word of node.textContent.matchAll(/[A-Za-z_]+/g)) {
        range.setStart(node, word.index);
        range.setEnd(node, word.index + word[0].length);
        if (range.getClientRects().length > 1) failures.push(word[0]);
      }
    }
  }
  return failures;
};

/** Diagram wires that do not start and end at the centre of their boxes. */
const looseWires = (flows) => {
  const failures = [];
  const rect = (element) => element.getBoundingClientRect();
  const midpoint = (bounds) => (bounds.left + bounds.right) / 2;
  const nodes = (row) => (row.matches('.ao-node') ? [row] : [...row.children]);
  for (const flow of flows) {
    const rows = [...flow.children];
    for (let index = 1; index < rows.length; index += 2) {
      const connector = rows[index];
      if (!connector.matches('.ao-connector')) {
        failures.push('Missing connector');
        continue;
      }
      const from = nodes(rows[index - 1]);
      const to = nodes(rows[index + 1]);
      const wires = [...connector.querySelectorAll('.ao-wire')];
      const arrows = wires.filter((wire) => wire.matches('.ao-wire-arrow'));
      const sources = wires.filter((wire) => Math.abs(rect(wire).top - rect(connector).top) <= 1);
      if (sources.length !== from.length || arrows.length !== to.length) {
        failures.push('Incorrect number of connections');
        continue;
      }
      for (const [boundary, endpoints, boxes] of [['bottom', arrows, to], ['top', sources, from]]) {
        for (const [i, wire] of endpoints.entries()) {
          const box = rect(boxes[i]);
          const line = rect(wire);
          const edge = boundary === 'bottom' ? box.top : box.bottom;
          if (Math.abs(line[boundary] - edge) > 1 || Math.abs(midpoint(line) - midpoint(box)) > 1) {
            failures.push(boxes[i].innerText + ' has a disconnected wire');
          }
        }
      }
    }
  }
  return failures;
};

async function check(browser, width, javaScriptEnabled) {
  const phone = width < 760;
  const context = await browser.newContext({
    baseURL: origin, viewport: { width, height: phone ? 750 : 940 }, hasTouch: phone, isMobile: phone,
    reducedMotion: phone ? 'reduce' : 'no-preference', javaScriptEnabled,
    permissions: ['clipboard-read', 'clipboard-write'],
  });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(message.text().slice(0, 200));
  });
  // The export is self-contained. Any failed, remote, non-GET or server function request is a fault.
  page.on('response', (response) => {
    const url = response.url();
    if (response.status() >= 400 || new URL(url).origin !== origin || response.request().method() !== 'GET' || url.includes('_serverFn')) {
      errors.push(`${response.status()} ${url}`);
    }
  });
  page.setDefaultTimeout(10000);

  const internal = new Map();
  let diagrams = 0;
  let tables = 0;
  for (const path of routes) {
    const response = await page.goto(path);
    assert.equal(response.status(), 200, path);
    await page.locator('h1').first().waitFor();
    await page.evaluate(() => document.fonts.ready);
    assert.equal(await page.locator('h1').count(), 1, path + ' needs exactly one h1');
    assert(await page.locator('article h2').count(), path + ' has no sections');
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), path + ' exceeds the viewport');
    assert.equal(await page.locator('link[rel="canonical"]').getAttribute('href'), canonicalOrigin + path);
    assert.equal(await page.locator('meta[property="og:image"]').getAttribute('content'), canonicalOrigin + '/social-card.png');
    assert((await page.locator('article').innerText()).length > 600, path + ' has little prerendered text');
    // Images are local, loaded and keep their proportions.
    const images = await page.locator('img').evaluateAll((all) =>
      all.map((img) => ({
        src: img.currentSrc, ok: img.complete && img.naturalWidth > 0, visible: img.clientWidth > 0,
        skew: img.clientWidth ? Math.abs(img.clientWidth / img.clientHeight - img.naturalWidth / img.naturalHeight) : 0,
      })),
    );
    for (const image of images) {
      assert(image.src.startsWith(origin), path + ' loads a remote image');
      assert(image.ok, path + ' has a broken image ' + image.src);
      if (image.visible) assert(image.skew < 0.03, path + ' distorts ' + image.src);
    }
    assert.deepEqual(await page.locator('article table :is(th,td)').evaluateAll(brokenWords), [], path + ' splits words in a table');
    assert.deepEqual(await page.locator('article .ao-flow').evaluateAll(looseWires), [], path + ' has disconnected diagram arrows');
    diagrams += await page.locator('article figure[role="group"]').count();
    tables += await page.locator('article table').count();
    for (const href of await page.locator('a[href^="/"]').evaluateAll((all) => all.map((a) => a.getAttribute('href')))) {
      if (!internal.has(href)) internal.set(href, path);
    }
    if (shots && ['/', '/architecture', '/outcomes', '/api', '/benchmarks'].includes(path)) {
      await page.screenshot({ path: join(shots, `${width}${path === '/' ? '-home' : path.replace('/', '-')}.png`), fullPage: true });
    }
  }
  assert(diagrams >= 4, 'expected four labelled diagrams');
  assert(tables >= 40, 'expected reference tables');

  // Every internal link resolves to a page, and every fragment to an element on it.
  for (const [href, from] of internal) {
    const [path, hash] = href.split('#');
    const response = await page.request.get(path);
    assert.equal(response.status(), 200, `${from} links to ${href}`);
    if (hash) assert((await response.text()).includes(`id="${hash}"`), `${from} links to a missing fragment ${href}`);
  }
  for (const file of ['/search.json', '/sitemap.xml', '/robots.txt', '/favicon.png', '/social-card.png']) {
    assert.equal((await page.request.get(file)).status(), 200, file);
  }
  assert.equal((await page.request.get('/no-such-page')).status(), 404, 'the host must not have a catch-all page');

  if (javaScriptEnabled) {
    await page.goto('/');
    await page.locator('h1').waitFor();
    await page.waitForLoadState('networkidle');
    await page.evaluate(() => { window.originalPage = true; });
    // The brand, the parent docs and the source are all reachable.
    assert.equal(await page.locator('a[href="https://docs.aorta.network/"]').count() > 0, true, 'no Aorta docs link');
    assert.equal(await page.locator('a[href="https://github.com/mazshakibaii/bevm"]').count() > 0, true, 'no GitHub link');
    // Client navigation from the hero.
    await page.locator('.ao-hero a[href="/quickstart"]').click();
    await page.waitForURL(/\/quickstart$/);
    await page.locator('article pre').first().waitFor();
    // Copy buttons work on code blocks.
    const copy = page.locator('article figure button').first();
    await copy.click();
    assert.match(await page.evaluate(() => navigator.clipboard.readText()), /git clone https:\/\/github\.com\/mazshakibaii\/bevm\.git/);
    // Previous and next links at the foot of the page.
    await page.locator('#nd-page a[href="/build"]').last().click();
    await page.waitForURL(/\/build$/);
    await page.locator('#nd-page a[href="/quickstart"]').first().waitFor();
    if (phone) {
      await page.getByRole('button', { name: 'Open Sidebar' }).tap();
      await page.locator('#nd-sidebar-mobile a[href="/calls"]').tap();
      await page.waitForURL(/\/calls$/);
      await page.getByRole('button', { name: 'Open Search' }).tap();
    } else {
      // The table of contents works from the keyboard.
      await page.goto('/calls');
      await page.locator('h1').waitFor();
      await page.waitForLoadState('networkidle');
      await page.evaluate(() => { window.originalPage = true; });
      if (width >= 1280) {
        const entry = page.locator('#nd-toc a[href="#limits"]');
        await entry.focus();
        await page.keyboard.press('Enter');
        await page.waitForURL(/\/calls#limits$/);
      }
      // The sidebar is keyboard reachable too.
      await page.locator('#nd-sidebar a[href="/state"]').focus();
      await page.keyboard.press('Enter');
      await page.waitForURL(/\/state$/);
      await page.keyboard.press('Control+k');
    }
    // Full text search runs in the browser and is driven from the keyboard.
    const input = page.getByRole('combobox', { name: 'Search' });
    await input.fill('StaleCheckpoint');
    await page.getByRole('option').first().waitFor();
    assert(await page.getByRole('option').count() > 1, 'search found too little');
    await input.press('ArrowDown');
    await input.press('ArrowUp');
    await input.press('Enter');
    await input.waitFor({ state: 'hidden' });
    await page.waitForFunction(() => document.querySelector('article')?.innerText.includes('StaleCheckpoint'));
    assert(await page.evaluate(() => window.originalPage), 'internal links and search should navigate on the client');
    await page.reload();
    await page.locator('h1').waitFor();
  }
  assert.deepEqual(errors, []);
  await context.close();
  console.log(`PASS · ${width}px ${javaScriptEnabled ? 'navigation, search and keyboard' : 'static articles without JavaScript'} · ${routes.length} routes, ${internal.size} internal links, ${diagrams} diagrams, ${tables} tables`);
}

const browser = await chromium.launch({ executablePath });
try {
  await check(browser, 1440, true);
  await check(browser, 1024, true);
  await check(browser, 390, true);
  await check(browser, 320, true);
  await check(browser, 320, false);
} catch (error) {
  console.error(error);
  process.exitCode = 1;
} finally {
  await browser.close();
  server?.close();
}
