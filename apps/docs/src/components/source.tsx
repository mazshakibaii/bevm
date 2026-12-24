import type { ReactNode } from 'react';
import { repo, sourceCommit } from '@/lib/shared';

/** A link to a file in the BEVM repository, pinned to the revision these pages describe. */
export function Src({ path, children }: { path: string; children?: ReactNode }) {
  const kind = path.endsWith('/') ? 'tree' : 'blob';
  return <a href={`${repo}/${kind}/${sourceCommit}/${path.replace(/\/$/, '')}`}>{children ?? <code>{path}</code>}</a>;
}
