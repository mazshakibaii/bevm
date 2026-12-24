import { createFileRoute } from '@tanstack/react-router';
import { pageHead, pageLoader, PageView } from '@/lib/page';

export const Route = createFileRoute('/_docs/$slug')({
  component: Page,
  loader: ({ params }) => pageLoader(params.slug),
  head: ({ loaderData }) => pageHead(loaderData),
});

function Page() {
  return <PageView page={Route.useLoaderData()} />;
}
