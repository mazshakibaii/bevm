// A plain static file server for out/. No fallback page and no rewrites, like the production host.
import { createServer } from 'node:http';
import { existsSync, readFileSync, statSync } from 'node:fs';
import { extname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';

const out = fileURLToPath(new URL('../out', import.meta.url));
const types = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json',
  '.png': 'image/png', '.woff2': 'font/woff2', '.xml': 'application/xml', '.txt': 'text/plain; charset=utf-8',
};

export function serve(port = 0, host = '127.0.0.1') {
  const server = createServer((request, response) => {
    const path = normalize(decodeURIComponent(new URL(request.url, 'http://x').pathname));
    let file = join(out, path);
    if (!file.startsWith(out)) file = out;
    if (existsSync(file) && statSync(file).isDirectory()) file = join(file, 'index.html');
    if (request.method !== 'GET' || !existsSync(file)) {
      response.writeHead(404, { 'content-type': 'text/plain' }).end('Not found\n');
      return;
    }
    response.writeHead(200, { 'content-type': types[extname(file)] ?? 'application/octet-stream' }).end(readFileSync(file));
  });
  return new Promise((resolve) => server.listen(port, host, () => resolve(server)));
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  if (!existsSync(join(out, 'index.html'))) throw new Error('Run bun run build first');
  const server = await serve(Number(process.env.PORT || 4173), process.env.HOST || '127.0.0.1');
  console.log(`Serving out/ on port ${server.address().port}`);
}
