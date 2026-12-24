/// <reference types="vite/client" />

interface DocPage {
  slug: string;
  file: string;
  url: string;
  title: string;
  description: string;
  group: string;
}

/** Injected by vite.config.ts from content/docs at build time. */
declare const __BEVM_PAGES__: DocPage[];
