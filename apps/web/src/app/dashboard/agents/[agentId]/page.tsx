import { Studio } from "../../../../features/dashboard/studio/studio";

export default async function Page({
  params,
  searchParams,
}: {
  params: Promise<{ agentId: string }>;
  searchParams: Promise<{ created?: string }>;
}) {
  const { agentId } = await params;
  return (
    <Studio
      mode="builder"
      agentId={agentId}
      created={(await searchParams).created === "1"}
    />
  );
}
