import { createFileRoute } from '@tanstack/react-router';
import { createFromSource } from 'fumadocs-core/search/server';
import { source } from '@/lib/source';

const server = createFromSource(source, { language: 'english' });

// Exported once at build time. The browser downloads this file and searches locally.
export const Route = createFileRoute('/search.json')({
  server: {
    handlers: {
      GET: async () => server.staticGET(),
    },
  },
});
