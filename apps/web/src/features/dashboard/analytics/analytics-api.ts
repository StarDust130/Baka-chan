export type ConversationSummary = {
  id: string;
  organization_id: string;
  agent_id: string;
  agent_name: string;
  agent_version: number;
  model: string | null;
  voice: string | null;
  language: string;
  started_at: string;
  connected_at: string | null;
  ended_at: string | null;
  duration_ms: number | null;
  status: string;
  termination_reason: string | null;
  transcript_complete: boolean;
  content_truncated: boolean;
  recording_status: string;
  recording_consented: boolean;
  recording_mime_type: string | null;
  recording_size: number | null;
  recording_duration_ms: number | null;
};

export type Transcript = {
  sequence: number;
  timestamp?: string;
  speaker: string;
  text: string;
  turn_id?: string | null;
  response_id?: string | null;
  delivery?: string;
};

export type CallEvent = {
  type: string;
  timestamp?: string;
  [key: string]: unknown;
};

export type ConversationDetails = ConversationSummary & {
  transcripts: Transcript[];
  events: CallEvent[];
  facts: Record<string, unknown>;
  outcome: Record<string, unknown>;
  metrics: Record<string, unknown>;
};

export type ConversationPage = {
  items: ConversationSummary[];
  next_offset: number | null;
};

export type SignedPlayback = { url: string; expires_in: number };
export type GetToken = (options?: { skipCache?: boolean }) => Promise<string | null>;

export async function conversationRequest<T>(
  apiBase: string,
  path: string,
  getToken: GetToken,
  signal: AbortSignal,
): Promise<T> {
  const endpoint = `${apiBase.replace(/\/+$/, "")}/api/v1/conversations${path}`;
  for (let attempt = 0; attempt < 2; attempt++) {
    signal.throwIfAborted();
    const token = await getToken(attempt ? { skipCache: true } : undefined);
    signal.throwIfAborted();
    if (!token) throw new Error("Your session has expired. Please sign in again.");
    const response = await fetch(endpoint, {
      headers: { Authorization: `Bearer ${token}`, Accept: "application/json" },
      cache: "no-store",
      signal,
    });
    if (response.status === 401 && attempt === 0) continue;
    if (response.ok) return (await response.json()) as T;
    if (response.status === 401) throw new Error("Your session has expired. Please sign in again.");
    if (response.status === 403) throw new Error("You do not have access to this conversation.");
    if (response.status === 404) throw new Error("This conversation or recording is no longer available.");
    if (response.status === 429) throw new Error("Too many requests. Please try again shortly.");
    throw new Error(`Could not load conversation data (${response.status}). Please retry.`);
  }
  throw new Error("Your session has expired. Please sign in again.");
}

export const DEMO_ORGANIZATION = "authenticated-aangan-demo";
export const HISTORY_CAP = 500;
export const DETAIL_CAP = 24;
export type AnalyticsData = {
  calls: ConversationSummary[];
  details: ConversationDetails[];
  historyCapped: boolean;
  detailAttempted: number;
  detailFailed: number;
};

export async function loadAnalytics(apiBase: string, getToken: GetToken, signal: AbortSignal, start: number, end: number): Promise<AnalyticsData> {
  const all = new Map<string, ConversationSummary>();
  let offset: number | null = 0;
  let scanned = 0;
  let historyCapped = false;
  while (offset !== null && scanned < HISTORY_CAP) {
    const page: ConversationPage = await conversationRequest<ConversationPage>(apiBase, `?limit=100&offset=${offset}`, getToken, signal);
    scanned += page.items.length;
    for (const call of page.items) {
      const at = Date.parse(call.started_at);
      if (call.organization_id === DEMO_ORGANIZATION && at >= start && at < end) all.set(call.id, call);
    }
    if (page.items.some(call => Date.parse(call.started_at) < start)) break;
    const next: number | null = page.next_offset;
    if (next !== null && (next <= offset || !page.items.length)) throw new Error("Unexpected history pagination. Refresh to retry.");
    offset = next;
    if (scanned >= HISTORY_CAP && offset !== null) historyCapped = true;
  }
  const calls = [...all.values()].sort((a,b) => Date.parse(b.started_at)-Date.parse(a.started_at));
  const targets = calls.filter(c => c.ended_at !== null).slice(0, DETAIL_CAP);
  const details: ConversationDetails[] = [];
  let detailFailed = 0;
  // Limit fan-out; never request every call's full transcript for analytics.
  for (let i=0; i<targets.length; i+=4) {
    signal.throwIfAborted();
    const results = await Promise.allSettled(targets.slice(i,i+4).map(c => conversationRequest<ConversationDetails>(apiBase, `/${encodeURIComponent(c.id)}`, getToken, signal)));
    signal.throwIfAborted();
    for (const result of results) {
      if (result.status === "fulfilled" && result.value.organization_id === DEMO_ORGANIZATION) details.push(result.value);
      else detailFailed++;
    }
  }
  return {calls, details, historyCapped, detailAttempted:targets.length, detailFailed};
}
