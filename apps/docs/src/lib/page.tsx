import { notFound } from '@tanstack/react-router';
import { DocsBody, DocsDescription, DocsPage, DocsTitle } from 'fumadocs-ui/layouts/docs/page';
import { Suspense, use } from 'react';
import { getMDXComponents } from '@/components/mdx';
import { findPage } from './pages';
import { appName, docsOrigin, socialCard } from './shared';
import { docsClient } from './source';

const cardAlt = 'BEVM. An Ethereum Virtual Machine written in Blood. A cut ruby in the shape of the Ethereum diamond beside the letters BEVM.';

/**
 * Runs in the prerenderer and in the browser. It only reads the compiled page list and
 * the page's own chunk, so a static host can serve every navigation.
 */
export async function pageLoader(slug: string): Promise<DocPage> {
  const page = findPage(slug);
  const content = page && docsClient.getPage(page.file);
  if (!page || !content) throw notFound();
  await content.preload();
  return page;
}

export function pageHead(page: DocPage | undefined) {
  if (!page) return {};
  const title = page.slug ? `${page.title} · ${appName}` : `BEVM · ${page.title}`;
  const canonical = docsOrigin + page.url;

  return {
    meta: [
      { title },
      { name: 'description', content: page.description },
      { property: 'og:site_name', content: 'BEVM' },
      { property: 'og:type', content: 'article' },
      { property: 'og:locale', content: 'en_GB' },
      { property: 'og:url', content: canonical },
      { property: 'og:title', content: title },
      { property: 'og:description', content: page.description },
      { property: 'og:image', content: socialCard },
      { property: 'og:image:type', content: 'image/png' },
      { property: 'og:image:width', content: '1200' },
      { property: 'og:image:height', content: '630' },
      { property: 'og:image:alt', content: cardAlt },
      { name: 'twitter:card', content: 'summary_large_image' },
      { name: 'twitter:title', content: title },
      { name: 'twitter:description', content: page.description },
      { name: 'twitter:image', content: socialCard },
      { name: 'twitter:image:alt', content: cardAlt },
    ],
    links: [{ rel: 'canonical', href: canonical }],
  };
}

function Content({ page }: { page: DocPage }) {
  const content = docsClient.getPage(page.file);
  if (!content) throw new Error(`unknown page: ${page.file}`);

  const { toc } = use(content.load());
  const MDX = content.body;
  const home = !page.slug;

  return (
    <DocsPage toc={toc} breadcrumb={{ enabled: false }} className={home ? 'ao-home' : undefined}>
      {home ? null : (
        <>
          <DocsTitle>{page.title}</DocsTitle>
          <DocsDescription>{page.description}</DocsDescription>
        </>
      )}
      <DocsBody>
        <MDX components={getMDXComponents()} />
      </DocsBody>
    </DocsPage>
  );
}

export function PageView({ page }: { page: DocPage }) {
  return (
    <Suspense>
      <Content page={page} />
    </Suspense>
  );
}
