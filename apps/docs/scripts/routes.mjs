// Generates src/routeTree.gen.ts so `tsc` can run in a fresh checkout without a full build.
import { createServer } from 'vite';

const server = await createServer({
  server: { middlewareMode: true, ws: false },
  appType: 'custom',
  logLevel: 'error',
});
await server.pluginContainer.buildStart({});
await server.close();
