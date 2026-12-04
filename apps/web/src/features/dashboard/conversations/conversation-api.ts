export type ConversationChannel = "browser" | "phone";

export type ConversationSummary = {
  id: string;
  channel?: ConversationChannel;
  direction?: string | null;
  masked_caller?: string | null;
  organization_id: string;
  agent_id: string;
  agent_name: string;
  business_outcome?: string | null;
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
  transcription_status?: "completed" | "unreliable" | "failed";
  recording_start_ms?: number;
  recording_end_ms?: number;
};

export type CallEvent = {
  type: string;
  timestamp?: string;
  [key: string]: unknown;
};

export type ConversationDetails = ConversationSummary & {
  consent_at?: string | null;
  consent_source?: string | null;
  consent_disclosure_version?: string | null;
  transcripts: Transcript[];
  events: CallEvent[];
  facts: Record<string, unknown>;
  outcome: Record<string, unknown>;
  metrics: Record<string, unknown>;
};

export type ConversationPage = {
  totals?: {
    calls: number;
    completed: number;
    duration_ms: number | null;
    playable_recordings: number;
  };
  items: ConversationSummary[];
  next_offset: number | null;
};

export type SignedPlayback = { url: string; expires_in: number };
export type GetToken = (options?: {
  skipCache?: boolean;
}) => Promise<string | null>;

export class ConversationRequestError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

export async function conversationRequest<T>(
  apiBase: string,
  path: string,
  getToken: GetToken,
  signal: AbortSignal,
  observeResponse?: (response: Response, elapsedMs: number) => void,
): Promise<T> {
  const base = apiBase.trim().replace(/\/+$/, "");
  if (!base)
    throw new Error(
      "The API URL is not configured. Set NEXT_PUBLIC_BAKA_API_URL and restart the web app.",
    );
  const endpoint = `${base}/api/v1/conversations${path}`;
  for (let attempt = 0; attempt < 2; attempt++) {
    signal.throwIfAborted();
    const token = await getToken(attempt ? { skipCache: true } : undefined);
    signal.throwIfAborted();
    if (!token)
      throw new ConversationRequestError(
        "Your session has expired. Please sign in again.",
        401,
      );
    const requestedAt = observeResponse ? performance.now() : 0;
    let response: Response;
    try {
      response = await fetch(endpoint, {
        headers: {
          Authorization: `Bearer ${token}`,
          Accept: "application/json",
        },
        cache: "no-store",
        signal,
      });
    } catch (error) {
      if (signal.aborted) throw error;
      throw new Error(
        "Could not reach the Baka-chan API. Check that it is running and NEXT_PUBLIC_BAKA_API_URL is correct.",
      );
    }
    if (response.status === 401 && attempt === 0) continue;
    if (response.ok) {
      observeResponse?.(response, performance.now() - requestedAt);
      return (await response.json()) as T;
    }
    if (response.status === 401)
      throw new ConversationRequestError(
        "Your session has expired. Please sign in again.",
        401,
      );
    if (response.status === 403)
      throw new ConversationRequestError(
        "You do not have access to this conversation.",
        403,
      );
    if (response.status === 404 && path.startsWith("?"))
      throw new ConversationRequestError(
        "The conversation history endpoint returned 404. Check that the API is running the current version.",
        404,
      );
    if (response.status === 404 && path.startsWith("/analytics"))
      throw new ConversationRequestError(
        "The analytics endpoint returned 404. Check that the API is running the current version.",
        404,
      );
    if (response.status === 404)
      throw new ConversationRequestError(
        "This conversation or recording is no longer available.",
        404,
      );
    if (response.status === 429)
      throw new Error("Too many requests. Please try again shortly.");
    throw new Error(
      `Could not load conversation data (${response.status}). Please retry.`,
    );
  }
  throw new ConversationRequestError(
    "Your session has expired. Please sign in again.",
    401,
  );
}
