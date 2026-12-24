import { createFileRoute, Outlet } from '@tanstack/react-router';
import { DocsLayout } from 'fumadocs-ui/layouts/docs';
import { baseOptions } from '@/lib/layout.shared';
import { pageTree } from '@/lib/pages';

export const Route = createFileRoute('/_docs')({
  component: Layout,
});

function Layout() {
  return (
    <DocsLayout {...baseOptions()} tree={pageTree}>
      <Outlet />
    </DocsLayout>
  );
}
