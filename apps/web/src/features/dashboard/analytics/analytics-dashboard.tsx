"use client";

import { useAuth } from "@clerk/nextjs";
import Image from "next/image";
import Link from "next/link";
import { ArrowUpRight, CalendarDays, RefreshCw } from "lucide-react";
import { useEffect, useId, useMemo, useState, type ReactNode } from "react";
import {
  DEMO_ORGANIZATION,
  loadAnalytics,
  type AnalyticsCall,
  type AnalyticsData,
} from "./analytics-api";
import {
  ConversationRequestError,
  type GetToken,
} from "../conversations/conversation-api";

const ranges = [7, 14, 30] as const;
type Range = (typeof ranges)[number];
const number = new Intl.NumberFormat(undefined, { maximumFractionDigits: 0 });
const dayLabel = new Intl.DateTimeFormat(undefined, {
  month: "short",
  day: "numeric",
});
const callLabel = new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium",
  timeStyle: "short",
});
const unavailable = "—";

function localRange(days: Range) {
  const end = new Date();
  end.setHours(24, 0, 0, 0);
  const start = new Date(end);
  start.setDate(start.getDate() - days);
  return { start: +start, end: +end, days };
}

type Bounds = ReturnType<typeof localRange>;

function dayKey(date: Date) {
  return `${date.getFullYear()}-${date.getMonth() + 1}-${date.getDate()}`;
}

function readable(value: string) {
  return value
    .replace(/[_-]+/g, " ")
    .replace(/^./, (letter) => letter.toUpperCase());
}

function measurement(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) && value >= 0
    ? value
    : null;
}

function median(values: number[]) {
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  if (!sorted.length) return null;
  return sorted.length % 2
    ? sorted[middle]
    : (sorted[middle - 1] + sorted[middle]) / 2;
}

function ms(value: number | null) {
  return value === null ? unavailable : `${number.format(value)} ms`;
}

function duration(value: number | null) {
  if (value === null) return unavailable;
  const seconds = Math.round(value / 1000);
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return hours ? `${hours}h ${minutes}m` : `${minutes}m ${seconds % 60}s`;
}

function percent(count: number, total: number) {
  return total ? `${Math.round((100 * count) / total)}%` : unavailable;
}

type Observation = {
  turn: number | null;
  response: number | null;
  forwarding: number | null;
};

function observations(call: AnalyticsCall): Observation[] {
  const rows = call.metrics.response_observations;
  if (!Array.isArray(rows)) return [];
  return rows.flatMap((row: unknown) => {
    if (typeof row !== "object" || !row) return [];
    const values = row as Record<string, unknown>;
    return [
      {
        turn: measurement(values.turn_number),
        response: measurement(values.response_latency_ms),
        forwarding: measurement(values.audio_forwarding_ms),
      },
    ];
  });
}

function summarize(calls: AnalyticsCall[]) {
  const outcomes = new Map<string, number>();
  const durations: number[] = [];
  const responses: number[] = [];
  const forwarded: number[] = [];
  let finished = 0;
  let completed = 0;
  let recordings = 0;
  let partial = 0;
  let persistenceSamples = 0;
  let cleanWrites = 0;
  for (const call of calls) {
    if (call.ended_at !== null) {
      finished++;
      if (call.status === "completed") completed++;
    }
    if (call.recording_status === "available") recordings++;
    if (call.recording_status === "partial") partial++;
    if (call.connected_at !== null && call.duration_ms !== null) {
      durations.push(call.duration_ms);
    }

    const writeFailures = measurement(call.metrics.persistence_failed_attempts);
    if (writeFailures !== null) {
      persistenceSamples++;
      if (!writeFailures) cleanWrites++;
    }
    const result = call.outcome.result;
    if (typeof result === "string" && result) {
      outcomes.set(result, (outcomes.get(result) ?? 0) + 1);
    }
    for (const row of observations(call)) {
      if (row.response !== null) responses.push(row.response);
      if (row.forwarding !== null) forwarded.push(row.forwarding);
    }
  }
  return {
    finished,
    completed,
    recordings,
    partial,
    durationCount: durations.length,
    averageDuration: durations.length
      ? durations.reduce((sum, value) => sum + value, 0) / durations.length
      : null,
    outcomes: [...outcomes].sort((a, b) => b[1] - a[1]),
    responseCount: responses.length,
    median: median(responses),
    fastest: responses.length
      ? responses.reduce((best, value) => Math.min(best, value))
      : null,
    slowest: responses.length
      ? responses.reduce((worst, value) => Math.max(worst, value))
      : null,
    audioForwarding: median(forwarded),
    forwardingCount: forwarded.length,
    persistenceSamples,
    cleanWrites,
  };
}

function Section({
  title,
  description,
  action,
  children,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="an-panel">
      <header className="an-panel-head">
        <div>
          <h2>{title}</h2>
          {description && <p>{description}</p>}
        </div>
        {action}
      </header>
      {children}
    </section>
  );
}

function Reading({
  label,
  value,
  note,
}: {
  label: string;
  value: string;
  note: string;
}) {
  return (
    <div className="an-reading">
      <dt>{label}</dt>
      <dd>{value}</dd>
      <dd className="an-reading-note">{note}</dd>
    </div>
  );
}

type ChartPoint = {
  key: string;
  label: string;
  value: number;
  axisLabel?: string;
};

function Chart({
  points,
  unit,
  selected,
  onSelect,
}: {
  points: ChartPoint[];
  unit: "calls" | "ms";
  selected?: string | null;
  onSelect?: (key: string) => void;
}) {
  const [inspected, setInspected] = useState<string | null>(null);
  const max = Math.max(4, ...points.map((point) => point.value));
  const step = Math.ceil(max / 4);
  const ceiling = step * 4;
  const current = points.find((point) => point.key === (inspected ?? selected));
  const title =
    unit === "calls"
      ? "Daily conversation counts"
      : "Response times by caller turn";
  return (
    <div className="an-chart">
      <p className="an-chart-readout" aria-live="polite">
        {current ? (
          <>
            <strong>{current.label}</strong>{" "}
            <span>
              {number.format(current.value)} {unit}
            </span>
          </>
        ) : (
          <span>
            {unit === "calls"
              ? "Select a day to find its calls."
              : "Focus a turn to inspect its response time."}
          </span>
        )}
      </p>
      <div className="an-chart-plot" aria-label={title} role="group">
        <div className="an-axis" aria-hidden="true">
          {[4, 3, 2, 1, 0].map((value) => (
            <span key={value}>{number.format(value * step)}</span>
          ))}
        </div>
        <div className="an-plot-area">
          <div className="an-gridlines" aria-hidden="true">
            {[4, 3, 2, 1, 0].map((value) => (
              <i key={value} />
            ))}
          </div>
          <div className="an-columns">
            {points.map((point) => (
              <div className="an-column" key={point.key}>
                <button
                  type="button"
                  className="an-bar-button"
                  aria-label={`${point.label}, ${number.format(point.value)} ${unit}`}
                  aria-pressed={onSelect ? selected === point.key : undefined}
                  onPointerEnter={() => setInspected(point.key)}
                  onPointerLeave={() => setInspected(null)}
                  onFocus={() => setInspected(point.key)}
                  onBlur={() => setInspected(null)}
                  onClick={() =>
                    onSelect ? onSelect(point.key) : setInspected(point.key)
                  }
                >
                  <span
                    className="an-bar"
                    style={{ height: `${(point.value / ceiling) * 100}%` }}
                  />
                </button>
                <span className="an-column-label" aria-hidden="true">
                  {point.axisLabel}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

function activityPoints(calls: AnalyticsCall[], bounds: Bounds): ChartPoint[] {
  const bins = new Map<string, number>();
  for (const call of calls) {
    const key = dayKey(new Date(call.started_at));
    bins.set(key, (bins.get(key) ?? 0) + 1);
  }
  return Array.from({ length: bounds.days }, (_, index) => {
    const date = new Date(bounds.start);
    date.setDate(date.getDate() + index);
    const key = dayKey(date);
    const label = dayLabel.format(date);
    const showLabel =
      bounds.days === 7 || index % Math.ceil(bounds.days / 5) === 0;
    return {
      key,
      label,
      value: bins.get(key) ?? 0,
      axisLabel: showLabel ? label : undefined,
    };
  });
}

function turnPoints(call: AnalyticsCall | null): ChartPoint[] {
  if (!call) return [];
  const measured = observations(call).flatMap(({ turn, response }) =>
    turn === null || response === null ? [] : [{ turn, response }],
  );
  return measured.map(({ turn, response }, index) => ({
    key: String(turn),
    label: `Turn ${turn}`,
    value: response,
    axisLabel:
      index % Math.ceil(measured.length / 8) === 0 ? String(turn) : undefined,
  }));
}

function Outcomes({
  outcomes,
  total,
}: {
  outcomes: [string, number][];
  total: number;
}) {
  if (!outcomes.length)
    return (
      <p className="an-muted">
        No business outcomes were saved for this period.
      </p>
    );
  return (
    <ul className="an-outcomes">
      {outcomes.map(([label, count]) => (
        <li key={label}>
          <div>
            <strong>{readable(label)}</strong>
            <span>
              {number.format(count)} · {percent(count, total)}
            </span>
          </div>
          <div className="an-outcome-track" aria-hidden="true">
            <i style={{ width: percent(count, total) }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

function ComingSoon() {
  return (
    <section className="an-roadmap">
      <div>
        <h2>Coming soon</h2>
        <ul>
          <li>Multi-agent comparisons</li>
          <li>Usage and billing</li>
          <li>Channel performance</li>
          <li>Advanced conversion analytics</li>
        </ul>
      </div>
      <picture>
        <source
          media="(prefers-reduced-motion: reduce)"
          srcSet="/static/asha-performance.png"
        />
        <Image
          src="/gif/dashboard-gif/asha-performance.gif"
          width={240}
          height={160}
          alt=""
          unoptimized
        />
      </picture>
    </section>
  );
}

function Skeleton() {
  return (
    <div className="an-skeleton" role="status" aria-label="Loading analytics">
      {Array.from({ length: 6 }, (_, index) => (
        <div key={index} aria-hidden="true">
          {index < 4 && (
            <>
              <i />
              <i />
            </>
          )}
        </div>
      ))}
    </div>
  );
}

function agentKey(call: AnalyticsCall) {
  return `${call.organization_id}:${call.agent_id}`;
}

function Report({ data, bounds }: { data: AnalyticsData; bounds: Bounds }) {
  const [agent, setAgent] = useState("");
  const [selectedDay, setSelectedDay] = useState<string | null>(null);
  const [selectedCall, setSelectedCall] = useState("");
  const callInputId = useId();
  const agents = useMemo(() => {
    const options = new Map<string, string>();
    for (const call of data.calls) {
      options.set(
        agentKey(call),
        call.organization_id === DEMO_ORGANIZATION
          ? "Asha · Aangan Capital"
          : call.agent_name,
      );
    }
    return options;
  }, [data.calls]);
  const fallbackAgent =
    [...agents.keys()].find((key) => key.startsWith(`${DEMO_ORGANIZATION}:`)) ??
    agents.keys().next().value;
  const activeAgent = agents.has(agent) ? agent : fallbackAgent;
  const calls = useMemo(
    () => data.calls.filter((call) => agentKey(call) === activeAgent),
    [activeAgent, data.calls],
  );
  const stats = useMemo(() => summarize(calls), [calls]);
  const activity = useMemo(
    () => activityPoints(calls, bounds),
    [bounds, calls],
  );
  const filteredCalls = selectedDay
    ? calls.filter((call) => dayKey(new Date(call.started_at)) === selectedDay)
    : calls;
  const inspectedCall =
    filteredCalls.find((call) => call.id === selectedCall) ??
    filteredCalls.find((call) =>
      observations(call).some(
        (row) => row.turn !== null && row.response !== null,
      ),
    ) ??
    filteredCalls[0] ??
    null;
  const turns = turnPoints(inspectedCall);
  const historicalMean = inspectedCall
    ? measurement(inspectedCall.metrics.average_response_latency_ms)
    : null;
  const outcomeTotal = stats.outcomes.reduce(
    (sum, [, count]) => sum + count,
    0,
  );
  const chosenDay = activity.find((point) => point.key === selectedDay);

  return (
    <>
      <div className="an-scope">
        <div>
          {agents.size > 1 ? (
            <label className="an-agent">
              Agent
              <select
                value={activeAgent}
                onChange={(event) => {
                  setAgent(event.target.value);
                  setSelectedCall("");
                  setSelectedDay(null);
                }}
              >
                {[...agents].map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <strong>
              {activeAgent ? agents.get(activeAgent) : "Asha · Aangan Capital"}
            </strong>
          )}
          <span>
            {dayLabel.format(bounds.start)} – {dayLabel.format(bounds.end - 1)}{" "}
            · Local time
          </span>
        </div>
        <Link href="/dashboard/conversations">
          View conversations <ArrowUpRight size={15} />
        </Link>
      </div>

      {data.history_capped && (
        <p className="an-notice">
          This report includes the latest 500 saved calls in this period. Choose
          a shorter date range for fuller coverage.
        </p>
      )}
      {!calls.length ? (
        <div className="an-empty an-empty-report">
          <Image
            src="/static/analytics-signal.png"
            width={160}
            height={112}
            alt=""
            unoptimized
          />
          <div>
            <h2>No calls in this period</h2>
            <p>Choose a different range or start a signed-in call with Asha.</p>
            <Link href="/demo/loan-agent">
              Open voice demo <ArrowUpRight size={15} aria-hidden="true" />
            </Link>
          </div>
        </div>
      ) : (
        <>
          <dl className="an-overview">
            <Reading
              label="Conversations"
              value={number.format(calls.length)}
              note="Saved calls started in this period"
            />
            <Reading
              label="Completion rate"
              value={percent(stats.completed, stats.finished)}
              note={`${stats.completed} of ${stats.finished} calls with an end time`}
            />
            <Reading
              label="Average call length"
              value={duration(stats.averageDuration)}
              note={`${stats.durationCount} calls with a duration`}
            />
            <Reading
              label="Median response"
              value={ms(stats.median)}
              note={`${stats.responseCount} measured caller turns · server-side`}
            />
          </dl>

          <div className="an-split">
            <Section
              title="Conversation activity"
              description="Calls started by day"
            >
              <Chart
                points={activity}
                unit="calls"
                selected={selectedDay}
                onSelect={(day) => {
                  setSelectedDay(day === selectedDay ? null : day);
                  setSelectedCall("");
                }}
              />
            </Section>
            <Section
              title="Business outcomes"
              description={
                outcomeTotal
                  ? `${outcomeTotal} of ${calls.length} calls have a recorded outcome.`
                  : undefined
              }
            >
              <Outcomes outcomes={stats.outcomes} total={outcomeTotal} />
            </Section>
          </div>

          <Section
            title="Response times"
            description="From the speech-end signal reaching the server to the first audio it sends. Browser playback adds its own delay."
          >
            <dl className="an-response-overview">
              <Reading
                label="Fastest response"
                value={ms(stats.fastest)}
                note="Shortest measured caller turn"
              />
              <Reading
                label="Slowest response"
                value={ms(stats.slowest)}
                note="Longest measured caller turn"
              />
            </dl>
            <div className="an-call-tools">
              <label htmlFor={callInputId}>Conversation</label>
              <select
                id={callInputId}
                value={inspectedCall?.id ?? ""}
                disabled={!filteredCalls.length}
                onChange={(event) => setSelectedCall(event.target.value)}
              >
                {!filteredCalls.length && (
                  <option value="">No calls available</option>
                )}
                {filteredCalls.map((call) => (
                  <option key={call.id} value={call.id}>
                    {callLabel.format(new Date(call.started_at))} ·{" "}
                    {readable(call.status)}
                  </option>
                ))}
              </select>
              {chosenDay && (
                <button
                  className="an-control"
                  onClick={() => {
                    setSelectedDay(null);
                    setSelectedCall("");
                  }}
                >
                  Clear {chosenDay.label} filter
                </button>
              )}
            </div>
            {turns.length > 0 ? (
              <Chart points={turns} unit="ms" />
            ) : (
              <p className="an-muted">
                {historicalMean !== null
                  ? `This call saved an average of ${ms(historicalMean)}. Individual turn times are unavailable.`
                  : "No individual response times are available for this call."}
              </p>
            )}
          </Section>

          <details className="an-diagnostics">
            <summary>Operational measurements</summary>
            <dl className="an-operations">
              <Reading
                label="Audio forwarding"
                value={ms(stats.audioForwarding)}
                note={`Median time between the API receiving and sending the first audio chunk · ${stats.forwardingCount} responses`}
              />
              <Reading
                label="Persistence reliability"
                value={percent(stats.cleanWrites, stats.persistenceSamples)}
                note={
                  stats.persistenceSamples
                    ? `${stats.cleanWrites} of ${stats.persistenceSamples} saved calls with write tracking had no database write failures. Calls that could not save are outside this measure.`
                    : "No saved calls in this period report database write attempts."
                }
              />
              <Reading
                label={
                  data.serverMs !== null
                    ? "Server processing"
                    : "API response time"
                }
                value={ms(data.serverMs ?? data.requestMs)}
                note={
                  data.serverMs !== null
                    ? "Measured server work for the most recent analytics request."
                    : "Time from this browser sending the last analytics request to receiving its response headers."
                }
              />
              <Reading
                label="Recording availability"
                value={percent(stats.recordings + stats.partial, calls.length)}
                note={`${stats.recordings} complete · ${stats.partial} partial · ${calls.length - stats.recordings - stats.partial} unavailable`}
              />
            </dl>
          </details>
        </>
      )}
    </>
  );
}

type Snapshot = { key: string; data: AnalyticsData; bounds: Bounds };
type RequestFailure = { key: string; message: string };

function Workspace({
  apiBase,
  getToken,
}: {
  apiBase: string;
  getToken: GetToken;
}) {
  const [{ bounds, revision }, setRequest] = useState(() => ({
    bounds: localRange(7),
    revision: 0,
  }));
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [failure, setFailure] = useState<RequestFailure | null>(null);
  const [channel, setChannel] = useState("");
  const requestKey = `${apiBase}:${bounds.start}:${revision}:${channel}`;
  const error = failure?.key === requestKey ? failure.message : null;
  const loading = Boolean(apiBase) && snapshot?.key !== requestKey && !error;

  function requestRange(days: Range) {
    const nextBounds = localRange(days);
    setRequest((current) => ({
      bounds: nextBounds,
      revision: current.revision + 1,
    }));
  }

  useEffect(() => {
    if (!apiBase) return;
    const controller = new AbortController();
    let disposed = false;
    const timer = window.setTimeout(() => controller.abort("timeout"), 30_000);
    void loadAnalytics(
      apiBase,
      getToken,
      controller.signal,
      bounds.start,
      bounds.end,
      channel,
    )
      .then((data) => {
        if (!disposed && !controller.signal.aborted) {
          setSnapshot({ key: requestKey, data, bounds });
          setFailure(null);
        }
      })
      .catch((cause: unknown) => {
        if (disposed) return;
        if (
          cause instanceof ConversationRequestError &&
          [401, 403].includes(cause.status)
        ) {
          setSnapshot(null);
        }
        setFailure({
          key: requestKey,
          message:
            controller.signal.reason === "timeout"
              ? "The analytics request timed out. Try refreshing."
              : cause instanceof Error
                ? cause.message
                : "Could not load analytics.",
        });
      })
      .finally(() => window.clearTimeout(timer));
    return () => {
      disposed = true;
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [apiBase, bounds, channel, getToken, requestKey]);

  return (
    <div className="dashboard-content an-page">
      <div className="an-inner">
        <header className="an-heading">
          <div>
            <h1>
              Analytics<span>.</span>
            </h1>
            <p>Performance across your saved voice conversations.</p>
          </div>
          <div className="an-actions">
            <label className="an-control an-range">
              <select
                aria-label="Call channel"
                value={channel}
                onChange={(event) => setChannel(event.target.value)}
              >
                <option value="">All channels</option>
                <option value="browser">Browser</option>
                <option value="phone">Phone</option>
              </select>
            </label>
            <label className="an-control an-range">
              <CalendarDays size={16} />
              <select
                aria-label="Date range"
                value={bounds.days}
                onChange={(event) =>
                  requestRange(Number(event.target.value) as Range)
                }
              >
                {ranges.map((range) => (
                  <option key={range} value={range}>
                    Last {range} days
                  </option>
                ))}
              </select>
            </label>
            <button
              className="an-control"
              disabled={loading || !apiBase}
              onClick={() => requestRange(bounds.days)}
            >
              <RefreshCw size={16} /> Refresh
            </button>
          </div>
        </header>
        {loading && snapshot && (
          <p className="an-notice" role="status">
            Updating analytics. Showing the last loaded report.
          </p>
        )}
        {(!apiBase || error) && (
          <div className="an-notice" role="alert">
            {error ?? "The analytics API is not configured."}
            {error && snapshot && " Showing the last loaded report."}
          </div>
        )}
        {snapshot ? (
          <Report
            data={snapshot.data}
            bounds={snapshot.bounds}
            key={snapshot.bounds.start}
          />
        ) : (
          loading && <Skeleton />
        )}
        <ComingSoon />
      </div>
    </div>
  );
}

export function AnalyticsDashboard({ apiBase }: { apiBase: string }) {
  const { isLoaded, isSignedIn, userId, orgId, sessionId, getToken } =
    useAuth();
  if (!isLoaded)
    return (
      <div className="dashboard-content an-page">
        <Skeleton />
      </div>
    );
  if (!isSignedIn)
    return (
      <div className="dashboard-content an-page an-empty">
        Sign in to view your analytics.
      </div>
    );
  return (
    <Workspace
      key={JSON.stringify([userId, orgId, sessionId, apiBase])}
      apiBase={apiBase}
      getToken={getToken}
    />
  );
}
