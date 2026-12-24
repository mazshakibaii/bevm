# BEVM docs

The public developer documentation for BEVM, served at [bevm.aorta.network](https://bevm.aorta.network). It is a standalone package with its own lockfile. Nothing here depends on the rest of the repository at build time, and the build reads no file outside `apps/docs`.

Built with TanStack Start (file routes on Vite), Fumadocs UI, Core and MDX. Every page is prerendered to static HTML. Search runs in the browser against a prerendered index. There is no server runtime.

## Commands

Use Node 24 and [Bun](https://bun.com) 1.3.14, and run these in `apps/docs`.

| Command | What it does |
|---|---|
| `bun install --frozen-lockfile` | Installs the locked dependencies |
| `bun run build` | Production build, prerender and export to `out/`. Works offline after `bun install --frozen-lockfile`. Fails if the export is incomplete |
| `bun run typecheck` | Generates the route tree, then runs `tsc --noEmit` |
| `bun run test:browser` | Serves `out/` with a plain file server and drives Chrome through every route |
| `bun run check:sources` | Checks that repository links resolve at the pinned source revision |
| `bun run preview` | Serves `out/` on port 4173. Set `PORT` to change the preview port. It binds to loopback by default |
| `bun run dev` | Local development server on port 3000 |

`test:browser` uses `playwright-core` and a Chrome or Chromium that is already installed. It looks in the usual Linux paths, or set `CHROMIUM`. Set `SHOTS` to a directory to keep screenshots, and `DOCS_URL` to test a deployed site instead of `out/`.

## Output contract

`bun run build` writes a standalone static site to `apps/docs/out/`. Serve that directory at the root of `https://bevm.aorta.network`. On Vercel, set the root directory to `apps/docs`. `vercel.json` has the rest.

```
out/index.html            the home page, /
out/<slug>/index.html     one file per page, /<slug>
out/search.json           the search index, fetched by the browser
out/sitemap.xml           canonical page URLs
out/robots.txt            crawler instructions
out/favicon.png           the ruby
out/social-card.png       1200 by 630
out/assets/*              hashed JS, CSS, fonts and two images
```

- The output is an allowlist. `scripts/export.mjs` fails on any other file, on a missing page, a wrong canonical, a broken local link or fragment, a remote asset and an unpinned repository link.
- There is no fallback or catch-all page. Each URL has its own HTML with its own title, description and canonical.
- Canonicals are `https://bevm.aorta.network/` and `https://bevm.aorta.network/<slug>`.
- Files under `out/assets/` have content hashes in their names and can be cached forever. HTML and `search.json` should be revalidated.
- The site makes no request to another origin and calls no server function. Links to GitHub and the Aorta docs are ordinary absolute links.
- `out/`, `dist/`, `.source/` and `src/routeTree.gen.ts` are generated and ignored by git.

## Source links

Every link into the repository goes through the `Src` component and is pinned to one revision, `sourceCommit` in `src/lib/shared.ts`. When the pages are updated for a newer revision, change that value and `sourceDate`, then run `bun run check:sources` from a full clone.

```mdx
<Src path="core/bevm/tx_apply.blood">`tx_apply.blood`</Src>
```

A path that ends in `/` links to a directory.

## Adding or editing a page

1. Add `content/docs/<slug>.mdx` with a `title` and a `description` in the frontmatter. Keep both on one line and free of colons.
2. Add the slug to `content/docs/meta.json`. Lines such as `---Internals---` start a sidebar group.
3. Run `bun run build`. The page list, sidebar, routes, sitemap and search index all come from those two files.

Diagrams are React components in `src/components/diagrams.tsx`, registered for MDX in `src/components/mdx.tsx`. They are built from text so they reflow on a phone. Rows alternate between boxes and connectors, and the browser test checks that every wire meets the centre of its box. The `ao-` class names are shared with the Aorta docs so that the same checks apply to both sites.

Blood code blocks use the `rust` grammar for colour only. No Blood grammar ships with the highlighter.

## Artwork

`src/assets/logo.png`, `src/assets/ruby.png`, `public/favicon.png` and `public/social-card.png` were made from `docs/art/bevm-dark.png` with ImageMagick. The navigation uses the whole logo, and the hero uses the ruby alone so the name is not repeated. The card's text is set in Geist from the installed font package.

```bash
A=../../docs/art/bevm-dark.png
convert $A -trim +repage -resize x96 -strip src/assets/logo.png
convert $A -crop 330x400+0+0 +repage -trim +repage -resize x560 -strip src/assets/ruby.png
convert src/assets/ruby.png -resize 56x56 -background none -gravity center -extent 64x64 -strip public/favicon.png
F=node_modules/@fontsource-variable/geist/files/geist-latin-wght-normal.woff2
convert -size 1200x630 xc:'#08080a' \( -size 1200x630 radial-gradient:'#d3122d40-#08080a00' \) -composite \
  \( $A -trim +repage -resize 700x \) -gravity center -geometry +0-50 -composite \
  -font $F -pointsize 34 -fill '#c5c4cb' -annotate +0+120 'An Ethereum Virtual Machine written in Blood' \
  -pointsize 24 -fill '#ff4758' -annotate +0+215 'bevm.aorta.network' \
  -depth 8 -strip -define png:compression-level=9 PNG24:public/social-card.png
```

## Writing for this site

- BEVM is an experimental, MIT-licensed library for Osaka execution. Distinguish the public source from packaged binaries.
- State a figure with its scope. The current README, licence and source outrank older evidence reports.
- `unsupported` is never an Ethereum result. Keep missing data, rejection and revert apart.
- BEVM is an independent library. Beth and BloodVM are separate optional projects, and Aorta is an independent chain in development.
- Document only what the source does. Copy signatures and examples from checked-in files and link to them.
- Plain, warm British English with an occasional dry aside. No semicolons and no explanatory colons in prose. Use synthetic inputs only.
