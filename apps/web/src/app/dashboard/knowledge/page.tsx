import { Studio } from "../../../features/dashboard/studio/studio";

export default async function Page({
  searchParams,
}: {
  searchParams: Promise<{ agent?: string; setup?: string }>;
}) {
  const { agent, setup } = await searchParams;
  return <Studio mode="knowledge" agentId={agent} setup={setup === "1"} />;
}
