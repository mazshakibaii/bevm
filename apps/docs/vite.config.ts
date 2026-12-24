import react from '@vitejs/plugin-react';
import { tanstackStart } from '@tanstack/react-start/plugin/vite';
import { defineConfig } from 'vite';
import tailwindcss from '@tailwindcss/vite';
import { fumadocsMdx } from 'fumadocs-mdx/vite';
import { readPages } from './scripts/pages.mjs';

// Titles, descriptions and order come from content/docs. They are compiled into both
// bundles, so the static export never needs a server function to navigate.
const pages = readPages();

export default defineConfig({
  server: { port: 3000 },
  define: {
    __BEVM_PAGES__: JSON.stringify(pages),
  },
  plugins: [
    fumadocsMdx(),
    tailwindcss(),
    tanstackStart({
      pages: [...pages.map((page) => ({ path: page.url })), { path: '/search.json' }],
      prerender: {
        enabled: true,
        crawlLinks: false,
        autoSubfolderIndex: true,
        failOnError: true,
      },
    }),
    react(),
  ],
  resolve: {
    tsconfigPaths: true,
  },
});
