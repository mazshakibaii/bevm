import defaultMdxComponents from 'fumadocs-ui/mdx';
import type { MDXComponents } from 'mdx/types';
import { CallFlow, LayerMap, OutcomeMap, TransactionFlow } from './diagrams';
import { Hero } from './home';
import { Src } from './source';

export function getMDXComponents() {
  return {
    ...defaultMdxComponents,
    CallFlow,
    LayerMap,
    OutcomeMap,
    TransactionFlow,
    Hero,
    Src,
  } satisfies MDXComponents;
}

declare global {
  type MDXProvidedComponents = ReturnType<typeof getMDXComponents>;
}
