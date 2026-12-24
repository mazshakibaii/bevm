// Source links should resolve to the pinned public revision, even if a file later moves.
import { execFileSync } from 'node:child_process';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('..', import.meta.url));
const repo = join(root, '../..');
const dir = join(root, 'content/docs');
const shared = readFileSync(join(root, 'src/lib/shared.ts'), 'utf8');
const commit = shared.match(/sourceCommit = '([0-9a-f]{40})'/)?.[1];
if (!commit) throw new Error('Missing source revision');
execFileSync('git', ['cat-file', '-e', `${commit}^{commit}`], { cwd: repo });

const broken = [];
let links = 0;
for (const name of readdirSync(dir).filter((file) => file.endsWith('.mdx'))) {
  const text = readFileSync(join(dir, name), 'utf8');
  for (const [, path] of text.matchAll(/<Src path="([^"]+)"/g)) {
    links += 1;
    const target = path.split('#')[0].replace(/\/$/, '');
    try {
      execFileSync('git', ['cat-file', '-e', `${commit}:${target}`], { cwd: repo, stdio: 'ignore' });
    } catch {
      broken.push(`${name}: no such path at ${commit.slice(0, 7)}: ${target}`);
    }
  }
}
for (const problem of broken) console.error('FAIL · ' + problem);
if (broken.length) process.exit(1);
console.log(`PASS · ${links} repository links resolve at ${commit.slice(0, 7)}`);
