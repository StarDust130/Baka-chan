import { Studio } from "../../../features/dashboard/studio/studio";

export default async function Page({ searchParams }: { searchParams: Promise<{ agent?: string }> }) {
  const { agent } = await searchParams;
  return <Studio mode="playground" agentId={agent} />;
}
