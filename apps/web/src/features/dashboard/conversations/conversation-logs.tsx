"use client";

import { useAuth } from "@clerk/nextjs";
import {
  Activity, ArrowLeft, AudioLines, CheckCircle2, ChevronLeft, ChevronRight,
  Clock3, Copy, FileText, Headphones, ListFilter, PhoneCall, RefreshCw,
  Search, UserRound, AlertCircle, Circle, ExternalLink,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import {
  conversationRequest,
  type ConversationDetails, type ConversationPage, type ConversationSummary,
  type GetToken, type SignedPlayback, type Transcript,
} from "./conversation-api";

const PAGE_SIZE = 25;
const TABS = ["Transcript", "Overview", "Collected data", "Events"] as const;
type Tab = (typeof TABS)[number];

type Resource<T> = { key: string; data?: T; error?: string };

function useResource<T>(apiBase: string, path: string | null, revision: number, getToken: GetToken) {
  const key = path === null ? "" : `${apiBase}:${path}:${revision}`;
  const [result, setResult] = useState<Resource<T>>({ key: "" });
  useEffect(() => {
    if (path === null) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort("timeout"), 20_000);
    void conversationRequest<T>(apiBase, path, getToken, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setResult({ key, data });
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted && controller.signal.reason !== "timeout") return;
        setResult({ key, error: controller.signal.reason === "timeout" ? "The request timed out. Please retry." : errorMessage(error) });
      })
      .finally(() => window.clearTimeout(timer));
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [apiBase, path, key, getToken]);
  return result.key === key ? result : { key };
}

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "Something went wrong. Please retry.";
}

function titleCase(value: string) {
  return value.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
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
    month: "short", day: "numeric", ...(short ? {} : { year: "numeric" }),
    hour: "numeric", minute: "2-digit",
  }).format(date);
}
function relativeTime(timestamp: string | undefined, start: string) {
  if (!timestamp) return "—";
  const elapsed = Date.parse(timestamp) - Date.parse(start);
  return duration(elapsed);
}
function isPlayable(status: string) { return status === "available" || status === "partial"; }
function tone(status: string) {
  if (["completed", "available", "delivered", "confirmed"].includes(status)) return "good";
  if (["failed", "error", "rejected"].includes(status)) return "bad";
  if (["active", "pending", "partial", "stale", "interrupted", "unconfirmed"].includes(status)) return "warn";
  return "neutral";
}
function Status({ value }: { value: string }) {
  return <span className="cl-status" data-tone={tone(value)}><i aria-hidden="true" />{titleCase(value)}</span>;
}
function Panel({ children, title, action }: { children: ReactNode; title: string; action?: ReactNode }) {
  return <section className="cl-panel"><div className="cl-panel-heading"><h3>{title}</h3>{action}</div>{children}</section>;
}
function Notice({ children, onRetry }: { children: ReactNode; onRetry?: () => void }) {
  return <div className="cl-notice" role="alert"><AlertCircle size={17} aria-hidden="true" /><div>{children}</div>{onRetry && <button className="cl-button" onClick={onRetry}>Retry</button>}</div>;
}
function Empty({ title, text, children }: { title: string; text: string; children?: ReactNode }) {
  return <div className="cl-empty"><span className="cl-empty-icon"><FileText size={23} aria-hidden="true" /></span><h3>{title}</h3><p>{text}</p>{children}</div>;
}
function Loading() {
  return <div className="cl-loading" role="status"><RefreshCw size={16} aria-hidden="true" /> Loading conversations…</div>;
}
function Field({ label, value }: { label: string; value: ReactNode }) {
  return <div className="cl-field"><dt>{label}</dt><dd>{value ?? "—"}</dd></div>;
}
function Value({ value }: { value: unknown }) {
  if (value === null || value === undefined || value === "") return <span className="cl-muted">—</span>;
  if (typeof value === "boolean") return <>{value ? "Yes" : "No"}</>;
  if (typeof value === "number" || typeof value === "string") return <>{String(value)}</>;
  if (Array.isArray(value)) return value.length ? <ul className="cl-value-list">{value.map((item, index) => <li key={index}><Value value={item} /></li>)}</ul> : <span className="cl-muted">None</span>;
  if (typeof value === "object") return <dl className="cl-nested">{Object.entries(value).map(([key, entry]) => <Field key={key} label={titleCase(key)} value={<Value value={entry} />} />)}</dl>;
  return <span className="cl-muted">—</span>;
}
function Entries({ data }: { data: Record<string, unknown> }) {
  return Object.keys(data).length ? <dl className="cl-fields">{Object.entries(data).map(([key, value]) => <Field key={key} label={titleCase(key)} value={<Value value={value} />} />)}</dl> : <p className="cl-muted cl-inset">No information recorded.</p>;
}

function RecordingPlayer({ call, apiBase, getToken }: { call: ConversationDetails; apiBase: string; getToken: GetToken }) {
  const [url, setUrl] = useState<string | null>(null);
  const [expiresAt, setExpiresAt] = useState<number>(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const request = useRef<AbortController | null>(null);
  const audio = useRef<HTMLAudioElement>(null);
  const resumeAt = useRef(0);
  useEffect(() => () => request.current?.abort(), []);

  async function loadRecording() {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    const timeout = window.setTimeout(() => controller.abort("timeout"), 15_000);
    if (audio.current) {
      resumeAt.current = audio.current.currentTime || 0;
      audio.current.pause();
    }
    setBusy(true); setError(null);
    try {
      const signed = await conversationRequest<SignedPlayback>(apiBase, `/${encodeURIComponent(call.id)}/recording`, getToken, controller.signal);
      const link = new URL(signed.url);
      if (link.protocol !== "https:" && !(link.protocol === "http:" && ["localhost", "127.0.0.1", "[::1]"].includes(link.hostname))) throw new Error("Invalid recording URL.");
      if (!controller.signal.aborted) {
        setUrl(link.href);
        setExpiresAt(Date.now() + Math.max(0, signed.expires_in) * 1000);
      }
    } catch (err) {
      if (!controller.signal.aborted || controller.signal.reason === "timeout") setError(controller.signal.reason === "timeout" ? "Playback request timed out." : errorMessage(err));
    } finally {
      window.clearTimeout(timeout);
      if (request.current === controller && (!controller.signal.aborted || controller.signal.reason === "timeout")) setBusy(false);
    }
  }

  return <Panel title="Call recording" action={<Status value={call.recording_status} />}>
    <div className="cl-recording">
      <div className="cl-recording-icon"><AudioLines size={26} aria-hidden="true" /></div>
      <div className="cl-recording-copy"><strong>{isPlayable(call.recording_status) ? "Conversation audio" : "Recording not ready"}</strong><span>{duration(call.recording_duration_ms)}{call.recording_size != null ? ` · ${(call.recording_size / 1024 / 1024).toFixed(2)} MB` : ""} · Private recording</span></div>
      {isPlayable(call.recording_status) && <button className="cl-button" disabled={busy} onClick={() => void loadRecording()}><Headphones size={15} aria-hidden="true" />{busy ? "Loading…" : url ? "Refresh audio" : "Load audio"}</button>}
    </div>
    {call.recording_status === "partial" && <p className="cl-inline-note">This recording is partial; some conversation audio may be missing.</p>}
    {!isPlayable(call.recording_status) && <p className="cl-inline-note">{call.recording_status === "pending" ? "The recording may still be uploading. Refresh this conversation to check again." : "No playable audio is currently available for this call."}</p>}
    {error && <Notice onRetry={() => void loadRecording()}>{error}</Notice>}
    {url && <div className="cl-audio-wrap"><audio key={url} ref={audio} controls preload="metadata" src={url} aria-label="Call recording playback" onLoadedMetadata={() => { const player = audio.current; if (player && resumeAt.current > 0) { try { player.currentTime = Number.isFinite(player.duration) ? Math.min(resumeAt.current, player.duration) : resumeAt.current; } catch { /* Some recordings are not seekable. */ } } }} onError={() => setError(Date.now() >= expiresAt ? "The playback link expired. Refresh audio to continue." : "Audio could not be played. Refresh the link to retry.")} /><a className="cl-text-action" href={url} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer" onClick={(event) => { if (Date.now() >= expiresAt) { event.preventDefault(); void loadRecording(); } }}>Open audio <ExternalLink size={13} aria-hidden="true" /></a><small>Playback links expire after two minutes. Refresh audio if playback or seeking fails.</small></div>}
  </Panel>;
}

function TranscriptPanel({ call }: { call: ConversationDetails }) {
  const [copied, setCopied] = useState(false);
  const [copyError, setCopyError] = useState(false);
  const ordered = useMemo(() => [...call.transcripts].sort((a, b) => a.sequence - b.sequence), [call.transcripts]);
  const start = call.connected_at ?? call.started_at;
  async function copy() {
    try {
      await navigator.clipboard.writeText(ordered.map((item) => `[${relativeTime(item.timestamp, start)}] ${item.speaker === "assistant" ? "Agent" : titleCase(item.speaker)}${item.delivery && item.delivery !== "delivered" ? ` (${item.delivery})` : ""}: ${item.text}`).join("\n\n"));
      setCopied(true); setCopyError(false);
    } catch { setCopyError(true); }
  }
  return <Panel title="Conversation transcript" action={<button className="cl-button" disabled={!ordered.length} onClick={() => void copy()}><Copy size={14} aria-hidden="true" />{copied ? "Copied" : "Copy transcript"}</button>}>
    {(!call.transcript_complete || call.content_truncated) && <div className="cl-inline-note"><AlertCircle size={14} aria-hidden="true" />{call.content_truncated ? "Some captured content was truncated." : "Transcript completeness is not confirmed."}</div>}
    {copyError && <Notice>Could not copy. Select the transcript text to copy it manually.</Notice>}
    {!ordered.length ? <Empty title="No transcript yet" text="No conversation messages are available for this call." /> : <ol className="cl-transcript">{ordered.map((item: Transcript, index) => <li key={`${item.sequence}-${index}`} className="cl-message" data-speaker={item.speaker}><span className="cl-avatar" aria-hidden="true">{item.speaker === "assistant" ? <AudioLines size={17} /> : <UserRound size={17} />}</span><div className="cl-message-body"><div className="cl-message-meta"><strong>{item.speaker === "assistant" ? "Agent" : item.speaker === "user" ? "Caller" : titleCase(item.speaker)}</strong><time>{relativeTime(item.timestamp, start)}</time>{item.delivery && item.delivery !== "delivered" && <Status value={item.delivery} />}</div><p dir="auto">{item.text}</p></div></li>)}</ol>}
  </Panel>;
}

function Overview({ call }: { call: ConversationDetails }) {
  return <div className="cl-detail-stack"><Panel title="Call information"><dl className="cl-fields"><Field label="Call ID" value={<span className="cl-mono">{call.id}</span>} /><Field label="Agent" value={call.agent_name} /><Field label="Agent version" value={call.agent_version} /><Field label="Agent ID" value={<span className="cl-mono">{call.agent_id}</span>} /><Field label="Workspace scope" value={<span className="cl-mono">{call.organization_id}</span>} /><Field label="Status" value={<Status value={call.status} />} /><Field label="Termination reason" value={call.termination_reason ? titleCase(call.termination_reason) : "—"} /><Field label="Started" value={dateTime(call.started_at)} /><Field label="Connected" value={dateTime(call.connected_at)} /><Field label="Ended" value={dateTime(call.ended_at)} /><Field label="Duration" value={duration(call.duration_ms)} /><Field label="Model" value={call.model} /><Field label="Voice" value={call.voice} /><Field label="Language" value={call.language} /><Field label="Transcript complete" value={call.transcript_complete ? "Yes" : "Not confirmed"} /><Field label="Content truncated" value={call.content_truncated ? "Yes" : "No"} /><Field label="Recording consent" value={call.recording_consented ? "Recorded" : "Not recorded"} /><Field label="Recording format" value={call.recording_mime_type} /></dl></Panel><Panel title="Observed metrics"><Entries data={call.metrics} /></Panel></div>;
}
function CollectedData({ call }: { call: ConversationDetails }) {
  return <div className="cl-detail-stack"><Panel title="Conversation outcome"><Entries data={call.outcome} /></Panel><Panel title="Collected information">{Object.keys(call.facts).length ? <dl className="cl-fields">{Object.entries(call.facts).map(([key, fact]) => { const structured = fact && typeof fact === "object" && !Array.isArray(fact) ? fact as Record<string, unknown> : null; return <Field key={key} label={titleCase(key)} value={structured && "value" in structured ? <div className="cl-fact"><Value value={structured.value} />{typeof structured.confirmed === "boolean" && <Status value={structured.confirmed ? "confirmed" : "unconfirmed"} />}</div> : <Value value={fact} />} />; })}</dl> : <p className="cl-muted cl-inset">No structured facts were collected.</p>}</Panel></div>;
}
function Events({ call }: { call: ConversationDetails }) {
  const start = call.connected_at ?? call.started_at;
  return <Panel title="Execution timeline" action={<span className="cl-muted">{call.events.length} events</span>}>{!call.events.length ? <Empty title="No events" text="No execution events were captured." /> : <ol className="cl-events">{call.events.map((event, index) => { const { type, timestamp, ...metadata } = event; return <li key={`${timestamp}-${index}`}><span className="cl-event-dot" aria-hidden="true"><Circle size={11} /></span><div className="cl-event-body"><div className="cl-message-meta"><strong>{titleCase(type)}</strong><time>{relativeTime(timestamp, start)}</time>{typeof metadata.accepted === "boolean" && <Status value={metadata.accepted ? "confirmed" : "rejected"} />}</div>{typeof metadata.name === "string" && <p>{titleCase(metadata.name)}</p>}{Object.keys(metadata).length > 0 && <details><summary>Event details</summary><Entries data={metadata} /></details>}</div></li>; })}</ol>}</Panel>;
}
function Metric({ label, value, children }: { label: string; value: string; children?: ReactNode }) {
  return <div className="cl-metric"><span>{label}</span><strong>{value}</strong>{children}</div>;
}
function ms(value: unknown) { return typeof value === "number" && Number.isFinite(value) ? `${(value / 1000).toFixed(2)}s` : "—"; }

function CallDetail({ call, apiBase, getToken, onBack, onRefresh }: { call: ConversationDetails; apiBase: string; getToken: GetToken; onBack: () => void; onRefresh: () => void }) {
  const [tab, setTab] = useState<Tab>("Transcript");
  const outcome = call.outcome.result;
  return <div className="cl-detail-stack"><header className="cl-detail-header"><div><button className="cl-text-action cl-back" onClick={onBack}><ArrowLeft size={15} /> All conversations</button><div className="cl-detail-title"><span className="cl-agent-icon"><PhoneCall size={19} aria-hidden="true" /></span><div><h2>{call.agent_name}</h2><p>{dateTime(call.started_at)} · v{call.agent_version}</p></div></div></div><div className="cl-detail-actions"><Status value={call.status} /><button className="cl-icon-button" aria-label="Refresh call details" onClick={onRefresh}><RefreshCw size={16} /></button></div></header>
    <div className="cl-detail-metrics"><Metric label="Duration" value={duration(call.duration_ms)} /><Metric label="Messages" value={String(call.transcripts.length)} /><Metric label="Avg. response" value={ms(call.metrics.average_response_latency_ms)} /></div>
    {typeof outcome === "string" && outcome && <div className="cl-outcome"><CheckCircle2 size={17} aria-hidden="true" /><span>Recorded outcome</span><strong>{titleCase(outcome)}</strong></div>}
    <RecordingPlayer key={call.id} call={call} apiBase={apiBase} getToken={getToken} />
    <div className="cl-tabs" aria-label="Conversation sections">{TABS.map((name) => <button key={name} type="button" aria-pressed={tab === name} onClick={() => setTab(name)}>{name}{name === "Transcript" && <span>{call.transcripts.length}</span>}</button>)}</div>
    {tab === "Transcript" ? <TranscriptPanel call={call} /> : tab === "Overview" ? <Overview call={call} /> : tab === "Collected data" ? <CollectedData call={call} /> : <Events call={call} />}
  </div>;
}

function ConversationWorkspace({ apiBase, getToken }: { apiBase: string; getToken: GetToken }) {
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [detailRevision, setDetailRevision] = useState(0);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [mobileDetail, setMobileDetail] = useState(false);
  const history = useResource<ConversationPage>(apiBase, `?limit=${PAGE_SIZE}&offset=${offset}`, revision, getToken);
  const rows = history.data?.items;
  const filtered = useMemo(() => (rows ?? []).filter((call) => {
    const query = search.trim().toLowerCase();
    const matchesSearch = !query || [call.id, call.agent_name, call.language, call.status, call.model ?? ""].some((value) => value.toLowerCase().includes(query));
    return matchesSearch && (filter === "all" || (filter === "recorded" ? isPlayable(call.recording_status) : call.status === filter));
  }), [rows, search, filter]);
  const selected = filtered.find((call) => call.id === selectedId) ?? filtered[0];
  const detail = useResource<ConversationDetails>(apiBase, selected ? `/${encodeURIComponent(selected.id)}` : null, revision + detailRevision, getToken);
  const statuses = [...new Set((rows ?? []).map((call) => call.status))];
  const measured = (rows ?? []).filter((call) => typeof call.duration_ms === "number");
  const totalDuration = measured.length ? measured.reduce((sum, call) => sum + (call.duration_ms ?? 0), 0) : null;
  function changePage(next: number) { setOffset(next); setSelectedId(null); setMobileDetail(false); setSearch(""); setFilter("all"); }
  function refresh() { setRevision((value) => value + 1); }
  return <div className="dashboard-content cl-page"><header className="cl-header"><div><p className="dashboard-page-heading__eyebrow">Monitor / Conversations</p><h1>Conversation logs<span>.</span></h1><p>Listen back, review what was said, and understand every call.</p></div><button className="cl-button" onClick={refresh}><RefreshCw size={15} aria-hidden="true" /> Refresh</button></header>
    <div className="cl-summary"><Metric label="Calls on this page" value={rows ? String(rows.length) : "—"}><PhoneCall size={18} aria-hidden="true" /></Metric><Metric label="Completed" value={rows ? String(rows.filter((call) => call.status === "completed").length) : "—"}><CheckCircle2 size={18} aria-hidden="true" /></Metric><Metric label="Total call duration" value={duration(totalDuration)}><Clock3 size={18} aria-hidden="true" /><small>Call duration, current page</small></Metric><Metric label="Playable recordings" value={rows ? String(rows.filter((call) => isPlayable(call.recording_status)).length) : "—"}><Activity size={18} aria-hidden="true" /></Metric></div>
    {history.error ? <Notice onRetry={refresh}>{history.error}</Notice> : !history.data ? <Loading /> : <div className="cl-workspace" data-mobile-detail={mobileDetail && Boolean(selected)}><section className="cl-history" aria-label="Call history"><div className="cl-history-heading"><h2>All conversations</h2><span>{rows?.length ?? 0} on page</span></div><div className="cl-filters"><label className="cl-search"><Search size={16} aria-hidden="true" /><input value={search} onChange={(event) => { setSearch(event.target.value); setMobileDetail(false); }} placeholder="Search this page…" aria-label="Search conversations on this page" /></label><label className="cl-select"><ListFilter size={15} aria-hidden="true" /><select value={filter} onChange={(event) => { setFilter(event.target.value); setMobileDetail(false); }} aria-label="Filter this page"><option value="all">All statuses</option><option value="recorded">With recording</option>{statuses.map((status) => <option key={status} value={status}>{titleCase(status)}</option>)}</select></label></div>
      {!filtered.length ? <Empty title={rows?.length ? "No matching calls" : "No conversations yet"} text={rows?.length ? "Try another search or filter." : "Your saved voice calls will appear here."} /> : <ul className="cl-list">{filtered.map((call) => <li key={call.id}><button className="cl-call-row" aria-pressed={selected?.id === call.id} onClick={() => { setSelectedId(call.id); setMobileDetail(true); }}><span className="cl-call-icon"><PhoneCall size={16} aria-hidden="true" /></span><span className="cl-call-copy"><strong>{call.agent_name}</strong><span>{dateTime(call.started_at, true)} · {duration(call.duration_ms)}</span><span className="cl-call-meta"><Status value={call.status} />{isPlayable(call.recording_status) && <span className="cl-audio-label"><Headphones size={13} aria-hidden="true" />{call.recording_status === "partial" ? "Partial" : "Audio"}</span>}</span></span><ChevronRight className="cl-chevron" size={16} aria-hidden="true" /></button></li>)}</ul>}
      <footer className="cl-pagination"><span>{rows?.length ? `${offset + 1}–${offset + rows.length}` : "No results"}</span><div><button className="cl-icon-button" aria-label="Previous page" disabled={offset === 0} onClick={() => changePage(Math.max(0, offset - PAGE_SIZE))}><ChevronLeft size={17} /></button><button className="cl-icon-button" aria-label="Next page" disabled={history.data.next_offset === null} onClick={() => { if (history.data?.next_offset != null) changePage(history.data.next_offset); }}><ChevronRight size={17} /></button></div></footer></section><section className="cl-detail" aria-label="Conversation details">{!selected ? <Empty title="Select a conversation" text="Choose a call to view its recording, transcript and collected data." /> : detail.error ? <><button className="cl-text-action cl-back" onClick={() => setMobileDetail(false)}><ArrowLeft size={15} /> All conversations</button><Notice onRetry={() => setDetailRevision((value) => value + 1)}>{detail.error}</Notice></> : !detail.data ? <><button className="cl-text-action cl-back" onClick={() => setMobileDetail(false)}><ArrowLeft size={15} /> All conversations</button><Loading /></> : <CallDetail key={selected.id} call={detail.data} apiBase={apiBase} getToken={getToken} onBack={() => setMobileDetail(false)} onRefresh={() => setDetailRevision((value) => value + 1)} />}</section></div>}
  </div>;
}

export function ConversationLogs({ apiBase }: { apiBase: string }) {
  const { isLoaded, isSignedIn, userId, orgId, getToken } = useAuth();
  if (!isLoaded) return <div className="dashboard-content cl-page"><Loading /></div>;
  if (!isSignedIn || !orgId) return <div className="dashboard-content cl-page"><Empty title="Choose a workspace" text="Sign in and select your workspace to view saved conversations." /></div>;
  // A workspace or account switch must discard all prior private UI state and requests.
  return <ConversationWorkspace key={`${userId}:${orgId}`} apiBase={apiBase} getToken={getToken} />;
}
