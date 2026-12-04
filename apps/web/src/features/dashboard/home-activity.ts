import "server-only";

import {
  conversationRequest,
  type ConversationPage,
} from "./conversations/conversation-api";
import { DEMO_ORGANIZATION } from "./analytics/analytics-api";

type AgentOverview = {
  agents: { id: string; draft: { name: string }; updated_at: string }[];
  versions: { agent_id: string }[];
  usage: { used: number };
};

export async function loadHomeActivity(
  token: string | null,
  orgId?: string | null,
) {
  const base = process.env.NEXT_PUBLIC_BAKA_API_URL?.trim().replace(/\/+$/, "");
  if (!base || !token) return { agents: null, calls: null, demo: null };
  const signal = AbortSignal.timeout(5000);
  const history = (query: string) =>
    conversationRequest<ConversationPage>(
      base,
      query,
      async () => token,
      signal,
    );

  const [agents, calls] = await Promise.all([
    orgId
      ? fetch(`${base}/api/v1/agents/overview`, {
          headers: { Authorization: `Bearer ${token}` },
          cache: "no-store",
          signal,
        })
          .then(async (response) =>
            response.ok ? ((await response.json()) as AgentOverview) : null,
          )
          .catch(() => null)
      : null,
    history("?limit=4").catch(() => null),
  ]);

  const isDemo = (call: ConversationPage["items"][number]) =>
    call.organization_id === DEMO_ORGANIZATION && call.ended_at !== null;
  let demo = calls?.items.find(isDemo) ?? null;
  if (!demo && calls?.next_offset != null) {
    const matches = await history("?q=Asha&limit=25").catch(() => null);
    demo = matches?.items.find(isDemo) ?? null;
  }
  return { agents, calls, demo };
}
