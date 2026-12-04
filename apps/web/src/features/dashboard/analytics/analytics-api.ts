import {
  conversationRequest,
  type ConversationSummary,
  type GetToken,
} from "../conversations/conversation-api";

export const DEMO_ORGANIZATION = "authenticated-aangan-demo";
export type AnalyticsCall = ConversationSummary & {
  metrics: Record<string, unknown>;
  outcome: Record<string, unknown>;
};

type AnalyticsResponse = {
  calls: AnalyticsCall[];
  history_capped: boolean;
};

export type AnalyticsData = AnalyticsResponse & {
  requestMs: number | null;
  serverMs: number | null;
};

export async function loadAnalytics(
  apiBase: string,
  getToken: GetToken,
  signal: AbortSignal,
  start: number,
  end: number,
  channel = "",
): Promise<AnalyticsData> {
  const bounds = new URLSearchParams({
    start: new Date(start).toISOString(),
    end: new Date(end).toISOString(),
  });
  if (channel) bounds.set("channel", channel);
  let requestMs: number | null = null;
  let serverMs: number | null = null;
  const result = await conversationRequest<AnalyticsResponse>(
    apiBase,
    `/analytics?${bounds}`,
    getToken,
    signal,
    (response, elapsedMs) => {
      requestMs = elapsedMs;
      const app = /(?:^|,)\s*app;\s*dur=(\d+(?:\.\d+)?)/.exec(
        response.headers.get("Server-Timing") ?? "",
      );
      if (app) serverMs = Number(app[1]);
    },
  );
  return { ...result, requestMs, serverMs };
}
