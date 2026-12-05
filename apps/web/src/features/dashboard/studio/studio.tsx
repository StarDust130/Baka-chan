"use client";

import { useAuth } from "@clerk/nextjs";
import Image from "next/image";
import {
  ArrowDownToLine,
  Pencil,
  Play,
  ArrowRight,
  AudioLines,
  BookOpen,
  FileText,
  Globe2,
  Plus,
  Radio,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import {
  VoiceConnection,
  type VoiceActivity,
  type VoiceStatus,
} from "../../../app/voice-connection";
import type { RecordingStatus } from "../../../app/call-recording";
import { invalidateResources } from "../resource-cache";
import "./studio.css";

const api = process.env.NEXT_PUBLIC_BAKA_API_URL ?? "";
const templates: Record<string, [string, string, string]> = {
  "customer-support": [
    "Customer support",
    "Resolve customer questions using the published support knowledge.",
    "Friendly",
  ],
  "sales-discovery": [
    "Sales discovery",
    "Ask about goals and constraints. Explain relevant options without making commitments.",
    "Professional",
  ],
  "lead-qualification": [
    "Lead qualification",
    "Ask one qualifying question at a time and summarize the caller’s needs.",
    "Professional",
  ],
  "appointment-assistant": [
    "Appointment assistant",
    "Help callers choose a suitable appointment window. Never claim a booking was made.",
    "Friendly",
  ],
  "business-faq": [
    "Business FAQ",
    "Answer business questions using published reference material. Say when information is unavailable.",
    "Casual",
  ],
};
type Definition = {
  name: string;
  description?: string | null;
  role?: string | null;
  objective?: string | null;
  instructions: string;
  personality?: string | null;
  greeting?: string | null;
  conversation_guidance?: string | null;
  timezone?: string;
  language: string;
  model_provider?: string | null;
  model?: string | null;
  voice?: string | null;
  knowledge_revision?: string | null;
  allowed_tools: string[];
  max_session_seconds?: number;
};
type Agent = {
  id: string;
  draft: Definition;
  draft_revision: number;
  updated_at: string;
};
type Version = { agent_id: string; version: number; definition: Definition };
type Source = { source: string; text: string };
type Voice = { name: string; description: string; preview_url?: string };
type Mode = "agents" | "builder" | "knowledge" | "playground";

function initialDraft(template?: string): Definition {
  const preset = template ? templates[template] : undefined;
  return {
    name: preset?.[0] ?? "",
    role: preset?.[0] ?? "",
    description: preset?.[1] ?? "",
    instructions: preset?.[1] ?? "",
    personality: preset?.[2] ?? "Professional",
    greeting: preset
      ? "Hi, I’m your " +
        preset[0].toLowerCase() +
        " assistant. How can I help?"
      : "",
    timezone: "UTC",
    language: "en",
    allowed_tools: ["search_knowledge", "end_session"],
  };
}

type StudioProps = {
  mode: Mode;
  agentId?: string;
  template?: string;
  created?: boolean;
  setup?: boolean;
};

function StudioArt({ gif, still }: { gif: string; still: string }) {
  return (
    <picture className="studio-art">
      <source
        media="(prefers-reduced-motion: reduce)"
        srcSet={"/artwork/characters/" + still + ".png"}
      />
      <Image
        src={"/gif/dashboard-gif/" + gif + ".gif"}
        width={224}
        height={198}
        alt=""
        unoptimized
      />
    </picture>
  );
}

export function Studio(props: StudioProps) {
  const { orgId } = useAuth();
  const workspace = (
    <WorkspaceStudio key={orgId ?? "no-workspace"} {...props} />
  );
  return <div className="dashboard-content studio-scroll">{workspace}</div>;
}

function WorkspaceStudio({
  mode,
  agentId,
  template,
  created,
  setup,
}: StudioProps) {
  const { getToken, orgId, isLoaded } = useAuth();
  const router = useRouter();
  const [agents, setAgents] = useState<Agent[]>([]);
  const [versions, setVersions] = useState<Record<string, Version[]>>({});
  const [usage, setUsage] = useState<{ used: number; limit: number }>();
  const [selected, setSelected] = useState(agentId ?? "");
  const [version, setVersion] = useState(0);
  const [voices, setVoices] = useState<Voice[]>([]);
  const [draft, setDraft] = useState(() => initialDraft(template));
  const [documents, setDocuments] = useState<Source[]>([]);
  const [loadedPin, setLoadedPin] = useState<string>();
  const [source, setSource] = useState("");
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [loaded, setLoaded] = useState(false);
  const [status, setStatus] = useState<VoiceStatus>("ended");
  const [activity, setActivity] = useState<VoiceActivity>("listening");
  const [quality, setQuality] = useState("");
  const orbMeter = useRef<HTMLDivElement>(null);
  const [duration, setDuration] = useState(0);
  const [muted, setMuted] = useState(false);
  const [speaker, setSpeaker] = useState(false);
  const [record, setRecord] = useState(false);
  const [recording, setRecording] = useState<RecordingStatus>();
  const [quota, setQuota] = useState(false);
  const [transcript, setTranscript] = useState<
    { role: string; text: string }[]
  >([]);
  const call = useRef<VoiceConnection | null>(null);
  const transcriptViewport = useRef<HTMLDivElement>(null);
  const followTranscript = useRef(true);
  const [hasNewTranscript, setHasNewTranscript] = useState(false);
  const quotaDialog = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const viewport = transcriptViewport.current;
    if (!viewport || !transcript.length) return;
    if (followTranscript.current) {
      viewport.scrollTop = viewport.scrollHeight;
    }
  }, [transcript]);

  const agent = agents.find((item) => item.id === selected);
  const published = versions[selected] ?? [];
  const active = status !== "ended";

  const request = useCallback(
    async function request<T>(path: string, init?: RequestInit): Promise<T> {
      const token = await getToken();
      if (!token) throw new Error("Sign in to access your workspace.");
      const headers = new Headers(init?.headers);
      headers.set("Authorization", "Bearer " + token);
      if (typeof init?.body === "string")
        headers.set("Content-Type", "application/json");
      const response = await fetch(api + "/api/v1" + path, {
        ...init,
        headers,
      });
      if (response.status === 204) return undefined as T;
      const data = await response.json();
      if (!response.ok) {
        const detail = data.error?.message ?? data.detail;
        throw new Error(
          typeof detail === "string"
            ? detail
            : "The request could not be completed.",
        );
      }
      return data as T;
    },
    [getToken],
  );
  const refresh = useCallback(async () => {
    const overview = await request<{
      agents: Agent[];
      versions: Version[];
      usage: { used: number; limit: number };
    }>("/agents/overview");
    const list = overview.agents;
    const byAgent: Record<string, Version[]> = {};
    for (const item of overview.versions) {
      (byAgent[item.agent_id] ??= []).push(item);
    }
    setAgents(list);
    setUsage(overview.usage);
    setVersions(byAgent);
    if (mode === "playground") {
      const playable = list.filter((item) => byAgent[item.id]?.length);
      const initial = agentId
        ? playable.find((item) => item.id === agentId)
        : playable.length === 1
          ? playable[0]
          : undefined;
      if (initial) {
        setSelected(initial.id);
        setVersion(byAgent[initial.id][0].version);
      }
    }
    if (mode === "knowledge" && !agentId && list.length === 1) {
      setSelected(list[0].id);
    }
    if (agentId) {
      const current = list.find((item) => item.id === agentId);
      if (current) setDraft(current.draft);
    }
  }, [agentId, mode, request]);

  useEffect(() => {
    if (!isLoaded) return;
    let current = true;
    void Promise.resolve().then(async () => {
      if (!current) return;
      setLoaded(false);
      setAgents([]);
      setDocuments([]);
      setUsage(undefined);
      setError("");
      setSelected(agentId ?? "");
      try {
        await refresh();
      } catch (reason) {
        if (current) setError(String(reason));
      } finally {
        if (current) setLoaded(true);
      }
    });
    return () => {
      current = false;
    };
  }, [agentId, isLoaded, orgId, refresh]);

  useEffect(() => {
    if (mode !== "builder" || !isLoaded) return;
    void request<{ voices: Voice[] }>("/agents/public/aangan/voices")
      .then((catalog) => setVoices(catalog.voices))
      .catch(() => setVoices([]));
  }, [isLoaded, mode, request]);

  const pin = agent?.draft.knowledge_revision;
  useEffect(() => {
    if (mode !== "knowledge" || !selected || !pin) return;
    let current = true;
    void request<{ documents: Source[] }>(
      "/agents/" + selected + "/knowledge/" + pin,
    )
      .then((result) => {
        if (current) {
          setDocuments(result.documents);
          setLoadedPin(pin);
        }
      })
      .catch((reason) => {
        if (current) setError(String(reason));
      });
    return () => {
      current = false;
    };
  }, [mode, pin, request, selected]);

  useEffect(() => () => {
    const connection = call.current;
    call.current = null;
    connection?.dispose();
  }, [orgId]);
  useEffect(() => {
    if (status !== "ready") return;
    const timer = window.setInterval(
      () => setDuration((value) => value + 1),
      1000,
    );
    return () => clearInterval(timer);
  }, [status]);
  useEffect(() => {
    if (quota) quotaDialog.current?.showModal();
  }, [quota]);

  async function perform(label: string, action: () => Promise<void>) {
    setBusy(label);
    setError("");
    setNotice("");
    try {
      await action();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy("");
    }
  }

  async function saveDefinition(definition: Definition, item?: Agent) {
    const clean = { ...definition };
    for (const key of [
      "description",
      "role",
      "objective",
      "personality",
      "greeting",
      "conversation_guidance",
    ] as const) {
      clean[key] = clean[key]?.trim() || null;
    }
    return request<Agent>(item ? "/agents/" + item.id : "/agents", {
      method: item ? "PUT" : "POST",
      body: JSON.stringify(
        item
          ? { expected_revision: item.draft_revision, definition: clean }
          : clean,
      ),
    });
  }

  function save(publish: boolean) {
    void perform(publish ? "Publishing" : "Saving", async () => {
      const saved = await saveDefinition(draft, agent);
      if (publish) {
        await request("/agents/" + saved.id + "/publish", {
          method: "POST",
          body: JSON.stringify({ expected_revision: saved.draft_revision }),
        });
      }
      if (!agent)
        router.push("/dashboard/knowledge?agent=" + saved.id + "&setup=1");
      else await refresh();
      setNotice(publish ? "Agent published." : "Draft saved.");
    });
  }

  function publishAndOpenPlayground() {
    if (!agent) return;
    void perform("Publishing", async () => {
      await request("/agents/" + agent.id + "/publish", {
        method: "POST",
        body: JSON.stringify({ expected_revision: agent.draft_revision }),
      });
      router.push("/dashboard/playground?agent=" + agent.id);
    });
  }

  async function pinKnowledge(item: Agent, revision: string | null) {
    await saveDefinition(
      {
        ...item.draft,
        knowledge_revision: revision,
        allowed_tools: [
          ...new Set([...item.draft.allowed_tools, "search_knowledge"]),
        ],
      },
      item,
    );
    await refresh();
    setNotice(
      "Knowledge indexed and attached to the draft. Publish the agent to use it in calls.",
    );
  }

  function upload(file?: File) {
    if (!agent || !file || busy) return;
    const item = agent;
    void perform("Uploading document", async () => {
      if (file.size > 2 * 1024 * 1024 || !/\.(pdf|md|txt)$/i.test(file.name)) {
        throw new Error("Choose a PDF, Markdown, or text file up to 2 MB.");
      }
      const query = new URLSearchParams({ filename: file.name });
      if (pin) query.set("base_revision", pin);
      const uploadResult = request<{ revision: string }>(
        "/agents/" + item.id + "/knowledge/files?" + query,
        { method: "POST", body: file },
      );
      setBusy("Uploading and indexing document");
      const result = await uploadResult;
      await pinKnowledge(item, result.revision);
    });
  }

  function store(next: Source[]) {
    if (!agent || (pin && loadedPin !== pin)) return;
    const item = agent;
    void perform("Indexing knowledge", async () => {
      const result = next.length
        ? await request<{ revision: string }>(
            "/agents/" + item.id + "/knowledge",
            {
              method: "POST",
              body: JSON.stringify({ documents: next }),
            },
          )
        : { revision: null };
      await pinKnowledge(item, result.revision);
      setDocuments(next);
      setSource("");
      setBody("");
    });
  }

  function startCall() {
    if (!agent || !version || call.current?.active) return;
    setError("");
    followTranscript.current = true;
    setHasNewTranscript(false);
    setTranscript([]);
    setDuration(0);
    setMuted(false);
    setSpeaker(false);
    setActivity("listening");
    setQuality("");
    setRecording(undefined);
    orbMeter.current?.removeAttribute("style");
    const connection = new VoiceConnection({
      status: (next) => {
        setStatus(next);
        if (next === "ended") invalidateResources("conversations:");
      },
      activity: setActivity,
      connectionQuality: setQuality,
      recordingStatus: (status) => {
        if (call.current === connection) setRecording(status);
        if (
          status === "saved" ||
          status === "partial" ||
          status === "failed" ||
          status === "unavailable"
        )
          invalidateResources("conversations:");
      },
      levels: (microphone, output) => {
        orbMeter.current?.style.setProperty("--mic", String(microphone));
        orbMeter.current?.style.setProperty("--speaker", String(output));
      },
      event(event) {
        if (event.type === "transcript" && typeof event.text === "string") {
          if (!followTranscript.current) setHasNewTranscript(true);
          setTranscript((lines) => [
            ...lines,
            {
              role: event.role === "assistant" ? "Agent" : "You",
              text: event.text as string,
            },
          ]);
        }
        if (event.type === "error") {
          if (event.code === "provider_usage_limit") setQuota(true);
          else setError(String(event.message ?? "Voice connection failed."));
        }
      },
    });
    call.current = connection;
    void connection.start(
      api || window.location.origin,
      "/agents/" + agent.id + "/versions/" + version,
      getToken,
      undefined,
      {
        reportPlaybackDrain: true,
        recordingConsent: record,
      },
    );
  }

  function selectAgent(id: string) {
    setSelected(id);
    setDocuments([]);
    setVersion(versions[id]?.[0]?.version ?? 0);
    setNotice("");
    setError("");
  }

  const field = (
    label: string,
    key: keyof Definition,
    long = false,
    required = false,
  ) => (
    <label>
      {label}
      {long ? (
        <textarea
          required={required}
          maxLength={32000}
          value={String(draft[key] ?? "")}
          onChange={(event) =>
            setDraft({ ...draft, [key]: event.target.value })
          }
        />
      ) : (
        <input
          required={required}
          maxLength={120}
          value={String(draft[key] ?? "")}
          onChange={(event) =>
            setDraft({ ...draft, [key]: event.target.value })
          }
        />
      )}
    </label>
  );
  const selector = (
    <label>
      Agent
      <select
        value={selected}
        disabled={Boolean(busy) || active}
        onChange={(event) => selectAgent(event.target.value)}
      >
        <option value="">Choose an agent</option>
        {agents
          .filter((item) => mode !== "playground" || versions[item.id]?.length)
          .map((item) => (
            <option key={item.id} value={item.id}>
              {item.draft.name}
            </option>
          ))}
      </select>
    </label>
  );
  const title = {
    agents: "Agents",
    builder: agentId ? (agent?.draft.name ?? "Agent settings") : "New agent",
    knowledge: "Knowledge base",
    playground: "Playground",
  }[mode];
  const full = usage ? usage.used >= usage.limit : false;
  const hasPublished = agents.some((item) => versions[item.id]?.length);
  const phase = status === "ready" ? activity : status;
  const knowledgeIsPublished = Boolean(
    pin && pin === published[0]?.definition.knowledge_revision,
  );
  const sessionLabel = published.find((item) => item.version === version)
    ?.definition.name;
  return (
    <div className="studio" data-view={mode}>
      <header className="studio-heading">
        <div>
          <h1>{title}</h1>
          <p>
            {
              {
                agents: "Create and manage your voice agents.",
                builder: "Give your agent a voice and a clear purpose.",
                knowledge:
                  "Give your agents reliable information to work with.",
                playground: "Bring your published agents to life.",
              }[mode]
            }
          </p>
        </div>
        {mode === "agents" && agents.length > 0 && !full && (
          <Link className="btn studio-primary" href="/dashboard/agents/new">
            New agent
          </Link>
        )}
        {mode === "builder" && <Link href="/dashboard/agents">All agents</Link>}
      </header>
      {!loaded && (
        <div
          className="studio-skeleton"
          role="status"
          aria-label="Loading workspace"
        >
          <div className="studio-skeleton__hero">
            <i />
            <div>
              <i />
              <i />
              <i />
            </div>
          </div>
          <div className="studio-skeleton__grid">
            <i />
            <i />
          </div>
          <i className="studio-skeleton__bar" />
        </div>
      )}
      {error && (
        <p className="studio-error" role="alert">
          {error}
        </p>
      )}
      {created && agent && !notice && (
        <div className="studio-created" role="status">
          <span aria-hidden="true">✨</span>
          <div>
            <strong>Agent created</strong>
            <p>
              Your draft is saved. Review your settings, then publish to try it
              in Playground.
            </p>
          </div>
        </div>
      )}
      {(busy || notice) && (
        <p className="studio-notice" role="status">
          {busy || notice}
        </p>
      )}
      {loaded && mode === "agents" && (
        <>
          {!agents.length && !error && (
            <section className="studio-feature">
              <div className="studio-feature__copy">
                <h2>Create your first agent</h2>
                <p>
                  Give it a job, choose a voice, and hear it take its first call
                  in Playground.
                </p>
                <div className="studio-actions">
                  <Link
                    href="/dashboard/agents/new"
                    className="btn studio-primary"
                  >
                    <Plus size={17} aria-hidden="true" /> New agent
                  </Link>
                  <Link
                    href="/dashboard#templates-title"
                    className="studio-text-link"
                  >
                    Explore templates{" "}
                    <ArrowRight size={15} aria-hidden="true" />
                  </Link>
                </div>
              </div>
              <StudioArt
                gif="Animated Voice AI Agent Dashboard-1"
                still="cat-eared-robot-mascot"
              />
            </section>
          )}
          {!agents.length && !error && (
            <section
              className="studio-template-shelf"
              aria-labelledby="studio-template-title"
            >
              <h2 id="studio-template-title">Start with a template</h2>
              <div>
                {[
                  "customer-support",
                  "sales-discovery",
                  "appointment-assistant",
                ].map((slug) => (
                  <Link
                    key={slug}
                    href={"/dashboard/agents/new?template=" + slug}
                  >
                    <StudioArt gif={slug} still="mascot-waving" />
                    <span>
                      <strong>{templates[slug][0]}</strong>
                      <small>{templates[slug][2]} voice style</small>
                    </span>
                    <ArrowRight size={16} aria-hidden="true" />
                  </Link>
                ))}
              </div>
            </section>
          )}
          {agents.length > 0 && (
            <div className="studio-inventory-heading">
              <div>
                <h2>Your agents</h2>
                <p>
                  Open an agent to change its voice, instructions, or knowledge.
                </p>
              </div>
              <span className="studio-tag">{agents.length} active</span>
            </div>
          )}
          {agents.map((item) => {
            const live = versions[item.id]?.[0];
            return (
              <article className="studio-agent" key={item.id}>
                <StudioArt
                  gif="Neon Agent Orbit Animation"
                  still="mascot-confident"
                />
                <div>
                  <div className="studio-agent__title">
                    <h2>
                      <Link href={"/dashboard/agents/" + item.id}>
                        {item.draft.name}
                      </Link>
                    </h2>
                    <span className="studio-status" data-live={Boolean(live)}>
                      {live ? "● Published" : "● Draft"}
                    </span>
                  </div>
                  {item.draft.description && <p>{item.draft.description}</p>}
                  <p>
                    {live
                      ? "Published · v" +
                        live.version +
                        (live.version !== item.draft_revision
                          ? " · Draft changes"
                          : "")
                      : "Draft"}{" "}
                    ·{" "}
                    {item.draft.knowledge_revision
                      ? "Knowledge attached"
                      : "No knowledge"}{" "}
                    {item.updated_at &&
                      !Number.isNaN(Date.parse(item.updated_at)) && (
                        <>
                          {" "}
                          · Updated{" "}
                          {new Date(item.updated_at).toLocaleDateString()}
                        </>
                      )}
                  </p>
                </div>
                <div className="studio-actions studio-agent__actions">
                  <Link
                    className="studio-agent__edit"
                    href={"/dashboard/agents/" + item.id}
                  >
                    <Pencil size={15} aria-hidden="true" /> Edit agent
                  </Link>
                  {live && (
                    <Link
                      className="studio-agent__test"
                      href={"/dashboard/playground?agent=" + item.id}
                    >
                      <Play size={15} aria-hidden="true" /> Try a call
                    </Link>
                  )}
                  <button
                    disabled={Boolean(busy) || full}
                    onClick={() =>
                      void perform("Duplicating", async () => {
                        const duplicate = await saveDefinition({
                          ...item.draft,
                          name: item.draft.name.slice(0, 115) + " copy",
                          knowledge_revision: null,
                        });
                        router.push("/dashboard/agents/" + duplicate.id);
                      })
                    }
                  >
                    Duplicate
                  </button>
                  <button
                    disabled={Boolean(busy)}
                    onClick={() => {
                      if (window.confirm("Archive " + item.draft.name + "?"))
                        void perform("Archiving", async () => {
                          await request("/agents/" + item.id, {
                            method: "DELETE",
                          });
                          await refresh();
                        });
                    }}
                  >
                    Archive
                  </button>
                </div>
              </article>
            );
          })}
          {agents.length > 0 && (
            <section
              className="studio-next"
              aria-labelledby="studio-next-title"
            >
              <h2 id="studio-next-title">Keep building</h2>
              <div>
                <Link href="/dashboard/knowledge">
                  <span aria-hidden="true">📚</span>
                  <span>
                    <strong>Give your agent knowledge</strong>
                    <small>Connect documents, policies, and FAQs.</small>
                  </span>
                  <ArrowRight size={16} aria-hidden="true" />
                </Link>
                <Link
                  href={
                    hasPublished
                      ? "/dashboard/playground"
                      : "/dashboard/agents/" + agents[0].id
                  }
                >
                  <span aria-hidden="true">{hasPublished ? "🎙️" : "🚀"}</span>
                  <span>
                    <strong>
                      {hasPublished ? "Try a live call" : "Publish your draft"}
                    </strong>
                    <small>
                      {hasPublished
                        ? "Hear your published agent in Playground."
                        : "Make your agent available in Playground."}
                    </small>
                  </span>
                  <ArrowRight size={16} aria-hidden="true" />
                </Link>
              </div>
            </section>
          )}
          <aside className="studio-connect">
            <div className="studio-connect__copy">
              <span className="studio-tag">Coming soon</span>
              <h2>
                Meet your callers on the phone{" "}
                <span aria-hidden="true">✨</span>
              </h2>
              <p>
                Give your agent a number and welcome conversations beyond the
                browser.
              </p>
            </div>
            <StudioArt
              gif="Animated Lighthouse Beam Loop"
              still="mascot-waving"
            />
          </aside>
          {usage && (
            <footer className="studio-capacity">
              <span>
                <span className="studio-capacity__dot" /> {usage.used} of{" "}
                {usage.limit} active {usage.limit === 1 ? "agent" : "agents"}
              </span>
              <a
                className="studio-text-link"
                href="mailto:csyadav0513@gmail.com?subject=Baka-chan%20workspace%20access"
              >
                Request more access <ArrowRight size={15} aria-hidden="true" />
              </a>
            </footer>
          )}
        </>
      )}
      {loaded && mode === "builder" && (!agentId || agent) && (
        <div className="studio-builder-layout">
          <aside className="studio-builder-rail">
            <div className="studio-draft-preview">
              <StudioArt gif="happy-robot" still="cat-eared-robot-mascot" />
              <span className="studio-tag">
                {published.length
                  ? "Published · v" + published[0].version
                  : "Draft"}
              </span>
              <h2>{draft.name.trim() || "Your new agent"}</h2>
              <p>
                {draft.role?.trim() ||
                  "Define a role to give your agent a clear purpose."}
              </p>
              {draft.greeting?.trim() && (
                <blockquote>{draft.greeting}</blockquote>
              )}
            </div>
            <nav
              className="studio-builder-nav"
              aria-label="Agent builder sections"
            >
              <a href="#agent-identity">
                <span aria-hidden="true">✨</span> Identity
              </a>
              <a href="#agent-voice">
                <span aria-hidden="true">🎙️</span> Voice and personality
              </a>
              <a href="#agent-behavior">
                <span aria-hidden="true">💬</span> Behavior
              </a>
              <a href="#agent-advanced">
                <span aria-hidden="true">⚙️</span> Advanced settings
              </a>
              <a href="#agent-save">
                <span aria-hidden="true">✓</span> Review and save
              </a>
            </nav>
          </aside>
          <form
            className="studio-form"
            onSubmit={(event) => {
              event.preventDefault();
              save(
                (event.nativeEvent as SubmitEvent).submitter?.getAttribute(
                  "value",
                ) === "publish",
              );
            }}
          >
            <fieldset id="agent-identity" disabled={Boolean(busy)}>
              <legend>Identity</legend>
              <p>
                Define what your agent does and how it appears to your team.
              </p>
              <div className="studio-grid">
                {field("Name", "name", false, true)}
                {field("Role", "role")}
                {field("Description", "description")}
                {field("Objective", "objective")}
              </div>
            </fieldset>
            <fieldset id="agent-voice" disabled={Boolean(busy)}>
              <legend>Voice and personality</legend>
              <div className="studio-grid">
                <label>
                  Personality
                  <select
                    value={
                      ["Professional", "Friendly", "Casual"].includes(
                        draft.personality ?? "",
                      )
                        ? (draft.personality ?? "")
                        : "Custom"
                    }
                    onChange={(event) =>
                      setDraft({ ...draft, personality: event.target.value })
                    }
                  >
                    {["Professional", "Friendly", "Casual", "Custom"].map(
                      (item) => (
                        <option key={item}>{item}</option>
                      ),
                    )}
                  </select>
                </label>
                {!["Professional", "Friendly", "Casual"].includes(
                  draft.personality ?? "",
                ) && field("Custom personality", "personality")}
                <label>
                  Language
                  <select
                    value={draft.language}
                    onChange={(event) =>
                      setDraft({ ...draft, language: event.target.value })
                    }
                  >
                    <option value="en">English</option>
                    <option value="hi">Hindi</option>
                    <option value="hi-Latn">Hinglish</option>
                    {!["en", "hi", "hi-Latn"].includes(draft.language) && (
                      <option>{draft.language}</option>
                    )}
                  </select>
                </label>
                <label>
                  Voice
                  <select
                    value={draft.voice ?? ""}
                    onChange={(event) =>
                      setDraft({
                        ...draft,
                        voice: event.target.value || null,
                        model_provider: event.target.value
                          ? "empirio"
                          : draft.model_provider,
                        model: event.target.value
                          ? "qwen3-8-omni-flash-realtime"
                          : draft.model,
                      })
                    }
                  >
                    <option value="">Workspace default</option>
                    {voices.map((voice) => (
                      <option key={voice.name} value={voice.name}>
                        {voice.name}
                      </option>
                    ))}
                  </select>
                </label>
                {voices.find((voice) => voice.name === draft.voice)
                  ?.preview_url && (
                  <audio
                    controls
                    src={
                      voices.find((voice) => voice.name === draft.voice)
                        ?.preview_url
                    }
                  />
                )}
              </div>
            </fieldset>
            <fieldset
              id="agent-behavior"
              className="studio-behavior"
              disabled={Boolean(busy)}
            >
              <legend>Behavior</legend>
              <p>Describe how your agent should open, guide, and end calls.</p>
              {field("System instructions", "instructions", true, true)}
              {field("Opening greeting", "greeting", true)}
              {field(
                "Clarification, interruptions and ending calls",
                "conversation_guidance",
                true,
              )}
            </fieldset>
            <details id="agent-advanced">
              <summary>Advanced settings</summary>
              <div className="studio-grid">
                {field("IANA timezone (e.g. Asia/Kolkata)", "timezone")}
                <label>
                  Maximum call duration (seconds)
                  <input
                    type="number"
                    min={1}
                    max={3600}
                    required
                    value={draft.max_session_seconds ?? 300}
                    onChange={(event) =>
                      setDraft({
                        ...draft,
                        max_session_seconds: event.target.valueAsNumber,
                      })
                    }
                  />
                </label>
              </div>
            </details>
            {agent && (
              <Link href={"/dashboard/knowledge?agent=" + agent.id}>
                {agent.draft.knowledge_revision
                  ? "Manage connected knowledge"
                  : "Connect knowledge"}
              </Link>
            )}
            {!agent && full && (
              <p className="studio-notice">
                All agent slots are in use.{" "}
                <a href="mailto:csyadav0513@gmail.com?subject=Baka-chan%20workspace%20access">
                  Request more access
                </a>
                .
              </p>
            )}
            <div
              id="agent-save"
              className="studio-actions studio-builder-actions"
            >
              <button
                className="btn studio-primary"
                disabled={Boolean(busy) || (!agent && full)}
              >
                {agent ? "Save draft" : "Create draft"}
              </button>
              {agent && (
                <button
                  className="btn btn--ghost"
                  value="publish"
                  disabled={Boolean(busy)}
                >
                  Save and publish
                </button>
              )}
              {agent && published.length > 0 && (
                <Link href={"/dashboard/playground?agent=" + agent.id}>
                  Open Playground
                </Link>
              )}
            </div>
          </form>
        </div>
      )}
      {loaded && mode === "builder" && agentId && !agent && !error && (
        <p>Agent unavailable in this workspace.</p>
      )}
      {loaded && mode === "knowledge" && (
        <>
          {setup && agent && (
            <div className="studio-created" role="status">
              <span aria-hidden="true">✨</span>
              <div>
                <strong>{agent.draft.name} is ready to learn</strong>
                <p>
                  Add documents or context, then publish and start your first
                  conversation. You can also continue without knowledge.
                </p>
              </div>
            </div>
          )}
          {agents.length > 0 && (
            <div className="studio-toolbar studio-knowledge-toolbar">
              {selector}
              {agent && (
                <div className="studio-library-state">
                  <span className="studio-tag">
                    {knowledgeIsPublished
                      ? "Published"
                      : pin
                        ? "Draft changes"
                        : "No sources attached"}
                  </span>
                  {pin && !knowledgeIsPublished && (
                    <Link href={"/dashboard/agents/" + agent.id}>
                      Review and publish{" "}
                      <ArrowRight size={15} aria-hidden="true" />
                    </Link>
                  )}
                </div>
              )}
            </div>
          )}
          {!agent && !error && (
            <section className="studio-feature studio-feature--knowledge">
              <div className="studio-feature__copy">
                <h2>Give your agent the right answers</h2>
                <p>
                  Attach documents, policies, and FAQs to an agent. Publish the
                  updated draft to bring them into calls.
                </p>
                {!agents.length && (
                  <Link
                    className="btn studio-primary"
                    href="/dashboard/agents/new"
                  >
                    Create an agent <ArrowRight size={16} aria-hidden="true" />
                  </Link>
                )}
              </div>
              <StudioArt
                gif="Animated Knowledge Stack with Glowing Ideas-3"
                still="mascot-confident"
              />
            </section>
          )}
          {agent && (
            <div className="studio-knowledge-intro">
              <div>
                <span className="studio-eyebrow">YOUR AGENT&apos;S LIBRARY</span>
                <h2>
                  Good answers start here <span aria-hidden="true">✨</span>
                </h2>
                <p>
                  Give {agent.draft.name} the information it needs to help with
                  confidence.
                </p>
              </div>
              <StudioArt
                gif="Animated Knowledge Upload and Organization-2"
                still="mascot-confident"
              />
            </div>
          )}
          {agent && (
            <div className="studio-columns studio-library-layout">
              <section className="studio-panel studio-library">
                <header className="studio-panel-heading">
                  <span className="studio-icon">
                    <FileText size={19} aria-hidden="true" />
                  </span>
                  <div>
                    <h2>Documents</h2>
                    <p>PDF, Markdown or text, up to 2 MB.</p>
                  </div>
                </header>
                <label
                  className="studio-drop"
                  onDragOver={(event) => event.preventDefault()}
                  onDrop={(event) => {
                    event.preventDefault();
                    upload(event.dataTransfer.files[0]);
                  }}
                >
                  <span className="studio-upload-icon">
                    <ArrowDownToLine size={22} aria-hidden="true" />
                  </span>
                  <strong>Drop your document here</strong>
                  <span>PDF, Markdown or text · up to 2 MB</span>
                  <span className="studio-upload-button">
                    Browse files <ArrowRight size={14} aria-hidden="true" />
                  </span>
                  <input
                    type="file"
                    accept=".pdf,.md,.txt"
                    disabled={Boolean(busy)}
                    onChange={(event) => {
                      upload(event.target.files?.[0]);
                      event.target.value = "";
                    }}
                  />
                </label>
                <h3 className="studio-sources-heading">
                  Attached sources <span>{documents.length}</span>
                </h3>
                {pin && pin !== published[0]?.definition.knowledge_revision && (
                  <p>
                    Draft knowledge. Publish the agent to use these sources.
                  </p>
                )}
                {!documents.length && (
                  <div className="studio-sources-empty">
                    <span aria-hidden="true">📚</span>
                    <div>
                      <strong>Your library is ready</strong>
                      <p>Add a document or a note to get started.</p>
                    </div>
                  </div>
                )}
                {documents.map((doc) => (
                  <div className="studio-source" key={doc.source}>
                    <span className="studio-source__name">
                      <span className="studio-source__icon">
                        <FileText size={16} aria-hidden="true" />
                      </span>
                      <span>
                        <strong>{doc.source}</strong>
                        <small>Ready to use</small>
                      </span>
                    </span>
                    <div className="studio-actions">
                      <button
                        disabled={Boolean(busy)}
                        onClick={() => {
                          setSource(doc.source);
                          setBody(doc.text);
                        }}
                      >
                        Edit text
                      </button>
                      <button
                        disabled={Boolean(busy)}
                        onClick={() =>
                          store(
                            documents.filter(
                              (item) => item.source !== doc.source,
                            ),
                          )
                        }
                      >
                        Remove
                      </button>
                    </div>
                  </div>
                ))}
                <Link href={"/dashboard/agents/" + agent.id}>
                  Open agent to publish
                </Link>
              </section>
              <form
                className="studio-panel"
                onSubmit={(event) => {
                  event.preventDefault();
                  store([
                    ...documents.filter((doc) => doc.source !== source.trim()),
                    { source: source.trim(), text: body },
                  ]);
                }}
              >
                <header className="studio-panel-heading">
                  <span className="studio-icon">
                    <BookOpen size={19} aria-hidden="true" />
                  </span>
                  <div>
                    <h2>
                      Custom context <span aria-hidden="true">✍️</span>
                    </h2>
                    <p>
                      Add business information, policies, or question and answer
                      pairs.
                    </p>
                  </div>
                </header>
                <label>
                  Source name
                  <input
                    required
                    maxLength={120}
                    placeholder="e.g. Returns policy"
                    value={source}
                    onChange={(event) => setSource(event.target.value)}
                  />
                </label>
                <label>
                  Reference text
                  <textarea
                    required
                    maxLength={32000}
                    placeholder="Add the details your agent should know…"
                    value={body}
                    onChange={(event) => setBody(event.target.value)}
                  />
                </label>
                <button
                  className="btn studio-context-save"
                  disabled={Boolean(busy) || Boolean(pin && loadedPin !== pin)}
                >
                  Save source <ArrowRight size={15} aria-hidden="true" />
                </button>
              </form>
            </div>
          )}
          {agent && (
            <div className="studio-flow-next">
              <div>
                <strong>Ready to try {agent.draft.name}?</strong>
                <p>Publish the current draft and open Playground.</p>
              </div>
              <button
                className="btn studio-primary"
                disabled={Boolean(busy) || Boolean(pin && loadedPin !== pin)}
                onClick={publishAndOpenPlayground}
              >
                {busy === "Publishing" ? "Publishing…" : "Publish and continue"}{" "}
                <ArrowRight size={16} aria-hidden="true" />
              </button>
            </div>
          )}
          <aside className="studio-roadmap">
            <span className="studio-icon">
              <Globe2 size={20} aria-hidden="true" />
            </span>
            <div>
              <h2>Website knowledge</h2>
              <p>
                Connect help centers and public websites as knowledge sources.
              </p>
            </div>
            <span className="studio-tag">Coming soon</span>
          </aside>
        </>
      )}
      {loaded && mode === "playground" && (
        <>
          {hasPublished && (
            <div className="studio-grid studio-toolbar">
              {selector}
              <label>
                Published version
                <select
                  value={version || ""}
                  disabled={active || !agent}
                  onChange={(event) => setVersion(Number(event.target.value))}
                >
                  <option value="">Choose a version</option>
                  {published.map((item) => (
                    <option key={item.version} value={item.version}>
                      Version {item.version}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          )}
          <div className="studio-play-intro">
            <div>
              <span className="studio-eyebrow">YOUR VOICE STUDIO</span>
              <h2>
                Let’s bring {sessionLabel || "your agent"} to life{" "}
                <span aria-hidden="true">🎙️</span>
              </h2>
              <p>
                Start a conversation, listen, and see how it responds in real
                time.
              </p>
            </div>
            <StudioArt
              gif="ChatGPT GIF Dec 4, 2026, 04_34_36 PM-6"
              still="daimon-mascot"
            />
          </div>
          <div className="studio-columns studio-play-layout">
            <section className="studio-panel studio-call" data-phase={phase}>
              <div className="studio-call__meta">
                <span>
                  <Radio size={15} aria-hidden="true" />{" "}
                  {sessionLabel || "Voice session"}
                </span>
                <span className="studio-session-chip">
                  {active
                    ? Math.floor(duration / 60) +
                      ":" +
                      String(duration % 60).padStart(2, "0")
                    : version
                      ? "Version " + version
                      : "No agent selected"}
                </span>
              </div>
              <div className="studio-orb" ref={orbMeter} aria-hidden="true">
                <i />
                <i />
                <i />
                <div className="studio-orb__core">
                  <AudioLines size={38} />
                </div>
              </div>
              <div className="studio-call__state" role="status">
                <h2>
                  {status === "ready"
                    ? activity
                    : status === "ended"
                      ? transcript.length
                        ? "Conversation ended"
                        : !hasPublished
                          ? "Your voice studio"
                          : "Ready to talk"
                      : status === "ending"
                        ? "Ending conversation"
                        : "Connecting"}
                </h2>
                <p>
                  {active
                    ? quality
                      ? "Connection " + quality
                      : "Live audio session"
                    : !hasPublished
                      ? "Publish an agent to start a live conversation."
                      : transcript.length
                        ? "Your conversation is complete. Start another whenever you’re ready."
                        : "Your agent is ready when you are."}
                </p>
              </div>
              {recording && (
                <p className="studio-recording" role="status">
                  {
                    {
                      recording: "Recording both speakers",
                      saving: "Saving recording…",
                      saved: "Recording saved",
                      partial: "Partial recording saved",
                      unavailable: "Recording unavailable",
                      failed: "Recording could not be saved",
                    }[recording]
                  }
                </p>
              )}
              {!active && hasPublished && (
                <label className="studio-check">
                  <input
                    type="checkbox"
                    checked={record}
                    onChange={(event) => setRecord(event.target.checked)}
                  />{" "}
                  Record both speakers and save audio to this workspace
                </label>
              )}
              <div className="studio-actions">
                {active ? (
                  <>
                    <button className="btn" onClick={() => call.current?.end()}>
                      End conversation
                    </button>
                    <button
                      aria-pressed={muted}
                      onClick={() => {
                        call.current?.setMuted(!muted);
                        setMuted(!muted);
                      }}
                    >
                      {muted ? "Unmute microphone" : "Mute microphone"}
                    </button>
                    <button
                      aria-pressed={speaker}
                      onClick={() => {
                        call.current?.setSpeakerMuted(!speaker);
                        setSpeaker(!speaker);
                      }}
                    >
                      {speaker ? "Unmute speaker" : "Mute speaker"}
                    </button>
                  </>
                ) : hasPublished ? (
                  <button
                    className="btn studio-primary"
                    disabled={!agent || !version}
                    onClick={startCall}
                  >
                    Start conversation
                  </button>
                ) : (
                  <Link className="btn studio-primary" href="/dashboard/agents">
                    Go to Agents <ArrowRight size={16} aria-hidden="true" />
                  </Link>
                )}
              </div>
            </section>
            <section
              className="studio-panel studio-transcript"
              aria-live="polite"
            >
              <header className="studio-transcript__heading">
                <FileText size={18} aria-hidden="true" />
                <h2>Session transcript</h2>
                <span className="studio-tag">
                  {active ? "Live" : transcript.length ? "Ended" : "Standby"}
                </span>
              </header>
              <div
                className="studio-transcript__scroll"
                ref={transcriptViewport}
                role="region"
                aria-label="Conversation transcript"
                tabIndex={0}
                onScroll={(event) => {
                  const element = event.currentTarget;
                  const nearBottom =
                    element.scrollHeight -
                      element.scrollTop -
                      element.clientHeight <
                    56;
                  followTranscript.current = nearBottom;
                  if (nearBottom) setHasNewTranscript(false);
                }}
              >
                {!transcript.length && (
                  <div className="studio-transcript__empty">
                    {active ? (
                      <span className="studio-icon">
                        <BookOpen size={22} aria-hidden="true" />
                      </span>
                    ) : (
                      <StudioArt
                        gif="ChatGPT GIF Dec 4, 2026, 04_34_23 PM-2"
                        still="mascot-hovering"
                      />
                    )}
                    <h3>Waiting for a conversation</h3>
                    <p>Both sides of the call appear here as you speak.</p>
                  </div>
                )}
                {transcript.map((line, index) => (
                  <div
                    className="studio-line"
                    data-role={line.role}
                    key={index}
                  >
                    <span className="studio-line__avatar" aria-hidden="true">
                      {line.role === "Agent" ? "✦" : "●"}
                    </span>
                    <div>
                      <strong>{line.role}</strong>
                      <p>{line.text}</p>
                    </div>
                  </div>
                ))}
              </div>
              {hasNewTranscript && (
                <button
                  className="studio-jump"
                  onClick={() => {
                    followTranscript.current = true;
                    setHasNewTranscript(false);
                    transcriptViewport.current?.scrollTo({
                      top: transcriptViewport.current.scrollHeight,
                      behavior: window.matchMedia(
                        "(prefers-reduced-motion: reduce)",
                      ).matches
                        ? "instant"
                        : "smooth",
                    });
                  }}
                >
                  ↓ New messages
                </button>
              )}
              {!active && transcript.length > 0 && (
                <div className="studio-actions">
                  <Link href="/dashboard/conversations">
                    View conversation logs
                  </Link>
                  <Link href="/dashboard/analytics">View analytics</Link>
                </div>
              )}
            </section>
          </div>
          {!active && (
            <div className="studio-play-tips">
              <span aria-hidden="true">💡</span>
              <div>
                <strong>Make it your own</strong>
                <p>
                  Ask a question from your knowledge base or try a customer
                  scenario. Edit the agent whenever you want to refine its
                  answers.
                </p>
              </div>
              {agent && (
                <Link href={"/dashboard/agents/" + agent.id}>
                  Edit agent <ArrowRight size={15} aria-hidden="true" />
                </Link>
              )}
            </div>
          )}
          <dialog
            className="studio-quota"
            ref={quotaDialog}
            aria-labelledby="studio-quota-title"
            onClose={() => setQuota(false)}
          >
            <Image
              src="/gif/ai-recharge.webp"
              alt=""
              width={354}
              height={200}
              unoptimized
            />
            <h2 id="studio-quota-title">Oops! We&apos;re out of AI juice.</h2>
            <p>
              Baka-chan is an independent project running on limited AI credits.
              Our voice agents need a little recharge.
            </p>
            <div className="studio-actions">
              <a
                className="btn"
                href="mailto:csyadav0513@gmail.com?subject=Baka-chan%20access"
              >
                Get in touch
              </a>
              <Link href="/dashboard">Back to dashboard</Link>
            </div>
          </dialog>
        </>
      )}
    </div>
  );
}
