"use client";

import Image from "next/image";
import Link from "next/link";
import { useAuth } from "@clerk/nextjs";
import { useSearchParams } from "next/navigation";
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  X,
  Clock3,
  FileText,
  Headphones,
  PhoneCall,
  Monitor,
  RefreshCw,
  Search,
  AlertCircle,
  Circle,
  SlidersHorizontal,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import {
  conversationRequest,
  ConversationRequestError,
  type ConversationDetails,
  type ConversationSummary,
  type ConversationPage,
  type GetToken,
} from "./conversation-api";
import {
  RecordingPlayer,
  TranscriptPanel,
  useRecordingReview,
} from "./recording-review";

const PAGE_SIZE = 25;
const COLUMNS = [
  "Agent",
  "Channel",
  "Date",
  "Duration",
  "Status",
  "Outcome",
  "Recording",
];
const TABS = ["Transcript", "Customer", "Performance", "Events"] as const;
type Tab = (typeof TABS)[number];

const DETAIL_CACHE_LIMIT = 8;
const DETAIL_CACHE_MS = 30_000;
const CALL_ID = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
type Resource<T> = {
  path: string | null;
  revision: number;
  pending: boolean;
  data?: T;
  error?: string;
};

function useResource<T>(
  apiBase: string,
  path: string | null,
  revision: number,
  getToken: GetToken,
  cacheDetails = false,
): Resource<T> {
  const [cache] = useState(
    () => new Map<string, { data: T; fetchedAt: number; revision: number }>(),
  );
  const [result, setResult] = useState<Resource<T>>({
    path: null,
    revision: 0,
    pending: false,
  });

  useEffect(() => {
    if (path === null) return;
    const cached = cache.get(path);
    const controller = new AbortController();
    let disposed = false;
    const timer = window.setTimeout(() => controller.abort("timeout"), 20_000);
    const cacheHit =
      cached &&
      revision === cached.revision &&
      Date.now() - cached.fetchedAt < DETAIL_CACHE_MS;
    void Promise.resolve()
      .then(() =>
        cacheHit
          ? cached.data
          : conversationRequest<T>(apiBase, path, getToken, controller.signal),
      )
      .then((data) => {
        if (controller.signal.aborted) return;
        if (cacheDetails && !cacheHit) {
          cache.delete(path);
          cache.set(path, { data, fetchedAt: Date.now(), revision });
          const oldest = cache.keys().next().value;
          if (cache.size > DETAIL_CACHE_LIMIT && oldest !== undefined)
            cache.delete(oldest);
        }
        setResult({ path, revision, data, pending: false });
      })
      .catch((error: unknown) => {
        const timedOut = controller.signal.reason === "timeout";
        if (disposed || (controller.signal.aborted && !timedOut)) return;
        const accessLost =
          error instanceof ConversationRequestError &&
          [401, 403, 404].includes(error.status);
        if (accessLost) cache.clear();
        setResult((current) => ({
          path,
          revision,
          pending: false,
          data:
            !accessLost && (!cacheDetails || current.path === path)
              ? current.data
              : undefined,
          error: timedOut
            ? "The request timed out. Please retry."
            : errorMessage(error),
        }));
      })
      .finally(() => window.clearTimeout(timer));
    return () => {
      disposed = true;
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [apiBase, path, revision, getToken, cache, cacheDetails]);

  if (path === null) return { path, revision, pending: false };
  if (result.path === path && result.revision === revision) return result;
  return {
    path: result.path,
    revision,
    pending: true,
    data: cacheDetails && result.path !== path ? undefined : result.data,
  };
}

function errorMessage(error: unknown) {
  return error instanceof Error
    ? error.message
    : "Something went wrong. Please retry.";
}

function titleCase(value: string) {
  return value
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}
function duration(ms: number | null | undefined) {
  if (typeof ms !== "number" || !Number.isFinite(ms) || ms < 0) return "—";
  const s = Math.floor(ms / 1000);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}
function dateTime(value: string | null | undefined, short = false) {
  if (!value) return "—";
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return "—";
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    ...(short ? {} : { year: "numeric" }),
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}
function relativeTime(timestamp: string | undefined, start: string) {
  if (!timestamp) return "—";
  const elapsed = Date.parse(timestamp) - Date.parse(start);
  return duration(elapsed);
}
function isPlayable(status: string) {
  return status === "available" || status === "partial";
}
function tone(status: string) {
  if (["completed", "available", "delivered", "confirmed"].includes(status))
    return "good";
  if (["failed", "error", "rejected"].includes(status)) return "bad";
  if (
    [
      "active",
      "pending",
      "partial",
      "stale",
      "interrupted",
      "unconfirmed",
    ].includes(status)
  )
    return "warn";
  return "neutral";
}
function Status({ value }: { value: string }) {
  return (
    <span className="cl-status" data-tone={tone(value)}>
      <i aria-hidden="true" />
      {titleCase(value)}
    </span>
  );
}
function Outcome({ value }: { value: string | null | undefined }) {
  if (!value) return <>—</>;
  const appearance: Record<string, { emoji: string; tone: string }> = {
    qualified: { emoji: "✅", tone: "good" },
    ineligible: { emoji: "❌", tone: "bad" },
    declined: { emoji: "🚫", tone: "bad" },
    incomplete: { emoji: "⏳", tone: "warn" },
    callback_requested: { emoji: "📞", tone: "warn" },
    transfer_requested: { emoji: "📞", tone: "warn" },
    wrong_person: { emoji: "👤", tone: "neutral" },
    completed: { emoji: "✔️", tone: "good" },
  };
  const display = appearance[value] ?? { emoji: "📋", tone: "neutral" };
  return <span className="cl-outcome" data-tone={display.tone}><span aria-hidden="true">{display.emoji}</span> {titleCase(value)}</span>;
}
function Panel({
  children,
  title,
  action,
}: {
  children: ReactNode;
  title: string;
  action?: ReactNode;
}) {
  return (
    <section className="cl-panel">
      <div className="cl-panel-heading">
        <h3>{title}</h3>
        {action}
      </div>
      {children}
    </section>
  );
}
function Notice({
  children,
  onRetry,
}: {
  children: ReactNode;
  onRetry?: () => void;
}) {
  return (
    <div className="cl-notice" role="alert">
      <AlertCircle size={17} aria-hidden="true" />
      <div>{children}</div>
      {onRetry && (
        <button className="cl-button" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  );
}
function Empty({
  title,
  text,
  children,
  illustrated = false,
}: {
  title: string;
  text: string;
  children?: ReactNode;
  illustrated?: boolean;
}) {
  return (
    <div className="cl-empty">
      {illustrated ? (
        <Image
          src="/static/conversation-review.png"
          alt=""
          width={112}
          height={112}
        />
      ) : (
        <span className="cl-empty-icon">
          <FileText size={23} aria-hidden="true" />
        </span>
      )}
      <h3>{title}</h3>
      <p>{text}</p>
      {children}
    </div>
  );
}
function Loading({ detail = false }: { detail?: boolean }) {
  if (!detail)
    return (
      <div role="status">
        <span className="sr-only">Loading call history</span>
        <table className="cl-table cl-table-loading" aria-hidden="true">
          <thead>
            <tr>
              {COLUMNS.map((label) => (
                <th key={label}>{label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {Array.from({ length: 5 }, (_, index) => (
              <tr key={index}>
                {COLUMNS.map((label) => (
                  <td key={label}>
                    <i />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  return (
    <div className="cl-skeleton" role="status">
      <span className="sr-only">Loading conversation details</span>
      {Array.from({ length: 4 }, (_, index) => (
        <i key={index} aria-hidden="true" />
      ))}
    </div>
  );
}

function Field({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="cl-field">
      <dt>{label}</dt>
      <dd>{value ?? "—"}</dd>
    </div>
  );
}
function Value({ value }: { value: unknown }) {
  if (value === null || value === undefined || value === "")
    return <span className="cl-muted">—</span>;
  if (typeof value === "boolean") return <>{value ? "Yes" : "No"}</>;
  if (typeof value === "number" || typeof value === "string")
    return <>{String(value)}</>;
  if (Array.isArray(value))
    return value.length ? (
      <ul className="cl-value-list">
        {value.map((item, index) => (
          <li key={index}>
            <Value value={item} />
          </li>
        ))}
      </ul>
    ) : (
      <span className="cl-muted">None</span>
    );
  if (typeof value === "object")
    return (
      <dl className="cl-nested">
        {Object.entries(value).map(([key, entry]) => (
          <Field
            key={key}
            label={titleCase(key)}
            value={<Value value={entry} />}
          />
        ))}
      </dl>
    );
  return <span className="cl-muted">—</span>;
}
function Entries({ data }: { data: Record<string, unknown> }) {
  return Object.keys(data).length ? (
    <dl className="cl-fields">
      {Object.entries(data).map(([key, value]) => (
        <Field
          key={key}
          label={titleCase(key)}
          value={<Value value={value} />}
        />
      ))}
    </dl>
  ) : (
    <p className="cl-muted cl-inset">No information recorded.</p>
  );
}

function Channel({ call }: { call: ConversationSummary }) {
  const phone = call.channel === "phone";
  const Icon = phone ? PhoneCall : Monitor;
  return (
    <span className="cl-channel">
      <Icon size={14} aria-hidden="true" />
      {phone ? "Phone" : "Browser"}
    </span>
  );
}

function Overview({ call }: { call: ConversationDetails }) {
  return (
    <div className="cl-detail-stack">
      <Panel title="Call information">
        <dl className="cl-fields">
          <Field
            label="Call ID"
            value={<span className="cl-mono">{call.id}</span>}
          />
          <Field label="Agent" value={call.agent_name} />
          <Field label="Channel" value={<Channel call={call} />} />
          {call.channel === "phone" && (
            <>
              <Field
                label="Direction"
                value={titleCase(call.direction ?? "inbound")}
              />
              <Field label="Caller" value={call.masked_caller ?? "—"} />
              <Field
                label="Recording consent"
                value={
                  call.consent_at ? dateTime(call.consent_at) : "Unverified"
                }
              />
              {call.consent_disclosure_version && (
                <Field
                  label="Disclosure version"
                  value={call.consent_disclosure_version}
                />
              )}
            </>
          )}
          <Field label="Agent version" value={call.agent_version} />
          <Field
            label="Agent ID"
            value={<span className="cl-mono">{call.agent_id}</span>}
          />
          <Field
            label="Workspace scope"
            value={<span className="cl-mono">{call.organization_id}</span>}
          />
          <Field label="Status" value={<Status value={call.status} />} />
          <Field
            label="Termination reason"
            value={
              call.termination_reason ? titleCase(call.termination_reason) : "—"
            }
          />
          <Field label="Started" value={dateTime(call.started_at)} />
          <Field label="Connected" value={dateTime(call.connected_at)} />
          <Field label="Ended" value={dateTime(call.ended_at)} />
          <Field label="Duration" value={duration(call.duration_ms)} />
          <Field label="Model" value={call.model} />
          <Field label="Voice" value={call.voice} />
          <Field label="Language" value={call.language} />
          <Field
            label="Transcript complete"
            value={call.transcript_complete ? "Yes" : "Not confirmed"}
          />
          <Field
            label="Content truncated"
            value={call.content_truncated ? "Yes" : "No"}
          />
          <Field
            label="Recording consent"
            value={call.recording_consented ? "Recorded" : "Not recorded"}
          />
          <Field label="Recording format" value={call.recording_mime_type} />
        </dl>
      </Panel>
      <Panel title="Observed metrics">
        <Entries data={call.metrics} />
      </Panel>
    </div>
  );
}
function CollectedData({ call }: { call: ConversationDetails }) {
  return (
    <div className="cl-detail-stack">
      <Panel title="Conversation outcome">
        <Entries data={call.outcome} />
      </Panel>
      <Panel title="Collected information">
        {Object.keys(call.facts).length ? (
          <dl className="cl-fields">
            {Object.entries(call.facts).map(([key, fact]) => {
              const structured =
                fact && typeof fact === "object" && !Array.isArray(fact)
                  ? (fact as Record<string, unknown>)
                  : null;
              return (
                <Field
                  key={key}
                  label={titleCase(key)}
                  value={
                    structured && "value" in structured ? (
                      <div className="cl-fact">
                        <Value value={structured.value} />
                        {typeof structured.confirmed === "boolean" && (
                          <Status
                            value={
                              structured.confirmed ? "confirmed" : "unconfirmed"
                            }
                          />
                        )}
                      </div>
                    ) : (
                      <Value value={fact} />
                    )
                  }
                />
              );
            })}
          </dl>
        ) : (
          <p className="cl-muted cl-inset">
            No structured facts were collected.
          </p>
        )}
      </Panel>
    </div>
  );
}
function Events({ call }: { call: ConversationDetails }) {
  const start = call.connected_at ?? call.started_at;
  return (
    <Panel
      title="Execution timeline"
      action={<span className="cl-muted">{call.events.length} events</span>}
    >
      {!call.events.length ? (
        <Empty title="No events" text="No execution events were captured." />
      ) : (
        <ol className="cl-events">
          {call.events.map((event, index) => {
            const { type, timestamp, ...metadata } = event;
            return (
              <li key={`${timestamp}-${index}`}>
                <span className="cl-event-dot" aria-hidden="true">
                  <Circle size={11} />
                </span>
                <div className="cl-event-body">
                  <div className="cl-message-meta">
                    <strong>{titleCase(type)}</strong>
                    <time>{relativeTime(timestamp, start)}</time>
                    {typeof metadata.accepted === "boolean" && (
                      <Status
                        value={metadata.accepted ? "confirmed" : "rejected"}
                      />
                    )}
                  </div>
                  {typeof metadata.name === "string" && (
                    <p>{titleCase(metadata.name)}</p>
                  )}
                  {Object.keys(metadata).length > 0 && (
                    <details>
                      <summary>Event details</summary>
                      <Entries data={metadata} />
                    </details>
                  )}
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </Panel>
  );
}
function Metric({
  label,
  value,
  children,
}: {
  label: string;
  value: string;
  children?: ReactNode;
}) {
  return (
    <div className="cl-metric">
      <span>{label}</span>
      <strong>{value}</strong>
      {children}
    </div>
  );
}
function ms(value: unknown) {
  return typeof value === "number" && Number.isFinite(value)
    ? `${(value / 1000).toFixed(2)}s`
    : "—";
}

function Performance({ call }: { call: ConversationDetails }) {
  const observations = call.metrics.response_observations;
  const points = Array.isArray(observations)
    ? observations.flatMap((row) =>
        row &&
        typeof row.turn_number === "number" &&
        typeof row.response_latency_ms === "number" &&
        Number.isFinite(row.response_latency_ms) &&
        row.response_latency_ms >= 0
          ? [{ turn: row.turn_number, latency: row.response_latency_ms }]
          : [],
      )
    : [];
  const maximum = Math.max(1, ...points.map(({ latency }) => latency));
  return (
    <Panel title="Backend response latency">
      {points.length ? (
        <ol className="cl-latency">
          {points.map(({ turn, latency }, index) => (
            <li key={index}>
              <span>Turn {turn}</span>
              <span className="cl-latency-track" aria-hidden="true">
                <span style={{ width: `${(latency / maximum) * 100}%` }} />
              </span>
              <strong>{ms(latency)}</strong>
            </li>
          ))}
        </ol>
      ) : (
        <p className="cl-muted">
          Per-turn latency was not captured for this call.
        </p>
      )}
    </Panel>
  );
}

function CallSheet({
  children,
  onClose,
  callId,
}: {
  children: ReactNode;
  onClose: () => void;
  callId: string | null;
}) {
  const sheet = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = sheet.current;
    if (!dialog) return;
    if (callId) {
      if (!dialog.open) dialog.showModal();
      dialog.scrollTo(0, 0);
    } else if (dialog.open) {
      dialog.close();
    }
  }, [callId]);

  function close() {
    sheet.current?.close();
    onClose();
  }

  return (
    <dialog
      ref={sheet}
      id="call-review"
      className="cl-sheet"
      aria-labelledby="cl-sheet-title"
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget) close();
      }}
    >
      <div className="cl-sheet-content">
        <header className="cl-sheet-bar">
          <h2 id="cl-sheet-title">Call details</h2>
          <button
            className="cl-icon-button"
            aria-label="Close call details"
            onClick={close}
          >
            <X size={20} aria-hidden="true" />
          </button>
        </header>
        {children}
      </div>
    </dialog>
  );
}

function CallDetail({
  call,
  apiBase,
  getToken,
  onRefresh,
  refreshing,
}: {
  call: ConversationDetails;
  apiBase: string;
  getToken: GetToken;
  onRefresh: () => void;
  refreshing: boolean;
}) {
  const [tab, setTab] = useState<Tab>("Transcript");
  const [technical, setTechnical] = useState(false);
  const review = useRecordingReview();
  const outcome = call.outcome.result;
  return (
    <div className="cl-detail-stack">
      <header className="cl-detail-header">
        <div className="cl-detail-title">
          <span className="cl-agent-icon">
            <PhoneCall size={19} aria-hidden="true" />
          </span>
          <div>
            <h2>{call.agent_name}</h2>
            <p className="cl-detail-context">
              <Channel call={call} />
              <span>{dateTime(call.started_at)}</span>
            </p>
          </div>
        </div>
        <div className="cl-detail-actions">
          <Status value={call.status} />
          <button
            className="cl-icon-button"
            aria-label="Refresh call details"
            disabled={refreshing}
            onClick={onRefresh}
          >
            <RefreshCw size={16} />
          </button>
        </div>
      </header>
      <div className="cl-detail-metrics">
        <Metric label="Duration" value={duration(call.duration_ms)} />
        <Metric
          label="Business outcome"
          value={
            typeof outcome === "string" && outcome ? titleCase(outcome) : "—"
          }
        />
        <Metric
          label="Average backend response"
          value={ms(call.metrics.average_response_latency_ms)}
        />
      </div>
      <RecordingPlayer
        call={call}
        apiBase={apiBase}
        getToken={getToken}
        review={review}
      />
      <div className="cl-tabs" aria-label="Conversation sections">
        {TABS.map((name) => (
          <button
            key={name}
            type="button"
            aria-pressed={tab === name}
            onClick={() => setTab(name)}
          >
            {name}
          </button>
        ))}
      </div>
      {tab === "Transcript" ? (
        <TranscriptPanel call={call} review={review} />
      ) : tab === "Customer" ? (
        <CollectedData call={call} />
      ) : tab === "Performance" ? (
        <Performance call={call} />
      ) : (
        <Events call={call} />
      )}
      <details
        className="cl-technical"
        onToggle={(event) => setTechnical(event.currentTarget.open)}
      >
        <summary>Technical details</summary>
        {technical && <Overview call={call} />}
      </details>
    </div>
  );
}

const STATUSES = [
  "completed",
  "failed",
  "disconnected",
  "started",
  "connected",
];
const RECORDINGS = [
  "playable",
  "available",
  "partial",
  "pending",
  "unavailable",
  "failed",
];

function dateBoundary(date: string, includeDay = false) {
  const boundary = new Date(`${date}T00:00:00`);
  if (!Number.isFinite(boundary.getTime())) return null;
  if (includeDay) boundary.setDate(boundary.getDate() + 1);
  return boundary.toISOString();
}

function writeSelection(id: string | null) {
  const url = new URL(window.location.href);
  for (const key of ["conversation", "id", "conversationId"])
    url.searchParams.delete(key);
  if (id) url.searchParams.set("conversation", id);
  if (url.href !== window.location.href)
    window.history.pushState(null, "", url);
}

function ComingSoon() {
  return (
    <aside className="cl-coming-soon">
      <picture>
        <source
          media="(prefers-reduced-motion: reduce)"
          srcSet="/static/conversation-review.png"
        />
        <img
          src="/gif/dashboard-gif/conversation-review.gif"
          alt=""
          width="96"
          height="96"
          loading="lazy"
        />
      </picture>
      <div>
        <p className="cl-coming-label">Coming soon</p>
        <h2>Conversation intelligence</h2>
        <p>
          AI call summaries, quality evaluations, sentiment insights and
          advanced outcome analysis.
        </p>
      </div>
    </aside>
  );
}

function ConversationWorkspace({
  apiBase,
  getToken,
}: {
  apiBase: string;
  getToken: GetToken;
}) {
  const searchParams = useSearchParams();
  const linkedId =
    searchParams.get("conversation") ??
    searchParams.get("id") ??
    searchParams.get("conversationId");
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [detailRevision, setDetailRevision] = useState(0);
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [channel, setChannel] = useState("");
  const [recording, setRecording] = useState("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");

  useEffect(() => {
    const timer = window.setTimeout(() => {
      if (query === search.trim()) return;
      setOffset(0);
      setQuery(search.trim());
    }, 260);
    return () => window.clearTimeout(timer);
  }, [search, query]);

  const params = new URLSearchParams({
    limit: String(PAGE_SIZE),
    offset: String(offset),
  });
  const from = dateBoundary(fromDate);
  const until = dateBoundary(toDate, true);
  const invalidDates = Boolean(from && until && from >= until);
  if (query) params.set("q", query);
  if (status) params.set("status", status);
  if (channel) params.set("channel", channel);
  if (recording) params.set("recording", recording);
  if (from && !invalidDates) params.set("started_from", from);
  if (until && !invalidDates) params.set("started_before", until);
  const history = useResource<ConversationPage>(
    apiBase,
    `?${params}`,
    revision,
    getToken,
  );
  const rows = history.data?.items;
  const invalidLink = linkedId !== null && !CALL_ID.test(linkedId);
  const selectedId = invalidLink ? null : (linkedId?.toLowerCase() ?? null);
  const resultOffset = Number(
    new URLSearchParams(history.path ?? "").get("offset") ?? 0,
  );
  const detail = useResource<ConversationDetails>(
    apiBase,
    selectedId ? `/${encodeURIComponent(selectedId)}` : null,
    revision + detailRevision,
    getToken,
    true,
  );
  const review = (
    <>
      {detail.error && <Notice onRetry={refreshDetails}>{detail.error}</Notice>}
      {detail.data && (
        <CallDetail
          key={detail.data.id}
          call={detail.data}
          apiBase={apiBase}
          getToken={getToken}
          onRefresh={refreshDetails}
          refreshing={detail.pending}
        />
      )}
      {!detail.data && detail.pending && <Loading detail />}
    </>
  );
  const totals = history.data?.totals ?? (rows ? {
    calls: rows.length,
    completed: rows.filter((call) => call.status === "completed").length,
    duration_ms: rows.some((call) => call.duration_ms != null)
      ? rows.reduce((sum, call) => sum + (call.duration_ms ?? 0), 0)
      : null,
    playable_recordings: rows.filter((call) => isPlayable(call.recording_status)).length,
  } : undefined);
  const activeFilters = Boolean(
    query || status || channel || recording || from || until,
  );

  function changePage(next: number) {
    setOffset(next);
    writeSelection(null);
  }
  function clearFilters() {
    setOffset(0);
    setSearch("");
    setQuery("");
    setStatus("");
    setChannel("");
    setRecording("");
    setFromDate("");
    setToDate("");
  }
  function refresh() {
    setRevision((value) => value + 1);
  }
  function refreshDetails() {
    setDetailRevision((value) => value + 1);
  }

  return (
    <div className="dashboard-content cl-page">
      <header className="cl-header">
        <div>
          <h1>
            Conversation logs<span>.</span>
          </h1>
          <p>Review recordings, transcripts and outcomes.</p>
        </div>
        <div className="cl-header-actions">
          <Link href="/dashboard/analytics" className="cl-header-link">
            Analytics
          </Link>
          <button
            className="cl-button"
            onClick={refresh}
            disabled={history.pending}
          >
            <RefreshCw size={15} aria-hidden="true" /> Refresh
          </button>
        </div>
      </header>
      <section
        className="cl-summary"
        aria-label={history.data?.totals ? "Totals for matching calls" : "Totals for this page"}
        data-loading={history.pending && !history.data}
        aria-busy={history.pending}
      >
        {rows && !history.data?.totals && <p>Totals for this page</p>}
        <Metric label="Calls" value={totals?.calls.toLocaleString() ?? "—"}>
          <PhoneCall size={16} />
        </Metric>
        <Metric
          label="Completed"
          value={totals?.completed.toLocaleString() ?? "—"}
        >
          <CheckCircle2 size={16} />
        </Metric>
        <Metric
          label="Total Call Duration"
          value={duration(totals?.duration_ms)}
        >
          <Clock3 size={16} />
        </Metric>
        <Metric
          label="Playable Recordings"
          value={totals?.playable_recordings.toLocaleString() ?? "—"}
        >
          <Headphones size={16} />
        </Metric>
      </section>
      <div className="cl-workspace">
        <section
          className="cl-history"
          aria-label="Call history"
          aria-busy={history.pending}
        >
          <div className="cl-history-heading">
            <h2>Call history</h2>
            {history.pending && rows && <span role="status">Updating…</span>}
          </div>
          <div className="cl-filters">
            <label className="cl-search">
              <Search size={16} aria-hidden="true" />
              <input
                type="search"
                maxLength={100}
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Agent, outcome or call ID"
                aria-label="Search call history"
              />
            </label>
            <div className="cl-filter-row">
              <label className="cl-select">
                <select
                  aria-label="Call channel"
                  value={channel}
                  onChange={(event) => {
                    setChannel(event.target.value);
                    setOffset(0);
                    writeSelection(null);
                  }}
                >
                  <option value="">All channels</option>
                  <option value="browser">Browser</option>
                  <option value="phone">Phone</option>
                </select>
              </label>
              <label className="cl-select">
                <select
                  value={status}
                  onChange={(event) => {
                    setStatus(event.target.value);
                    setOffset(0);
                  }}
                  aria-label="Call status"
                >
                  <option value="">All statuses</option>
                  {STATUSES.map((item) => (
                    <option key={item} value={item}>
                      {titleCase(item)}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <details className="cl-date-filter">
              <summary>
                <SlidersHorizontal size={13} aria-hidden="true" /> More filters
                {(from || until || recording) && " · Active"}
              </summary>
              <label className="cl-select">
                <select
                  value={recording}
                  onChange={(event) => {
                    setRecording(event.target.value);
                    setOffset(0);
                  }}
                  aria-label="Recording availability"
                >
                  <option value="">All recordings</option>
                  {RECORDINGS.map((item) => (
                    <option key={item} value={item}>
                      {titleCase(item)}
                    </option>
                  ))}
                </select>
              </label>
              <div className="cl-filter-row">
                <label>
                  From
                  <input
                    type="date"
                    value={fromDate}
                    onChange={(event) => {
                      setFromDate(event.target.value);
                      setOffset(0);
                    }}
                  />
                </label>
                <label>
                  Through
                  <input
                    type="date"
                    value={toDate}
                    onChange={(event) => {
                      setToDate(event.target.value);
                      setOffset(0);
                    }}
                  />
                </label>
              </div>
              {invalidDates && (
                <p role="alert">
                  Choose an end date on or after the start date.
                </p>
              )}
            </details>
            {activeFilters && rows?.length !== 0 && (
              <button
                type="button"
                className="cl-text-action"
                onClick={clearFilters}
              >
                Clear filters
              </button>
            )}
          </div>
          {invalidLink && <Notice>This call link is invalid.</Notice>}
          {history.error && <Notice onRetry={refresh}>{history.error}</Notice>}
          {!rows && !history.error && <Loading />}
          {rows?.length === 0 && (
            <Empty
              illustrated={!activeFilters}
              title={
                activeFilters ? "No matching calls" : "No conversations yet"
              }
              text={
                activeFilters
                  ? "Try another search or date range."
                  : "Start a signed-in call to save its transcript here."
              }
            >
              {activeFilters ? (
                <button
                  type="button"
                  className="cl-button"
                  onClick={clearFilters}
                >
                  Clear filters
                </button>
              ) : (
                <Link className="cl-button" href="/demo/loan-agent">
                  Open voice demo
                </Link>
              )}
            </Empty>
          )}
          {Boolean(rows?.length) && (
            <table className="cl-table" role="table" aria-label="Conversations">
              <thead role="rowgroup">
                <tr role="row">
                  {COLUMNS.map((label) => (
                    <th key={label} scope="col" role="columnheader">
                      {label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody role="rowgroup">
                {rows?.map((call) => (
                  <tr
                    key={call.id}
                    role="row"
                    onClick={(event) => {
                      event.currentTarget
                        .querySelector("button")
                        ?.focus({ preventScroll: true });
                      writeSelection(call.id);
                    }}
                  >
                    <td role="cell">
                      <button
                        className="cl-open-call"
                        aria-haspopup="dialog"
                        onClick={(event) => {
                          event.stopPropagation();
                          writeSelection(call.id);
                        }}
                      >
                        {call.agent_name}
                      </button>
                    </td>
                    <td role="cell">
                      <Channel call={call} />
                    </td>
                    <td role="cell">{dateTime(call.started_at, true)}</td>
                    <td role="cell" data-label="Duration">
                      {duration(call.duration_ms)}
                    </td>
                    <td role="cell">
                      <Status value={call.status} />
                    </td>
                    <td role="cell" data-label="Outcome">
                      <Outcome value={call.business_outcome} />
                    </td>
                    <td role="cell" data-label="Recording">
                      <span className="cl-audio-label">
                        {isPlayable(call.recording_status) && (
                          <Headphones size={14} aria-hidden="true" />
                        )}
                        {titleCase(call.recording_status)}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {history.data && (
            <footer className="cl-pagination">
              <span>
                {rows?.length
                  ? `${resultOffset + 1}–${resultOffset + rows.length}${history.data?.totals ? ` of ${history.data.totals.calls.toLocaleString()}` : ""}`
                  : "No results"}
              </span>
              <div>
                <button
                  className="cl-icon-button"
                  aria-label="Previous page"
                  disabled={!offset || history.pending}
                  onClick={() => changePage(Math.max(0, offset - PAGE_SIZE))}
                >
                  <ChevronLeft size={17} />
                </button>
                <button
                  className="cl-icon-button"
                  aria-label="Next page"
                  disabled={
                    history.data.next_offset === null || history.pending
                  }
                  onClick={() => {
                    if (history.data?.next_offset != null)
                      changePage(history.data.next_offset);
                  }}
                >
                  <ChevronRight size={17} />
                </button>
              </div>
            </footer>
          )}
        </section>
      </div>
      <CallSheet callId={selectedId} onClose={() => writeSelection(null)}>
        <div key={selectedId} className="cl-sheet-body">
          {selectedId && review}
        </div>
      </CallSheet>
      <ComingSoon />
    </div>
  );
}

export function ConversationLogs({ apiBase }: { apiBase: string }) {
  const { isLoaded, isSignedIn, userId, orgId, sessionId, getToken } =
    useAuth();
  if (!isLoaded)
    return (
      <div className="dashboard-content cl-page">
        <Loading />
      </div>
    );
  if (!isSignedIn || !userId)
    return (
      <div className="dashboard-content cl-page">
        <Empty
          title="Sign in to view calls"
          text="Your conversation history is private."
        />
      </div>
    );
  return (
    <ConversationWorkspace
      key={JSON.stringify([userId, orgId, sessionId, apiBase])}
      apiBase={apiBase}
      getToken={getToken}
    />
  );
}
