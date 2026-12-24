import type * as PageTree from 'fumadocs-core/page-tree';
import { appName } from './shared';

export const pages: DocPage[] = __BEVM_PAGES__;

export function findPage(slug: string) {
  return pages.find((page) => page.slug === slug);
}

/** The sidebar, built from the same list as the routes. */
export const pageTree: PageTree.Root = {
  name: appName,
  children: pages.flatMap((page, index): PageTree.Node[] => {
    const item: PageTree.Item = { type: 'page', name: page.slug ? page.title : 'Overview', url: page.url };
    const opensGroup = page.group && page.group !== pages[index - 1]?.group;
    return opensGroup ? [{ type: 'separator', name: page.group }, item] : [item];
  }),
};
