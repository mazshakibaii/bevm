// Copies the prerendered client build to out/ and refuses to hand over a broken export.
import { cpSync, existsSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { readPages } from './pages.mjs';

const root = fileURLToPath(new URL('..', import.meta.url));
const built = join(root, 'dist/client');
const out = join(root, 'out');
const origin = 'https://bevm.aorta.network';
const repo = 'https://github.com/mazshakibaii/bevm';
const commit = readFileSync(join(root, 'src/lib/shared.ts'), 'utf8').match(/sourceCommit = '([0-9a-f]{40})'/)?.[1];
const fail = (message) => {
  console.error('FAIL · ' + message);
  process.exit(1);
};
if (!commit) fail('src/lib/shared.ts has no source commit');

rmSync(out, { recursive: true, force: true });
cpSync(built, out, { recursive: true });

const walk = (dir) =>
  readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? walk(path) : [path];
  });
const files = walk(out);
const pages = readPages();

// New articles must be listed before they can appear anywhere, including in search.
const articles = new Set(pages.map((page) => page.file));
for (const name of readdirSync(join(root, 'content/docs'))) {
  if (name !== 'meta.json' && !articles.has(name)) fail(`unlisted content: ${name}`);
}
// The output is an allowlist. Anything else, such as a stray repository file, stops the export.
const expected = new Set(['search.json', 'favicon.png', 'social-card.png', ...pages.map((p) => join(p.slug, 'index.html'))]);
for (const file of files) {
  const name = relative(out, file).replaceAll('\\', '/');
  if (!expected.has(name) && !/^assets\/[\w.-]+\.(js|css|png|woff2)$/.test(name)) fail(`unexpected file: ${name}`);
}
for (const name of expected) if (!existsSync(join(out, name))) fail(`missing ${name}`);

const titles = new Set();
const html = new Map(pages.map((page) => [page.url, readFileSync(join(out, page.slug, 'index.html'), 'utf8')]));
for (const page of pages) {
  const text = html.get(page.url);
  const title = text.match(/<title>([^<]*)<\/title>/)?.[1];
  if (!title || titles.has(title)) fail(`${page.url} needs its own title`);
  titles.add(title);
  if (!text.includes(`<link rel="canonical" href="${origin}${page.url}"/>`)) fail(`${page.url} has the wrong canonical`);
  if (!text.includes(`content="${origin}/social-card.png"`)) fail(`${page.url} has no social card`);
  if (!/<h1[\s>]/.test(text) || !/<h2[\s>]/.test(text)) fail(`${page.url} was not prerendered with its content`);
  // Every local URL must be a file in the export, and every fragment a real heading.
  for (const [, ref, hash] of text.matchAll(/(?:src|href)="(\/[^"#?]*)(?:#([^"]*))?"/g)) {
    const target = join(out, ref);
    if (!existsSync(target) && !existsSync(join(target, 'index.html'))) fail(`${page.url} links to missing ${ref}`);
    if (hash && html.has(ref) && !html.get(ref).includes(`id="${hash}"`)) fail(`${page.url} links to missing ${ref}#${hash}`);
  }
  // Assets are local. Outside links may only be plain anchors.
  if (/<(?:img|script|source|video|audio|iframe)[^>]+src="(?:https?:)?\/\//.test(text)) fail(`${page.url} loads a remote asset`);
  for (const [tag, href] of text.matchAll(/<link[^>]+href="(https?:[^"]*)"/g)) {
    if (!tag.includes('rel="canonical"') || !href.startsWith(origin)) fail(`${page.url} has a remote link tag: ${href}`);
  }
  // Repository links are pinned to one revision so that they keep saying what these pages say.
  for (const [, link] of text.matchAll(/href="(https:\/\/github\.com\/mazshakibaii\/bevm[^"]*)"/g)) {
    if (link !== repo && link !== `${repo}/issues` && !link.startsWith(`${repo}/blob/${commit}/`) && !link.startsWith(`${repo}/tree/${commit}/`)) {
      fail(`${page.url} has an unpinned repository link: ${link}`);
    }
  }
}

const index = JSON.parse(readFileSync(join(out, 'search.json'), 'utf8'));
if (!index || typeof index !== 'object') fail('search.json is not an index');

// Nothing private or remote may leak into the bundle. The browser test checks that no server function is called.
const banned = [/\/home\/user/, /\bbx_[a-z0-9]{6,}/, /fonts\.googleapis|fonts\.gstatic|cdn\.jsdelivr|unpkg\.com|cdnjs/];
for (const file of files.filter((f) => /\.(html|js|css|json)$/.test(f))) {
  const text = readFileSync(file, 'utf8');
  for (const pattern of banned) if (pattern.test(text)) fail(`${relative(out, file)} contains ${pattern}`);
}

const urls = pages.map(({ url }) => `  <url><loc>${origin}${url}</loc></url>`);
writeFileSync(join(out, 'sitemap.xml'), [
  '<?xml version="1.0" encoding="UTF-8"?>',
  '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
  ...urls, '</urlset>', '',
].join('\n'));
writeFileSync(join(out, 'robots.txt'), `User-agent: *\nAllow: /\nSitemap: ${origin}/sitemap.xml\n`);
console.log(`PASS · Exported ${pages.length} pages, search index and ${files.length - pages.length - 1} assets to out/`);
