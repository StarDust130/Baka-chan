"use client";

import {
  ClerkProvider,
  OrganizationSwitcher,
  SignInButton,
  UserButton,
  useAuth,
} from "@clerk/nextjs";
import { useEffect, useRef, useState } from "react";

type Agent = { id: string; draft: { name: string }; draft_revision: number };
type Published = { version: number };
type Log = {
  id: number;
  path: string;
  status: string;
  duration: string;
  requestId: string | null;
  body: unknown;
};
const initialDraft = JSON.stringify(
  {
    name: "Demo agent",
    instructions: "Use the published knowledge.",
    allowed_tools: ["search_knowledge"],
  },
  null,
  2,
);
const initialKnowledge = JSON.stringify(
  { documents: [{ source: "Demo FAQ", text: "Our office opens at 9 am." }] },
  null,
  2,
);
const json = (value: unknown): RequestInit => ({
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(value),
});

export function PlaygroundEntry({
  publishableKey,
  apiBase,
}: {
  publishableKey?: string;
  apiBase: string;
}) {
  if (!publishableKey)
    return (
      <p>
        Set NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY in apps/web/.env.local and restart
        Next.js.
      </p>
    );
  return (
    <ClerkProvider publishableKey={publishableKey}>
      <Workspace apiBase={apiBase} />
    </ClerkProvider>
  );
}

function Workspace({ apiBase }: { apiBase: string }) {
  const { isLoaded, isSignedIn, orgId, orgRole, sessionId } = useAuth();
  if (!isLoaded) return <p role="status">Loading Clerk…</p>;
  if (!isSignedIn)
    return (
      <section>
        <h2>Sign in</h2>
        <SignInButton mode="modal">
          <button>Sign in with Clerk</button>
        </SignInButton>
      </section>
    );
  return (
    <>
      <section className="workspace">
        <div>
          <h2>Organization</h2>
          <p>
            {orgId
              ? `${orgId} · ${orgRole}`
              : "Choose an organization to make protected requests."}
          </p>
        </div>
        <OrganizationSwitcher hidePersonal />
        <UserButton />
      </section>
      {orgId && (
        <ApiPanel
          key={`${sessionId}:${orgId}`}
          orgId={orgId}
          apiBase={apiBase}
        />
      )}
    </>
  );
}

function ApiPanel({ apiBase, orgId }: { apiBase: string; orgId: string }) {
  const { getToken } = useAuth();
  const [agents, setAgents] = useState<Agent[]>([]);
  const [agentId, setAgentId] = useState("");
  const [revision, setRevision] = useState<number | null>(null);
  const [draft, setDraft] = useState(initialDraft);
  const [savedDraft, setSavedDraft] = useState("");
  const [knowledge, setKnowledge] = useState(initialKnowledge);
  const [knowledgeRevision, setKnowledgeRevision] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [versions, setVersions] = useState<Published[]>([]);
  const [version, setVersion] = useState("");
  const [query, setQuery] = useState("office opens");
  const [logs, setLogs] = useState<Log[]>([]);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const active = useRef<AbortController | null>(null);
  const logId = useRef(0);
  useEffect(() => () => active.current?.abort(), []);

  const agentPath = "/agents/" + encodeURIComponent(agentId.trim());
  const versionPath = `${agentPath}/versions/${encodeURIComponent(version.trim())}`;

  function adopt(agent: Agent) {
    setAgentId(agent.id);
    setRevision(agent.draft_revision);
    const definition = JSON.stringify(agent.draft, null, 2);
    setSavedDraft(definition);
    setDraft(definition);
  }

  function selectAgent(id: string) {
    setAgentId(id);
    setRevision(null);
    setSavedDraft("");
    setKnowledgeRevision("");
    setVersion("");
    setVersions([]);
    setFile(null);
  }

  async function request<T>(
    path: string,
    init: RequestInit = {},
    protectedRoute = true,
    signal?: AbortSignal,
  ): Promise<T> {
    let result: unknown;
    let status = "Client error";
    let requestId: string | null = null;
    let started = performance.now();
    try {
      const token = protectedRoute
        ? await getToken({ skipCache: true, organizationId: orgId })
        : null;
      if (protectedRoute && !token)
        throw new Error("Clerk did not return a session token.");
      signal?.throwIfAborted();
      const headers = new Headers(init.headers);
      if (token) headers.set("Authorization", `Bearer ${token}`);
      const deadline = AbortSignal.timeout(120_000);
      started = performance.now();
      const response = await fetch(
        `${apiBase.replace(/\/+$/, "")}/api/v1${path}`,
        {
          ...init,
          headers,
          signal: signal ? AbortSignal.any([signal, deadline]) : deadline,
          redirect: "error",
          cache: "no-store",
        },
      );
      status = `${response.status}${response.statusText ? " " + response.statusText : ""}`;
      requestId = response.headers.get("X-Request-ID");
      const raw = await response.text();
      if (raw) {
        try {
          result = JSON.parse(raw);
        } catch {
          result = raw;
        }
      }
      if (response.status === 401)
        throw new Error("Session rejected. Sign in again and retry.");
      if (!response.ok)
        throw new Error(
          `API returned ${response.status}. See the response below.`,
        );
      return result as T;
    } catch (error) {
      if (error instanceof TypeError) {
        const message =
          "Could not reach the API. Check its URL, server, and CORS settings.";
        result ??= message;
        throw new Error(message, { cause: error });
      }
      result ??= error instanceof Error ? error.message : String(error);
      throw error;
    } finally {
      if (!signal?.aborted) {
        const entry = {
          id: ++logId.current,
          path: `${init.method ?? "GET"} /api/v1${path}`,
          status,
          requestId,
          duration: `${(performance.now() - started).toFixed(0)} ms`,
          body: result ?? "(empty response)",
        };
        setLogs((items) => [entry, ...items].slice(0, 10));
      }
    }
  }

  async function run(action: (signal: AbortSignal) => Promise<void>) {
    if (active.current) return;
    const controller = new AbortController();
    active.current = controller;
    setBusy(true);
    setNotice("");
    try {
      await action(controller.signal);
    } catch (error) {
      if (!controller.signal.aborted)
        setNotice(error instanceof Error ? error.message : String(error));
    } finally {
      active.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  return (
    <>
      <p className="endpoint">API · {apiBase}</p>
      <fieldset disabled={busy}>
        <section>
          <h2>Connection & access</h2>
          <div className="actions">
            <button
              onClick={() =>
                run(async (s) => {
                  await request("/health", {}, false, s);
                })
              }
            >
              Health
            </button>
            <button
              onClick={() =>
                run(async (s) => {
                  await request("/ready", {}, false, s);
                })
              }
            >
              Readiness
            </button>
            <button
              onClick={() =>
                run(async (s) => {
                  await request("/auth/me", {}, true, s);
                })
              }
            >
              Current access
            </button>
          </div>
        </section>
        <section>
          <h2>Agent draft</h2>
          <div className="actions">
            <button
              onClick={() =>
                run(async (s) =>
                  setAgents(
                    await request<Agent[]>("/agents?limit=100", {}, true, s),
                  ),
                )
              }
            >
              List agents
            </button>
            <select
              aria-label="Listed agents"
              value={agents.some((a) => a.id === agentId) ? agentId : ""}
              onChange={(e) => {
                const selected = agents.find((a) => a.id === e.target.value);
                if (selected) {
                  selectAgent(selected.id);
                  adopt(selected);
                }
              }}
            >
              <option value="">Select listed agent</option>
              {agents.map((agent) => (
                <option key={agent.id} value={agent.id}>
                  {agent.draft.name} · {agent.id}
                </option>
              ))}
            </select>
          </div>
          <label>
            Agent ID
            <input
              value={agentId}
              onChange={(e) => selectAgent(e.target.value)}
              placeholder="Paste an ID or choose from the list"
            />
          </label>
          <p>Loaded draft revision · {revision ?? "—"}</p>
          <label>
            Draft definition (JSON)
            <textarea
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              rows={9}
              spellCheck={false}
            />
          </label>
          <div className="actions">
            <button
              onClick={() =>
                run(async (s) => {
                  const agent = await request<Agent>(
                    "/agents",
                    { method: "POST", ...json(JSON.parse(draft)) },
                    true,
                    s,
                  );
                  selectAgent(agent.id);
                  adopt(agent);
                  setAgents((items) => [agent, ...items]);
                })
              }
            >
              Create agent
            </button>
            <button
              disabled={!agentId.trim()}
              onClick={() =>
                run(async (s) =>
                  adopt(await request<Agent>(agentPath, {}, true, s)),
                )
              }
            >
              Load draft
            </button>
            <button
              disabled={revision === null}
              onClick={() =>
                run(async (s) => {
                  const agent = await request<Agent>(
                    agentPath,
                    {
                      method: "PUT",
                      ...json({
                        expected_revision: revision,
                        definition: JSON.parse(draft),
                      }),
                    },
                    true,
                    s,
                  );
                  adopt(agent);
                  setAgents((items) =>
                    items.map((item) => (item.id === agent.id ? agent : item)),
                  );
                })
              }
            >
              Save draft
            </button>
            <button
              disabled={revision === null || draft !== savedDraft}
              title={
                draft !== savedDraft
                  ? "Save the draft before publishing"
                  : undefined
              }
              onClick={() =>
                run(async (s) => {
                  setVersion(
                    String(
                      (
                        await request<Published>(
                          `${agentPath}/publish`,
                          {
                            method: "POST",
                            ...json({ expected_revision: revision }),
                          },
                          true,
                          s,
                        )
                      ).version,
                    ),
                  );
                })
              }
            >
              Publish saved draft
            </button>
            <button
              disabled={!agentId.trim()}
              onClick={() => {
                if (!window.confirm("Archive this agent?")) return;
                void run(async (s) => {
                  await request(agentPath, { method: "DELETE" }, true, s);
                  setAgents((items) =>
                    items.filter((item) => item.id !== agentId.trim()),
                  );
                  selectAgent("");
                  setDraft(initialDraft);
                });
              }}
            >
              Archive agent
            </button>
          </div>
        </section>
        <section>
          <h2>Knowledge</h2>
          <p>Upload a revision, pin it in the draft, then save and publish.</p>
          <label>
            Named documents (JSON)
            <textarea
              value={knowledge}
              onChange={(e) => setKnowledge(e.target.value)}
              rows={5}
              spellCheck={false}
            />
          </label>
          <div className="actions">
            <button
              disabled={!agentId.trim()}
              onClick={() =>
                run(async (s) => {
                  const saved = await request<{ revision: string }>(
                    `${agentPath}/knowledge`,
                    { method: "POST", ...json(JSON.parse(knowledge)) },
                    true,
                    s,
                  );
                  setKnowledgeRevision(saved.revision);
                })
              }
            >
              Upload JSON
            </button>
            <button
              disabled={!agentId.trim()}
              onClick={() =>
                run(async (s) => {
                  await request(`${agentPath}/knowledge`, {}, true, s);
                })
              }
            >
              List revisions
            </button>
          </div>
          <label>
            Document file
            <input
              key={agentId}
              type="file"
              accept=".pdf,.md,.markdown,.txt"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </label>
          <button
            disabled={!agentId.trim() || !file}
            onClick={() =>
              run(async (s) => {
                if (!file) return;
                const saved = await request<{ revision: string }>(
                  `${agentPath}/knowledge/files?filename=${encodeURIComponent(file.name)}`,
                  {
                    method: "POST",
                    headers: { "Content-Type": "application/octet-stream" },
                    body: file,
                  },
                  true,
                  s,
                );
                setKnowledgeRevision(saved.revision);
              })
            }
          >
            Upload file
          </button>
          <label>
            Knowledge revision
            <input
              value={knowledgeRevision}
              onChange={(e) => setKnowledgeRevision(e.target.value)}
            />
          </label>
          <div className="actions">
            <button
              disabled={!agentId.trim() || !knowledgeRevision.trim()}
              onClick={() =>
                run(async (s) => {
                  await request(
                    `${agentPath}/knowledge/${encodeURIComponent(knowledgeRevision.trim())}`,
                    {},
                    true,
                    s,
                  );
                })
              }
            >
              Read revision
            </button>
            <button
              disabled={!knowledgeRevision.trim() || revision === null}
              onClick={() =>
                run(async () => {
                  const definition = JSON.parse(draft);
                  if (
                    !definition ||
                    typeof definition !== "object" ||
                    Array.isArray(definition)
                  )
                    throw new Error("Draft definition must be a JSON object.");
                  setDraft(
                    JSON.stringify(
                      {
                        ...definition,
                        knowledge_revision: knowledgeRevision.trim(),
                      },
                      null,
                      2,
                    ),
                  );
                  setNotice(
                    "Revision added to the draft editor. Save draft, then publish.",
                  );
                })
              }
            >
              Pin in draft editor
            </button>
          </div>
        </section>
        <section>
          <h2>Published versions & retrieval</h2>
          <div className="actions">
            <button
              disabled={!agentId.trim()}
              onClick={() =>
                run(async (s) => {
                  setVersions(
                    await request<Published[]>(
                      `${agentPath}/versions?limit=100`,
                      {},
                      true,
                      s,
                    ),
                  );
                })
              }
            >
              List versions
            </button>
            <select
              aria-label="Listed versions"
              value={
                versions.some((v) => String(v.version) === version)
                  ? version
                  : ""
              }
              onChange={(e) => setVersion(e.target.value)}
            >
              <option value="">Select listed version</option>
              {versions.map((v) => (
                <option key={v.version} value={v.version}>
                  Version {v.version}
                </option>
              ))}
            </select>
          </div>
          <label>
            Version number
            <input
              value={version}
              inputMode="numeric"
              onChange={(e) => setVersion(e.target.value)}
            />
          </label>
          <label>
            Search query
            <input
              value={query}
              maxLength={512}
              onChange={(e) => setQuery(e.target.value)}
            />
          </label>
          <div className="actions">
            <button
              disabled={!agentId.trim() || !version.trim()}
              onClick={() =>
                run(async (s) => {
                  await request(versionPath, {}, true, s);
                })
              }
            >
              Read version
            </button>
            <button
              disabled={!agentId.trim() || !version.trim() || !query.trim()}
              onClick={() =>
                run(async (s) => {
                  await request(
                    `${versionPath}/knowledge/search`,
                    { method: "POST", ...json({ query }) },
                    true,
                    s,
                  );
                })
              }
            >
              Search knowledge
            </button>
          </div>
        </section>
      </fieldset>
      <p role="status">{busy ? "Request in progress…" : notice}</p>
      <section>
        <div className="actions">
          <h2>API responses</h2>
          <button disabled={!logs.length} onClick={() => setLogs([])}>
            Clear
          </button>
        </div>
        <p>
          Latest 10 responses. Request timing starts after Clerk issues the
          token.
        </p>
        {logs.map((entry, i) => (
          <details key={entry.id} open={i === 0}>
            <summary>
              {entry.path} · {entry.status} · {entry.duration}
            </summary>
            {entry.requestId && <p>Request ID · {entry.requestId}</p>}
            <pre>
              {typeof entry.body === "string"
                ? entry.body
                : JSON.stringify(entry.body, null, 2)}
            </pre>
          </details>
        ))}
      </section>
    </>
  );
}
