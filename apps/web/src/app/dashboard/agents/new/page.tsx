import { Studio } from "../../../../features/dashboard/studio/studio";

export default async function Page({ searchParams }: { searchParams: Promise<{ template?: string }> }) {
  const { template } = await searchParams;
  return <Studio mode="builder" template={template} />;
}
