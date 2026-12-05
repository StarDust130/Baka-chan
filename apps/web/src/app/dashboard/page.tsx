import { auth, currentUser } from "@clerk/nextjs/server";
import { Suspense } from "react";
import { loadHomeActivity } from "../../features/dashboard/home-activity";
import Image from "next/image";
import Link from "next/link";
import {
  ArrowUpRight,
  AudioLines,
  LayoutGrid,
  Mic,
  Plus,
} from "lucide-react";
import { DEMO_ORGANIZATION } from "../../features/dashboard/analytics/analytics-api";
import { TemplateCard } from "../../features/dashboard/template-card";

const templates: {
  title: string;
  description: string;
  artwork: {
    name: string;
    width: number;
    height: number;
  };
}[] = [
  {
    title: "Customer support",
    description: "Answer common questions and guide customers to next steps.",
    artwork: { name: "customer-support", width: 160, height: 155 },
  },
  {
    title: "Sales discovery",
    description: "Discover what prospects need through a natural conversation.",
    artwork: { name: "sales-discovery", width: 160, height: 148 },
  },
  {
    title: "Lead qualification",
    description: "Capture needs and useful context from each new enquiry.",
    artwork: { name: "lead-qualification", width: 160, height: 128 },
  },
  {
    title: "Appointment assistant",
    description: "Help callers find a time that works for everyone.",
    artwork: { name: "appointment-assistant", width: 156, height: 160 },
  },
  {
    title: "Business FAQ",
    description: "Give clear answers about your products and services.",
    artwork: { name: "business-faq", width: 160, height: 92 },
  },
  {
    title: "Start from scratch",
    description: "Shape a voice experience around your own use case.",
    artwork: { name: "start-from-scratch", width: 160, height: 158 },
  },
];

function DashboardArtwork({
  name,
  width,
  height,
  className,
  fallback = name,
}: {
  name: string;
  width: number;
  height: number;
  className: string;
  fallback?: string;
}) {
  return (
    <picture className={className}>
      <source
        srcSet={`/static/${encodeURIComponent(fallback)}.png`}
        media="(prefers-reduced-motion: reduce)"
      />
      <Image
        src={`/gif/dashboard-gif/${encodeURIComponent(name)}.gif`}
        alt=""
        aria-hidden="true"
        className={`${className}__image`}
        width={width}
        height={height}
        unoptimized
      />
    </picture>
  );
}

const workspaceArt = {
  welcome: { name: "Animated Lighthouse Beam Loop", fallback: "start-from-scratch", width: 160, height: 160 },
  agents: { name: "Neon Agent Orbit Animation", fallback: "start-from-scratch", width: 160, height: 160 },
  published: { name: "Animated Voice AI Agent Dashboard-1", fallback: "asha-performance", width: 160, height: 160 },
  conversations: { name: "Animated Neon Audio Playground Stickers-4", fallback: "conversation-review", width: 160, height: 160 },
  time: { name: "analytics-signal", fallback: "analytics-signal", width: 160, height: 160 },
  recentAgent: { name: "Whimsical Briefcase Orbit Animation", fallback: "start-from-scratch", width: 160, height: 160 },
  knowledge: { name: "Floating Island Knowledge Loop", fallback: "business-faq", width: 160, height: 160 },
} as const;

function activityArtwork(name: string) {
  const normalized = name.trim().toLowerCase();
  const template = templates.find((item) => item.title.toLowerCase() === normalized);
  return template?.artwork ?? workspaceArt.recentAgent;
}

function Metric({ label, value, artwork }: {
  label: string;
  value: string | number;
  artwork: (typeof workspaceArt)[keyof typeof workspaceArt];
}) {
  return (
    <div className="home-panel home-metric">
      <dt>
        {label}
        <DashboardArtwork className="home-metric__art" {...artwork} />
      </dt>
      <dd>{value}</dd>
    </div>
  );
}

const demoHref = "/demo/loan-agent";
const reviewHref = (id: string) =>
  `/dashboard/conversations?conversation=${encodeURIComponent(id)}`;
const day = (value: string) =>
  new Intl.DateTimeFormat("en", {
    dateStyle: "medium",
    timeZone: "UTC",
  }).format(new Date(value));
function duration(ms: number) {
  const seconds = Math.floor(ms / 1000);
  return seconds < 60
    ? `${seconds}s`
    : `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
}

async function DashboardWorkspace() {
  const [user, session] = await Promise.all([currentUser(), auth()]);
  const { agents, calls, demo } = await loadHomeActivity(
    await session.getToken(),
    session.orgId,
  );
  const firstName = user?.firstName?.trim();
  const published = new Set(
    agents?.versions.map((version) => version.agent_id),
  );
  const recentAgents = [...(agents?.agents ?? [])]
    .sort((a, b) => b.updated_at.localeCompare(a.updated_at))
    .slice(0, 3);
  const newWorkspace = agents?.usage.used === 0 && calls?.totals?.calls === 0;

  return (
    <>
      <header className="dashboard-home__welcome home-welcome">
        <div>
          <h1>
            {firstName
              ? `${newWorkspace ? "Welcome" : "Welcome back"}, ${firstName}.`
              : newWorkspace
                ? "Welcome."
                : "Welcome back."}
          </h1>
          <p>
            {newWorkspace
              ? "Give your first voice agent a job to do."
              : "Build voice agents and revisit the conversations they’ve had."}
          </p>
          <div className="home-actions">
            <Link
              className="dashboard-home__create-link"
              href="/dashboard/agents/new"
            >
              Create agent <Plus size={15} aria-hidden="true" />
            </Link>
            <Link
              className="btn btn--ghost btn--small"
              href={
                recentAgents[0]
                  ? `/dashboard/agents/${recentAgents[0].id}`
                  : demo
                    ? reviewHref(demo.id)
                    : calls?.items.length
                      ? "/dashboard/conversations"
                      : demoHref
              }
            >
              {recentAgents[0]
                ? "Continue editing"
                : demo
                  ? "Review Asha call"
                  : calls?.items.length
                    ? "View call logs"
                    : "Talk to Asha"}
              <ArrowUpRight size={15} aria-hidden="true" />
            </Link>
          </div>
        </div>
        <DashboardArtwork
          className="home-welcome__art"
          {...workspaceArt.welcome}
        />
      </header>
      <section
        className="dashboard-home__section"
        aria-labelledby="workspace-title"
      >
        <div className="dashboard-home__section-heading">
          <h2 id="workspace-title">
            {newWorkspace ? "Get started" : "Workspace overview"}
          </h2>
        </div>
        {newWorkspace ? (
          <div className="home-grid">
            <Link
              className="home-panel home-start"
              href="/dashboard/agents/new"
            >
              <Plus aria-hidden="true" />
              <strong>Create an agent</strong>
              <span>Choose what it should do and how it should speak.</span>
            </Link>
            <a className="home-panel home-start" href="#templates-title">
              <LayoutGrid aria-hidden="true" />
              <strong>Explore templates</strong>
              <span>Start with instructions for a common use case.</span>
            </a>
            <Link className="home-panel home-start" href={demoHref}>
              <Mic aria-hidden="true" />
              <strong>Talk to Asha</strong>
              <span>Try a live conversation with the loan assistant.</span>
            </Link>
          </div>
        ) : (
          <>
            <dl className="home-grid home-metrics">
              <Metric label="Agents" value={agents?.usage.used ?? "—"} artwork={workspaceArt.agents} />
              <Metric label="Published agents" value={agents ? `${published.size}${agents.usage.used > agents.agents.length ? "+" : ""}` : "—"} artwork={workspaceArt.published} />
              <Metric label="Conversations" value={calls?.totals?.calls ?? "—"} artwork={workspaceArt.conversations} />
              <Metric label="Conversation time" value={calls?.totals?.duration_ms != null ? duration(calls.totals.duration_ms) : "—"} artwork={workspaceArt.time} />
            </dl>
            {(!agents || !calls) && (
              <p className="home-note">
                {!session.orgId
                  ? "Select a workspace to see its agents."
                  : !agents
                    ? "Agent data is currently unavailable."
                    : ""}
                {!calls
                  ? " Conversation history is currently unavailable."
                  : ""}
              </p>
            )}
            {(recentAgents.length > 0 || !!calls?.items.length) && (
              <section
                className="home-activity"
                aria-labelledby="home-activity-title"
              >
                <h3 id="home-activity-title">Pick up where you left off</h3>
                <div className="home-grid home-activity__grid">
                  {recentAgents.length > 0 && (
                    <div className="home-panel">
                      <div className="home-panel__heading">
                        <h4>Recent agents</h4>
                        <Link href="/dashboard/agents">View all <ArrowUpRight size={13} aria-hidden="true" /></Link>
                      </div>
                      {recentAgents.map((agent) => (
                        <Link
                          className="home-row"
                          key={agent.id}
                          href={`/dashboard/agents/${agent.id}`}
                        >
                          <DashboardArtwork
                            className="home-row__art"
                            {...workspaceArt.recentAgent}
                          />
                          <span className="home-row__copy">
                            <strong>{agent.draft.name}</strong>
                            <small>
                              <span
                                className="home-status"
                                data-published={published.has(agent.id)}
                              >
                                {published.has(agent.id)
                                  ? "Published"
                                  : "Draft"}
                              </span>
                              <time dateTime={agent.updated_at}>
                                {day(agent.updated_at)}
                              </time>
                            </small>
                          </span>
                          <ArrowUpRight size={15} aria-hidden="true" />
                        </Link>
                      ))}
                      {recentAgents.length === 1 && (
                        <Link className="home-row home-row--quick" href="/dashboard/knowledge">
                          <DashboardArtwork className="home-row__art" {...workspaceArt.knowledge} />
                          <span className="home-row__copy">
                            <strong>Build your knowledge base</strong>
                            <small>Give your agents useful context</small>
                          </span>
                          <ArrowUpRight size={15} aria-hidden="true" />
                        </Link>
                      )}
                    </div>
                  )}
                  {!!calls?.items.length && (
                    <div className="home-panel">
                      <div className="home-panel__heading">
                        <h4>Recent conversations</h4>
                        <Link href="/dashboard/conversations">View all <ArrowUpRight size={13} aria-hidden="true" /></Link>
                      </div>
                      {calls.items.slice(0, 3).map((call) => (
                        <Link
                          className="home-row"
                          key={call.id}
                          href={reviewHref(call.id)}
                        >
                          <DashboardArtwork
                            className="home-row__art"
                            {...(call.organization_id === DEMO_ORGANIZATION
                              ? {
                                  name: "asha-performance",
                                  width: 160,
                                  height: 160,
                                }
                              : activityArtwork(call.agent_name))}
                          />
                          <span className="home-row__copy">
                            <strong>{call.agent_name}</strong>
                            <small>
                              {day(call.started_at)}
                              {call.duration_ms != null &&
                                ` · ${duration(call.duration_ms)}`}
                            </small>
                          </span>
                          <ArrowUpRight size={15} aria-hidden="true" />
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              </section>
            )}
          </>
        )}
      </section>
      <section
        className="dashboard-home__section"
        aria-labelledby="templates-title"
      >
        <div className="dashboard-home__section-heading">
          <div>
            <h2 id="templates-title">Explore agent templates</h2>
            <p>Choose a starting point that fits your next idea.</p>
          </div>
        </div>
        <div className="dashboard-template-grid">
          {templates.map((template) => (
            <TemplateCard
              key={template.title}
              href={"/dashboard/agents/new?template=" + template.artwork.name}
              title={template.title}
              description={template.description}
            >
              <DashboardArtwork
                className="dashboard-template__art"
                name={template.artwork.name}
                width={template.artwork.width}
                height={template.artwork.height}
              />
            </TemplateCard>
          ))}
        </div>
      </section>

      <section className="dashboard-demo" aria-labelledby="aangan-demo-title">
        <DashboardArtwork
          className="dashboard-demo__art"
          name="aangan-loan-assistant"
          width={160}
          height={144}
        />
        <div className="dashboard-demo__copy">
          <p className="dashboard-demo__eyebrow">Official demo</p>
          <h2 id="aangan-demo-title">Aangan Loan Assistant</h2>
          <p>
            {demo ? (
              <>
                <AudioLines size={14} aria-hidden="true" /> Last saved call ·{" "}
                {day(demo.started_at)}
                {demo.duration_ms != null && ` · ${duration(demo.duration_ms)}`}
                {demo.recording_status === "available" &&
                  " · Recording available"}
                {demo.recording_status === "partial" && " · Partial recording"}
              </>
            ) : (
              "Speak with Asha live and see how a voice agent handles a loan enquiry."
            )}
          </p>
        </div>
        <div className="home-actions home-demo-actions">
          {demo && (
            <Link
              className="btn btn--ghost btn--small"
              href={reviewHref(demo.id)}
            >
              Review call
            </Link>
          )}
          <Link className="dashboard-demo__link" href={demoHref}>
            {demo ? "Try Asha again" : "Talk to Asha"}
            <ArrowUpRight aria-hidden="true" size={16} />
          </Link>
        </div>
      </section>
    </>
  );
}

function DashboardHomeSkeleton() {
  // Matches the home layout so the page never jumps from a spinner or a single
  // line of text into the real structure.
  return (
    <div className="home-skeleton" role="status" aria-label="Loading your workspace">
      <div className="home-skeleton__intro">
        <i className="home-skeleton__line home-skeleton__line--title" />
        <i className="home-skeleton__line" />
        <i className="home-skeleton__line home-skeleton__line--short" />
      </div>
      <div className="home-skeleton__grid">
        {[0, 1, 2, 3].map((tile) => (
          <i className="home-skeleton__tile" key={tile} />
        ))}
      </div>
    </div>
  );
}

export default function DashboardPage() {
  return (
    <div className="dashboard-content dashboard-home">
      <Suspense fallback={<DashboardHomeSkeleton />}>
        <DashboardWorkspace />
      </Suspense>
    </div>
  );
}
