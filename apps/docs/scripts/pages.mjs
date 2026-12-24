// Reads the page list from content/docs so titles and order have one source of truth.
import { readFileSync } from 'node:fs';

const dir = new URL('../content/docs/', import.meta.url);
const field = (text, name) => {
  const match = text.match(new RegExp(`^${name}:\\s*(.+)$`, 'm'));
  return match ? match[1].trim().replace(/^(['"])(.*)\1$/, '$2') : '';
};

/** @returns {{ slug: string, file: string, url: string, title: string, description: string, group: string }[]} */
export function readPages() {
  const order = JSON.parse(readFileSync(new URL('meta.json', dir), 'utf8')).pages;
  const pages = [];
  let group = '';
  for (const entry of order) {
    const heading = entry.match(/^---(.+)---$/);
    if (heading) {
      group = heading[1];
      continue;
    }
    if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(entry)) throw new Error(`Invalid page slug: ${entry}`);
    const file = `${entry}.mdx`;
    const source = readFileSync(new URL(file, dir), 'utf8');
    const frontmatter = source.match(/^---\n([\s\S]*?)\n---/)?.[1] ?? '';
    const title = field(frontmatter, 'title');
    const description = field(frontmatter, 'description');
    if (!title || !description) throw new Error(`${file} needs a title and a description`);
    const slug = entry === 'index' ? '' : entry;
    pages.push({ slug, file, url: `/${slug}`, title, description, group });
  }
  return pages;
}
