// Checks that every repository path the pages link to exists in this checkout, and that prose follows the house rules.
// Run from a full clone. The site build itself never reads outside apps/docs.
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('..', import.meta.url));
const repo = join(root, '../..');
const dir = join(root, 'content/docs');
const problems = [];
let links = 0;
for (const name of readdirSync(dir).filter((file) => file.endsWith('.mdx'))) {
  const text = readFileSync(join(dir, name), 'utf8');
  for (const [, path] of text.matchAll(/<Src path="([^"]+)"/g)) {
    links += 1;
    if (!existsSync(join(repo, path.split('#')[0]))) problems.push(`${name}: no such path ${path}`);
  }
  // Prose only. Code blocks, inline code, frontmatter and URLs may use any punctuation.
  const prose = text
    .replace(/^---\n[\s\S]*?\n---/, '')
    .replace(/```[\s\S]*?```/g, '')
    .replace(/`[^`\n]*`/g, '')
    .replace(/\]\([^)]*\)/g, ']')
    .replace(/<[^>]+>/g, '');
  for (const line of prose.split('\n')) {
    if (line.includes(';')) problems.push(`${name}: semicolon in prose: ${line.trim().slice(0, 80)}`);
    if (/:\s*$/.test(line) || /[a-z]: [a-zA-Z]/.test(line.replace(/^\|.*\|$/, ''))) {
      problems.push(`${name}: colon in prose: ${line.trim().slice(0, 80)}`);
    }
  }
}
for (const problem of problems) console.error('FAIL · ' + problem);
if (problems.length) process.exit(1);
console.log(`PASS · ${links} repository links resolve in this checkout and the prose rules hold`);
