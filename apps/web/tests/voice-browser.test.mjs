import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { after, before, test } from "node:test";

import ts from "typescript";

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const heartbeat = 60;
const deadline = 6000;
const documentUrl = new URL("../src/app/voice-connection.ts", import.meta.url);
const recordingUrl = new URL("../src/app/call-recording.ts", import.meta.url);
const workletUrl = new URL("../public/voice-audio.js", import.meta.url);
const sourceRoot = new URL("../src/", import.meta.url);
const playbackBaseline = process.env.VOICE_PLAYBACK_BASELINE;

function playbackSource(path, url) {
  return playbackBaseline
    ? execFileSync("git", ["show", `${playbackBaseline}:${path}`], {
        encoding: "utf8",
      })
    : readFile(url, "utf8");
}

let browser;
let server;
let origin;
let downloadFixture;

async function demoFixture() {
  // Load the real demo component in Chromium with a simulated voice server.
  const dom = require.resolve("react-dom");
  const scheduler = createRequire(dom).resolve("scheduler");
  const dependencies = {
    react: join(dirname(require.resolve("react")), "cjs/react.production.js"),
    "react/jsx-runtime": join(
      dirname(require.resolve("react")),
      "cjs/react-jsx-runtime.production.js",
    ),
    "react-dom": join(dirname(dom), "cjs/react-dom.production.js"),
    "react-dom/client": join(
      dirname(dom),
      "cjs/react-dom-client.production.js",
    ),
    scheduler: join(dirname(scheduler), "cjs/scheduler.production.js"),
  };
  const dependencySources = await Promise.all(
    Object.entries(dependencies).map(async ([name, path]) => [
      name,
      await readFile(path, "utf8"),
    ]),
  );
  const appModules = {
    "./demo": "features/demo/loan-agent-demo.tsx",
    "./studio": "features/dashboard/studio/studio.tsx",
    "../../../app/voice-connection": "app/voice-connection.ts",
    "./conversation-logs": "features/dashboard/conversations/conversation-logs.tsx",
    "./analytics-dashboard": "features/dashboard/analytics/analytics-dashboard.tsx",
    "./analytics-api": "features/dashboard/analytics/analytics-api.ts",
    "../conversations/conversation-api": "features/dashboard/conversations/conversation-api.ts",
    "./recording-review": "features/dashboard/conversations/recording-review.tsx",
    "./conversation-api": "features/dashboard/conversations/conversation-api.ts",
    "./conversations/conversation-api": "features/dashboard/conversations/conversation-api.ts",
    "./settings-panel": "features/dashboard/settings-panel.tsx",
    "../resource-cache": "features/dashboard/resource-cache.ts",
    "./resource-cache": "features/dashboard/resource-cache.ts",
    "../../app/voice-connection": "app/voice-connection.ts",
    "./call-recording": "app/call-recording.ts",
  };
  const appSources = await Promise.all(
    Object.entries(appModules).map(async ([name, filename]) => {
      const source = await readFile(new URL(filename, sourceRoot), "utf8");
      return [
        name,
        ts.transpileModule(source, {
          compilerOptions: {
            target: ts.ScriptTarget.ES2022,
            module: ts.ModuleKind.CommonJS,
            jsx: ts.JsxEmit.ReactJSX,
            esModuleInterop: true,
          },
        }).outputText,
      ];
    }),
  );
  const factories = [
    ...dependencySources,
    ...appSources,
    [
      "next/link",
      'module.exports = (props) => require("react").createElement("a", props);',
    ],
    [
      "@clerk/nextjs",
      `const getToken = async () => window.fixtureIdentity?.token ?? window.fixtureIdentity?.userId ?? (window.demoSignedIn ? "test-session-token" : null);
      exports.useAuth = () => ({
        isLoaded: true, isSignedIn: window.demoSignedIn === true,
        ...window.fixtureIdentity, getToken,
      });
      exports.useUser = () => ({ isLoaded: true, user: window.fixtureUser ?? null });
      exports.useOrganization = () => ({ isLoaded: true, organization: window.fixtureOrganization ?? null });
      exports.useClerk = () => ({ openUserProfile() {}, openOrganizationProfile() {}, openCreateOrganization() {} });
      exports.UserAvatar = () => null;`,
    ],
    [
      "next/navigation",
      `const { useSyncExternalStore } = require("react");
      function subscribe(callback) {
        addEventListener("popstate", callback);
        return () => removeEventListener("popstate", callback);
      }
      const pushState = history.pushState.bind(history);
      history.pushState = (...args) => {
        pushState(...args);
        dispatchEvent(new PopStateEvent("popstate"));
      };
      exports.useRouter = () => ({ push: (url) => history.pushState({}, "", url), prefetch: () => {} });
      exports.useSearchParams = () => new URLSearchParams(useSyncExternalStore(subscribe, () => location.search));`,
    ],
    ["./demo.css", ""],
    ["./studio.css", ""],
    ["./recording-review.css", ""],
    ["next/image", 'module.exports = (props) => require("react").createElement("img", props);'],
    [
      "@animate-ui/react/icons",
      "exports.AnimateIcon = ({ children }) => children;",
    ],
    [
      "../../components/animate-ui/icons/hugeicons/audio-lines",
      "exports.AudioLines = () => null;",
    ],
    [
      "@/components/animate-ui/icons/hugeicons/audio-lines",
      "exports.AudioLines = () => null;",
    ],
    [
      "@/components/animate-ui/icons/hugeicons/message-square-more",
      "exports.MessageSquareMore = () => null;",
    ],
    [
      "@/components/animate-ui/icons/hugeicons/chart-column-increasing",
      "exports.ChartColumnIncreasing = () => null;",
    ],
    [
      "../../components/animate-ui/icons/hugeicons/phone-call",
      "exports.PhoneCall = () => null;",
    ],
    ["../../components/shared/brand", "exports.Brand = () => null;"],
    [
      "../../components/shared/theme-switcher",
      "exports.ThemeToggle = () => null; exports.ThemeSwitcher = () => null;",
    ],
    ["../landing/github-icon", "exports.GitHubIcon = () => null;"],
    [
      "lucide-react",
      "module.exports = new Proxy({}, { get: () => () => null });",
    ],
  ];
  return `
    const process = { env: { NODE_ENV: "development" } };
    const factories = {${factories.map(([name, source]) => `${JSON.stringify(name)}: (module, exports, require) => {\n${source}\n}`).join(",\n")}};
    const modules = new Map();
    function require(name) {
      if (!modules.has(name)) {
        const module = { exports: {} };
        modules.set(name, module);
        factories[name](module, module.exports, require);
      }
      return modules.get(name).exports;
    }
    const { createRoot } = require("react-dom/client");
    const { createElement } = require("react");
    const { LoanAgentDemo } = require("./demo");
    const root = createRoot(document.querySelector("#fixture"));
    window.renderDemo = (showDiagnostics) => {
      root.render(createElement(LoanAgentDemo, { apiBase: location.origin, authEnabled: true, showDiagnostics }));
    };
    if (location.pathname.startsWith("/studio-fixture")) {
      const { Studio } = require("./studio");
      window.fixtureIdentity = { userId: "owner", orgId: "test-org" };
      const params = new URLSearchParams(location.search);
      root.render(createElement(Studio, {
        mode: params.get("mode"), template: params.get("template") ?? undefined,
        agentId: params.get("agent") ?? undefined,
        created: params.get("created") === "1",
        setup: params.get("setup") === "1",
      }));
    } else if (location.pathname === "/conversation-logs") {
      const { ConversationLogs } = require("./conversation-logs");
      window.renderLogs = (identity) => {
        window.fixtureIdentity = identity;
        root.render(createElement(ConversationLogs, { apiBase: location.origin }));
      };
      window.renderLogs({ userId: "owner", isSignedIn: true, orgId: null, sessionId: "owner-session" });
    } else if (location.pathname === "/analytics-review") {
      const { AnalyticsDashboard } = require("./analytics-dashboard");
      window.fixtureIdentity = { userId: "owner", isSignedIn: true, orgId: null };
      root.render(createElement(AnalyticsDashboard, { apiBase: location.origin }));
    } else if (location.pathname === "/settings-fixture") {
      const { SettingsPanel } = require("./settings-panel");
      window.renderSettings = (account) => {
        window.fixtureUser = account?.user ?? window.fixtureUser ?? null;
        window.fixtureOrganization = account?.organization ?? window.fixtureOrganization ?? null;
        const key = [
          window.fixtureUser?.id ?? "user",
          window.fixtureUser?.imageUrl ?? "",
          window.fixtureOrganization?.id ?? "org",
          window.fixtureOrganization?.imageUrl ?? "",
        ].join(":");
        root.render(createElement(SettingsPanel, { key }));
      };
      window.renderSettings(null);
    } else if (location.pathname === "/cache-fixture") {
      const { invalidateResources, useCachedResource } = require("./resource-cache");
      window.cacheLoads = [];
      window.invalidateCache = invalidateResources;
      function Probe({ probeId, resourceKey, ttlMs = 15000, revision = 0, delay = 0, retainData = false }) {
        const { data, pending } = useCachedResource(
          resourceKey,
          async () => {
            window.cacheLoads.push({ id: probeId, key: resourceKey });
            if (delay) await new Promise((resolve) => setTimeout(resolve, delay));
            return { id: probeId, value: probeId + ":" + window.cacheLoads.length };
          },
          { ttlMs, revision, retainData },
        );
        return createElement("div", {
          "data-probe": probeId,
          "data-key": resourceKey,
          "data-pending": String(pending),
          "data-value": data ? data.value : "",
        }, data ? data.value : "");
      }
      window.renderCache = (probes) => root.render(createElement("div", null,
        probes.map((probe) => createElement(Probe, { key: probe.probeId, ...probe }))
      ));
      window.renderCache([]);
    } else if (location.pathname === "/recording-review") {
      const { RecordingPlayer, TranscriptPanel, useRecordingReview } = require("./recording-review");
      const getToken = async () => "fixture-owner-token";
      function Review({ call }) {
        const review = useRecordingReview();
        return createElement("div", null,
          createElement(RecordingPlayer, { call, apiBase: location.origin, getToken, review }),
          createElement(TranscriptPanel, { call, review }),
        );
      }
      window.renderReview = (call) => root.render(createElement(Review, { key: call.id, call }));
    } else {
      window.renderDemo(false);
    }
  `;
}

before(async () => {
  const source = await playbackSource(
    "apps/web/src/app/voice-connection.ts",
    documentUrl,
  );
  const compiled = ts.transpileModule(source, {
    compilerOptions: {
      target: ts.ScriptTarget.ES2022,
      module: ts.ModuleKind.ESNext,
    },
  }).outputText;
  const worklet = await playbackSource(
    "apps/web/public/voice-audio.js",
    workletUrl,
  );
  const recordingSource = playbackBaseline && compiled.includes('"./call-recording"')
    ? await playbackSource("apps/web/src/app/call-recording.ts", recordingUrl)
    : await readFile(recordingUrl, "utf8");
  const demo = await demoFixture();
  const reviewStyles = await readFile(new URL("features/dashboard/conversations/recording-review.css", sourceRoot), "utf8");
  const logsStyles = await readFile(new URL("features/dashboard/conversations/conversation-logs.css", sourceRoot), "utf8");
  const studioArtwork = new Map(await Promise.all([
    "/gif/dashboard-gif/start-from-scratch.gif", "/gif/dashboard-gif/business-faq.gif",
    "/gif/dashboard-gif/Animated Voice AI Agent Dashboard-1.gif", "/gif/dashboard-gif/happy-robot.gif",
    "/gif/dashboard-gif/Neon Agent Orbit Animation.gif", "/gif/dashboard-gif/Animated Lighthouse Beam Loop.gif",
    "/gif/dashboard-gif/Animated Knowledge Upload and Organization-2.gif", "/gif/dashboard-gif/Animated Knowledge Stack with Glowing Ideas-3.gif", "/gif/dashboard-gif/Animated Neon Audio Playground Stickers-4.gif",
    "/artwork/characters/mascot-hovering.png",
    "/gif/dashboard-gif/customer-support.gif", "/gif/dashboard-gif/sales-discovery.gif", "/gif/dashboard-gif/appointment-assistant.gif",
    "/artwork/characters/mascot-waving.png",
    "/artwork/characters/cat-eared-robot-mascot.png", "/artwork/characters/mascot-confident.png",
  ].map(async (path) => [path, await readFile(new URL("../public" + path, import.meta.url))])));
  const studioStyles = await readFile(new URL("features/dashboard/studio/studio.css", sourceRoot), "utf8");
  const dashboardStyles = await readFile(new URL("features/dashboard/dashboard.css", sourceRoot), "utf8");
  const demoStyles = await readFile(new URL("features/demo/demo.css", sourceRoot), "utf8");
  const analyticsStyles = await readFile(new URL("features/dashboard/analytics/analytics.css", sourceRoot), "utf8");
  const scripts = new Map([
    ["/voice-connection.js", compiled],
    ["/call-recording", ts.transpileModule(recordingSource, {
      compilerOptions: {
        target: ts.ScriptTarget.ES2022,
        module: ts.ModuleKind.ESNext,
      },
    }).outputText],
    ["/voice-audio.js", worklet],
    ["/playback-probe.js", `
      class PlaybackProbe extends AudioWorkletProcessor {
        chunk = -1;
        process(inputs) {
          const samples = inputs[0]?.[0];
          if (!samples) return true;
          for (let i = 0; i < samples.length; i++) {
            const chunk = Math.max(-1, Math.round(samples[i] * 32) - 4);
            if (chunk === this.chunk) continue;
            this.chunk = chunk;
            this.port.postMessage({ chunk, frame: currentFrame + i });
          }
          return true;
        }
      }
      registerProcessor("playback-probe", PlaybackProbe);
    `],
    ["/fixture.js", demo],
  ]);
  server = createServer((request, response) => {
    if (request.url === "/signed-fixture.wav?download=" && downloadFixture) {
      response.writeHead(200, { "Content-Type": "audio/wav", "Content-Disposition": 'attachment; filename="fixture.wav"' });
      response.end(downloadFixture);
    } else if (request.url === "/api/v1/agents/public/aangan/voices") {
      response.setHeader("Content-Type", "application/json");
      response.end(
        JSON.stringify({
          default: "Fixture Default",
          voices: [
            { name: "Fixture Default", description: "Calm" },
            {
              name: "Fixture Alternative",
              gender: "Male",
              description: "Warm",
            },
          ],
        }),
      );
    } else if (request.url === "/conversation-logs.css") {
      response.setHeader("Content-Type", "text/css; charset=utf-8");
      response.end(logsStyles);
    } else if (request.url === "/recording-review.css") {
      response.setHeader("Content-Type", "text/css; charset=utf-8");
      response.end(reviewStyles);
    } else if (studioArtwork.has(decodeURI(request.url))) {
      response.setHeader("Content-Type", request.url.endsWith(".gif") ? "image/gif" : "image/png");
      response.end(studioArtwork.get(decodeURI(request.url)));
    } else if (request.url === "/studio.css") {
      response.setHeader("Content-Type", "text/css; charset=utf-8");
      response.end(dashboardStyles + studioStyles);
    } else if (request.url === "/demo.css" || request.url === "/analytics.css") {
      response.setHeader("Content-Type", "text/css; charset=utf-8");
      response.end(request.url === "/demo.css" ? demoStyles : analyticsStyles);
    } else if (request.url === "/dashboard.css") {
      response.setHeader("Content-Type", "text/css; charset=utf-8");
      response.end(dashboardStyles);
    } else if (/^\/avatar-[a-z0-9-]+\.png$/.test(request.url)) {
      if (request.url === "/avatar-missing.png") {
        response.writeHead(404);
        response.end();
      } else {
        response.setHeader("Content-Type", "image/png");
        response.end(
          Buffer.from(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
            "base64",
          ),
        );
      }
    } else if (scripts.has(request.url)) {
      response.setHeader(
        "Content-Type",
        "application/javascript; charset=utf-8",
      );
      response.end(scripts.get(request.url));
    } else {
      response.setHeader("Content-Type", "text/html; charset=utf-8");
      response.end(
        request.url.startsWith("/studio-fixture")
          ? '<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="stylesheet" href="/studio.css"><style>body{margin:0;font-family:system-ui}#fixture{height:100dvh}</style><div id="fixture" class="dashboard-main__content"></div><script defer src="/fixture.js"></script>'
          : request.url.startsWith("/settings-fixture")
          ? '<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="stylesheet" href="/dashboard.css"><style>body{margin:0;font-family:system-ui}</style><div id="fixture" class="dashboard-content dashboard-settings"></div><script defer src="/fixture.js"></script>'
          : request.url.startsWith("/shell-fixture")
          ? shellFixtureHtml()
          : request.url.startsWith("/conversation-logs")
          ? `<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1"><title>Conversation logs test</title><link rel="stylesheet" href="/conversation-logs.css"><link rel="stylesheet" href="/recording-review.css"><div id="fixture"></div><script defer src="/fixture.js"></script>`
          : request.url === "/recording-review"
          ? `<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1"><title>Recording review test</title><link rel="stylesheet" href="/recording-review.css"><div id="fixture"></div><script defer src="/fixture.js"></script>`
          : request.url.startsWith("/cache-fixture")
          ? '<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1"><div id="fixture"></div><script defer src="/fixture.js"></script>'
          : request.url.split("?")[0] === "/demo/loan-agent" || request.url.startsWith("/analytics-review")
            ? `<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1"><title>Aangan Loan Assistant test</title><link rel="stylesheet" href="${request.url.startsWith("/analytics-review") ? "/analytics.css" : "/demo.css"}"><div id="fixture"></div><script defer src="/fixture.js"></script>`
            : "<!doctype html><title>Voice worklet test</title>",
      );
    }
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  origin = `http://127.0.0.1:${server.address().port}`;
  browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_EXECUTABLE || undefined,
    args: [
      "--use-fake-device-for-media-stream",
      "--use-fake-ui-for-media-stream",
      "--autoplay-policy=no-user-gesture-required",
    ],
  });
});

after(async () => {
  await browser?.close();
  server?.closeAllConnections();
  await new Promise((resolve) => server?.close(resolve) ?? resolve());
});

function shellFixtureHtml() {
  const nav = Array.from(
    { length: 20 },
    (_, index) =>
      `<a class="dashboard-navigation__link" href="#item-${index}"><span class="dashboard-navigation__label">Item ${index + 1}</span></a>`,
  ).join("");
  return `<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="stylesheet" href="/dashboard.css"><style>*,*::before,*::after{box-sizing:border-box}body{margin:0;font-family:system-ui;background:#f5f2e9;color:#171717}</style>
    <div class="dashboard-shell">
      <aside class="dashboard-desktop-sidebar"><div class="dashboard-sidebar">
        <div class="dashboard-sidebar__top"><span class="dashboard-brand">Baka-chan</span></div>
        <nav class="dashboard-navigation" aria-label="Dashboard navigation"><section class="dashboard-navigation__group"><div class="dashboard-navigation__items">${nav}</div></section></nav>
        <div class="dashboard-sidebar__bottom"><a class="dashboard-navigation__link" href="#settings">Settings</a></div>
      </div></aside>
      <dialog class="dashboard-drawer" id="drawer" aria-label="Dashboard navigation"><div class="dashboard-sidebar">
        <div class="dashboard-sidebar__top"><span class="dashboard-brand">Baka-chan</span></div>
        <nav class="dashboard-navigation" aria-label="Mobile navigation"><section class="dashboard-navigation__group"><div class="dashboard-navigation__items">${nav}</div></section></nav>
        <div class="dashboard-sidebar__bottom"><a class="dashboard-navigation__link" id="drawer-settings" href="#settings">Settings</a></div>
      </div></dialog>
      <div class="dashboard-main">
        <header class="dashboard-topbar"><nav aria-label="Breadcrumb"><ol class="dashboard-breadcrumbs"><li><span aria-current="page">Home</span></li></ol></nav></header>
        <main class="dashboard-main__content"><div class="dashboard-content" id="shell-scroll"><div style="height:2600px"></div><input aria-label="Probe input" /></div></main>
      </div>
    </div>
    <script>document.getElementById("drawer").showModal();</script>`;
}

async function until(condition) {
  const expires = Date.now() + deadline;
  while (Date.now() < expires) {
    const result = await condition();
    if (result) return result;
    await new Promise((resolve) => setTimeout(resolve, heartbeat));
  }
  assert.fail("Timed out waiting for voice activity");
}

async function setup(
  t,
  onEvent,
  silentInput = false,
  recordingConsent = false,
  syntheticMic = false,
) {
  const page = await browser.newPage();
  t.after(() => page.close());
  const messages = [];
  let peer;
  await page.routeWebSocket("**/api/v1/agents/*/versions/*/voice", (socket) => {
    peer = socket;
    socket.onMessage((message) => {
      messages.push(message);
      if (typeof message === "string") onEvent?.(JSON.parse(message), socket);
    });
  });
  await page.goto(origin);
  await page.evaluate(async ({ silentInput, recordingConsent, syntheticMic }) => {
    const { VoiceConnection } = await import("/voice-connection.js");
    window.record = {
      events: [],
      states: [],
      activities: [],
      streams: [],
      contexts: [],
      mediaRequests: [],
    };
    const getMedia = navigator.mediaDevices.getUserMedia.bind(
      navigator.mediaDevices,
    );
    navigator.mediaDevices.getUserMedia = async (...args) => {
      window.record.mediaRequests.push(args[0]);
      let stream;
      if (silentInput || recordingConsent || syntheticMic) {
        const context = new AudioContext();
        window.record.silentContext = context;
        const destination = context.createMediaStreamDestination();
        const microphone = recordingConsent || syntheticMic
          ? new OscillatorNode(context, { frequency: 440 })
          : new ConstantSourceNode(context, { offset: 0 });
        microphone.connect(destination);
        microphone.start();
        stream = destination.stream;
      } else {
        stream = await getMedia(...args);
      }
      window.record.streams.push(stream);
      return stream;
    };
    window.startVoice = () => {
      let tokenCalls = 0;
      const session = new VoiceConnection({
        event: (event) => window.record.events.push(event),
        status: (phase) => window.record.states.push(phase),
        recordingStatus: (status) => {
          window.record.recordingStatuses ??= [];
          window.record.recordingStatuses.push(status);
        },
        activity: (activity) => window.record.activities.push(activity),
        silentInput: (silent) => {
          window.record.silentInput = silent;
        },
      });
      window.session = session;
      void session.start(
        location.origin,
        "/agents/test/versions/1",
        async (options) => {
          window.record.tokenOptions ??= [];
          window.record.tokenOptions.push(options);
          if (++tokenCalls === 1 || !options?.skipCache || window.cachedRenewal)
            return "test-session-token";
          if (window.temporaryRenewalFailure) {
            window.temporaryRenewalFailure = false;
            throw new Error("Network unavailable");
          }
          return window.failRenewal ? null : "refreshed-session-token";
        },
        undefined,
        { recordingConsent },
      );
      window.record.contexts.push(session.context);
    };
    window.startVoice();
  }, { silentInput, recordingConsent, syntheticMic });
  await until(() => peer && messages.length);
  return { page, messages, peer };
}

function send(socket, event) {
  socket.send(JSON.stringify(event));
}

function accept(socket, fields = {}) {
  send(socket, {
    type: "ready",
    session_id: "voice-test",
    model: "fixture",
    voice: "fixture",
    input_sample_rate: 16000,
    output_sample_rate: 24000,
    ...fields,
  });
}

const countAudio = (messages) => messages.filter(Buffer.isBuffer).length;

async function waitForStatus(page, status) {
  await page.waitForFunction(
    (expected) => window.record.states.at(-1) === expected,
    status,
    {
      timeout: deadline,
    },
  );
}

async function assertReleased(page) {
  await page.waitForFunction(
    () =>
      window.record.contexts.every((context) => context.state === "closed") &&
      window.record.streams.every((stream) =>
        stream.getTracks().every((track) => track.readyState === "ended"),
      ),
    null,
    { timeout: deadline },
  );
}

test("opens authenticated voice, streams PCM, mutes, interrupts and starts fresh", async (t) => {
  const { page, messages, peer } = await setup(t, (event, socket) => {
    if (event.type === "auth") accept(socket);
    if (event.type === "end") {
      send(socket, { type: "ended", reason: "user_end" });
      socket.close({ code: 1000 });
    }
  });
  await waitForStatus(page, "ready");
  assert.deepEqual(await page.evaluate(() => window.record.states.slice(0, 2)), ["connecting", "ready"]);
  assert.deepEqual(JSON.parse(messages[0]), {
    type: "auth",
    token: "test-session-token",
  });
  await until(() => countAudio(messages) >= 3);
  assert.ok(
    messages.filter(Buffer.isBuffer).every((chunk) => chunk.byteLength === 640),
  );
  await until(() =>
    messages.some((chunk) => Buffer.isBuffer(chunk) && chunk.some(Boolean)),
  );

  await page.evaluate(() => window.session.setMuted(true));
  await page.waitForTimeout(120);
  const mutedCount = countAudio(messages);
  await page.waitForTimeout(120);
  assert.equal(countAudio(messages), mutedCount);
  await page.evaluate(() => window.session.setMuted(false));
  await until(() => countAudio(messages) > mutedCount);

  // Observe actual PCM reaching Chromium's audio graph, not just a posted message.
  await page.evaluate(() => {
    window.analyser = window.session.context.createAnalyser();
    window.analyser.fftSize = 256;
    window.session.gain.connect(window.analyser);
    window.audible = () => {
      const buffer = new Float32Array(window.analyser.fftSize);
      window.analyser.getFloatTimeDomainData(buffer);
      return buffer.some((sample) => Math.abs(sample) > 0.1);
    };
  });
  const pcm = Buffer.alloc(24_000 * 2);
  for (let index = 0; index < 24_000; index++) {
    pcm.writeInt16LE(index % 48 < 24 ? 16_384 : -16_384, index * 2);
  }
  peer.send(pcm);
  await page.waitForFunction(() => window.audible(), null, {
    timeout: deadline,
  });
  assert.equal(await page.evaluate(() =>
    window.record.events.filter((event) => Number.isFinite(event.start_to_first_render_ms)).length
  ), 1);
  await page.evaluate(() => window.session.interrupt());
  await until(() =>
    messages.some((message) => message === '{"type":"interrupt"}'),
  );
  peer.send(pcm); // Old audio already in transit while interrupt is pending.
  await page.waitForFunction(() => !window.audible(), null, {
    timeout: deadline,
  });
  await page.waitForTimeout(150);
  assert.equal(await page.evaluate(() => window.audible()), false);
  await page.waitForFunction(() =>
    window.record.events.some((event) =>
      Number.isFinite(event.playback_clear_ms),
    ),
  );
  send(peer, { type: "interrupted" });
  await page.waitForFunction(() =>
    window.record.events.some((event) =>
      Number.isFinite(event.interrupt_ack_ms),
    ),
  );
  peer.send(pcm);
  await page.waitForFunction(() => window.audible(), null, {
    timeout: deadline,
  });
  send(peer, { type: "speech_started" });
  await page.waitForFunction(() => !window.audible(), null, {
    timeout: deadline,
  });

  send(peer, {
    type: "transcript",
    role: "customer",
    text: "Call 9876543210",
    authorization: "test-private-value",
  });
  await page.waitForFunction(() =>
    window.record.events.some((event) => event.type === "transcript"),
  );
  const transcript = await page.evaluate(() =>
    window.record.events.find((event) => event.type === "transcript"),
  );
  assert.equal(transcript.text, "Call [redacted]");
  assert.equal(transcript.authorization, "[redacted]");

  await page.evaluate(() => window.session.end());
  await waitForStatus(page, "ended");
  await assertReleased(page);
  assert.ok(messages.includes('{"type":"end"}'));
  await page.evaluate(() => window.startVoice());
  await waitForStatus(page, "ready");
  assert.equal(
    messages.filter(
      (message) =>
        typeof message === "string" && JSON.parse(message).type === "auth",
    ).length,
    2,
  );
  await page.evaluate(() => window.session.end());
  await waitForStatus(page, "ended");
  await assertReleased(page);
});

test("cleans up browser audio after abnormal server disconnect", async (t) => {
  const { page, peer } = await setup(t, (event, socket) => {
    if (event.type === "auth") accept(socket);
  });
  await waitForStatus(page, "ready");
  peer.close({ code: 1011 });
  await waitForStatus(page, "ended");
  await assertReleased(page);
  const error = await page.evaluate(() =>
    window.record.events.find((event) => event.type === "error"),
  );
  assert.equal(error.code, "socket_1011");
});

test("rejects malformed binary and releases microphone and playback", async (t) => {
  const { page, peer } = await setup(t, (event, socket) => {
    if (event.type === "auth") accept(socket);
  });
  await waitForStatus(page, "ready");
  peer.send(Buffer.from([1, 2, 3]));
  await waitForStatus(page, "ended");
  await assertReleased(page);
  const error = await page.evaluate(() =>
    window.record.events.find((event) => event.type === "error"),
  );
  assert.equal(error.code, "invalid_playback_frame");
});

test("tolerates brief upload congestion and ends on sustained congestion", async (t) => {
  const { page, messages } = await setup(t, (event, socket) => {
    if (event.type === "auth") accept(socket);
  });
  await waitForStatus(page, "ready");
  await until(() => countAudio(messages) >= 3);
  await page.evaluate(() => {
    Object.defineProperty(window.session.socket, "bufferedAmount", {
      configurable: true,
      value: 16_000,
    });
  });
  await page.waitForFunction(() => window.session.uploadDeadline !== undefined);
  const duringStall = countAudio(messages);
  await page.waitForTimeout(100);
  assert.equal(countAudio(messages), duringStall);
  await page.evaluate(() => delete window.session.socket.bufferedAmount);
  await until(() => countAudio(messages) > duringStall);
  assert.equal(await page.evaluate(() => window.record.states.at(-1)), "ready");
  await page.evaluate(() => {
    Object.defineProperty(window.session.socket, "bufferedAmount", {
      value: 16_000,
    });
  });
  await waitForStatus(page, "ended");
  await assertReleased(page);
  assert.equal(
    await page.evaluate(
      () => window.record.events.find(({ type }) => type === "error")?.code,
    ),
    "upload_backpressure",
  );
});

test("reports sustained browser offline status separately from socket failure", async (t) => {
  const { page } = await setup(t, (event, socket) => {
    if (event.type === "auth") accept(socket);
  });
  await waitForStatus(page, "ready");
  await page.evaluate(() => {
    Object.defineProperty(navigator, "onLine", {
      configurable: true,
      value: false,
    });
    window.dispatchEvent(new Event("offline"));
    delete navigator.onLine;
    window.dispatchEvent(new Event("online"));
  });
  assert.equal(await page.evaluate(() => window.record.states.at(-1)), "ready");
  await page.evaluate(() => {
    Object.defineProperty(navigator, "onLine", { value: false });
    window.dispatchEvent(new Event("offline"));
  });
  await waitForStatus(page, "ended");
  await assertReleased(page);
  assert.equal(
    await page.evaluate(
      () => window.record.events.find(({ type }) => type === "error")?.code,
    ),
    "browser_offline",
  );
});

test("bounds playback when the server sends PCM faster than Chromium can render", async (t) => {
  const { page, peer } = await setup(t, (event, socket) => {
    if (event.type === "auth") accept(socket);
  });
  await waitForStatus(page, "ready");
  peer.send(Buffer.alloc(144_002));
  await waitForStatus(page, "ended");
  await assertReleased(page);
  const error = await page.evaluate(() =>
    window.record.events.find((event) => event.type === "error"),
  );
  assert.equal(error.code, "playback_backpressure");
});

test("keeps the server's authentication error visible after close", async (t) => {
  const { page, peer } = await setup(t);
  send(peer, {
    type: "error",
    code: "voice_auth_failed",
    message: "Token was rejected.",
  });
  peer.close({ code: 4401 });
  await waitForStatus(page, "ended");
  await assertReleased(page);
  const errors = await page.evaluate(() =>
    window.record.events.filter((event) => event.type === "error"),
  );
  assert.deepEqual(
    errors.map(({ code }) => code),
    ["voice_auth_failed"],
  );
});

test("displays actual render state and waits for queued speech after server output ends", async (t) => {
  const { page, peer } = await setup(t, (event, socket) => {
    if (event.type === "auth") accept(socket);
  });
  await waitForStatus(page, "ready");
  const waitForActivity = (activity) =>
    page.waitForFunction(
      (expected) => window.record.activities.at(-1) === expected,
      activity,
      { timeout: deadline },
    );
  const requested = await page.evaluate(() => window.record.mediaRequests[0]);
  assert.equal(requested.audio.echoCancellation, true);
  assert.equal(requested.audio.noiseSuppression, true);
  send(peer, { type: "speech_started" });
  await waitForActivity("listening");
  send(peer, { type: "speech_stopped" });
  await waitForActivity("thinking");
  send(peer, { type: "output_started" });
  peer.send(Buffer.alloc(24_000 * 2, 1));
  await waitForActivity("speaking");
  send(peer, { type: "output_finished" });
  await page.waitForFunction(() =>
    window.record.events.some(({ type }) => type === "output_finished"),
  );
  assert.equal(
    await page.evaluate(() => window.record.activities.at(-1)),
    "speaking",
  );
  await waitForActivity("listening");
  const metric = await page.evaluate(() =>
    window.record.events.find(
      ({ speech_stop_received_to_render_ms }) =>
        typeof speech_stop_received_to_render_ms === "number",
    ),
  );
  assert.ok(
    metric.speech_stop_received_to_render_ms >= metric.receive_to_render_ms,
  );
  assert.ok(
    metric.estimated_speech_stop_received_to_audible_ms >=
      metric.speech_stop_received_to_render_ms,
  );

  peer.send(Buffer.alloc(24_000 * 2, 1));
  await waitForActivity("speaking");
  send(peer, { type: "ended", reason: "timeout" });
  peer.close({ code: 1000 });
  await waitForStatus(page, "ending");
  assert.equal(
    await page.evaluate(() => window.session.context.state),
    "running",
  );
  await waitForStatus(page, "ended");
  await assertReleased(page);
});

test("refreshes auth in place and releases audio when renewal cannot get a token", async (t) => {
  const { page, messages, peer } = await setup(t, (event, socket) => {
    if (event.type === "auth" && event.token === "test-session-token")
      accept(socket);
  });
  await waitForStatus(page, "ready");
  send(peer, { type: "auth_required" });
  await until(() =>
    messages.includes('{"type":"auth","token":"refreshed-session-token"}'),
  );
  send(peer, { type: "auth_renewed" });
  await page.evaluate(() => {
    window.failRenewal = true;
  });
  send(peer, { type: "auth_required" });
  await waitForStatus(page, "ended");
  await assertReleased(page);
  const error = await page.evaluate(() =>
    window.record.events.find(({ type }) => type === "error"),
  );
  assert.equal(error.code, "auth_refresh_failed");
});

test("renews before ready and retries a cached token and transient failure during audio", async (t) => {
  const { page, messages, peer } = await setup(t, () => {});
  const authCount = () => messages.filter((message) =>
    typeof message === "string" && JSON.parse(message).type === "auth",
  ).length;
  send(peer, { type: "auth_required" });
  await until(() => authCount() === 2);
  send(peer, { type: "auth_renewed" });
  accept(peer);
  await waitForStatus(page, "ready");

  await page.evaluate(() => { window.cachedRenewal = true; });
  send(peer, { type: "auth_required" });
  await until(() => authCount() === 3);
  assert.ok(messages.includes('{"type":"auth","token":"test-session-token"}'));
  await page.evaluate(() => {
    window.cachedRenewal = false;
    window.temporaryRenewalFailure = true;
  });
  const before = countAudio(messages);
  send(peer, { type: "auth_required" });
  await until(() => countAudio(messages) > before && authCount() === 4);
  send(peer, { type: "auth_renewed" });
  assert.deepEqual(await page.evaluate(() => window.record.tokenOptions),
    Array.from({ length: 5 }, () => ({ skipCache: true })));
  assert.equal(await page.evaluate(() => window.record.states.filter((s) => s === "ready").length), 1);
});

const recordingId = "6f6149dd-7c31-4a9b-8c99-922c1c50965c";

function recordingMetadata(request, status) {
  return {
    recording_status: status,
    recording_size: request.postDataBuffer().length,
    recording_mime_type: request.headers()["content-type"].split(";")[0],
    recording_duration_ms: Number(new URL(request.url()).searchParams.get("duration_ms")),
  };
}

function tone(frequency, seconds) {
  const pcm = Buffer.alloc(Math.round(24_000 * seconds) * 2);
  for (let i = 0; i < pcm.length / 2; i++)
    pcm.writeInt16LE(Math.round(9_000 * Math.sin(i * 2 * Math.PI * frequency / 24_000)), i * 2);
  return pcm;
}

test("records both speakers, honors mute and playback clearing, and renews on the same call", async (t) => {
  const { page, peer, messages } = await setup(t, (event, socket) => {
    if (event.type === "auth" && event.recording_consent)
      accept(socket, { conversation_id: recordingId, recording_allowed: true });
  }, false, true);
  let upload;
  await page.route(`**/conversations/${recordingId}/recording?*`, async (route) => {
    upload = route.request();
    await route.fulfill({ json: recordingMetadata(upload, "available") });
  });
  await waitForStatus(page, "ready");
  await until(() => countAudio(messages) > 6);
  await page.evaluate(() => window.session.setMuted(true));
  send(peer, { type: "auth_required" });
  await until(() => messages.some((message) =>
    typeof message === "string" && JSON.parse(message).token === "refreshed-session-token",
  ));
  send(peer, { type: "auth_renewed" });
  // The distinct tone sent after muting must survive in the recording.
  peer.send(tone(880, 0.35));
  await page.waitForFunction(() => window.record.activities.includes("speaking"), null, { timeout: deadline });
  await page.waitForFunction(() => window.record.activities.at(-1) !== "speaking", null, { timeout: deadline });

  // A long queued tone must stop when the playback graph is cleared.
  peer.send(tone(1320, 1.5));
  await page.waitForFunction(() => window.record.activities.at(-1) === "speaking", null, { timeout: deadline });
  send(peer, { type: "speech_started" });
  await page.waitForFunction(() => window.record.activities.at(-1) === "listening", null, { timeout: deadline });
  await page.evaluate(() => new Promise((resolve) => setTimeout(resolve, 250)));
  const durationAtHangup = await page.evaluate(() => {
    const duration = window.session.context.currentTime - window.session.recording.capture.started;
    window.session.end();
    return duration;
  });
  assert.equal(await page.evaluate(() => window.record.recordingStatuses.at(-1)), "saving");
  await page.waitForTimeout(600);
  assert.equal(upload, undefined);
  send(peer, { type: "ended", reason: "user_end" });
  await waitForStatus(page, "ended");
  await until(() => upload);
  await assertReleased(page);
  assert.equal(upload.method(), "PUT");
  assert.equal(new URL(upload.url()).searchParams.get("partial"), "false");
  const reportedDuration = Number(new URL(upload.url()).searchParams.get("duration_ms")) / 1_000;
  assert.ok(Math.abs(reportedDuration - durationAtHangup) < 0.1);
  assert.match(upload.headers()["content-type"], /^audio\//);
  assert.equal(upload.headers().authorization, "Bearer refreshed-session-token");
  await until(() => page.evaluate(() => window.record.recordingStatuses.at(-1) === "saved"));
  assert.deepEqual(await page.evaluate(() => window.record.recordingStatuses),
    ["recording", "saving", "saved"]);

  const measured = await page.evaluate(async (bytes) => {
    const context = new AudioContext();
    try {
      const recording = await context.decodeAudioData(new Uint8Array(bytes).buffer);
      const data = recording.getChannelData(0);
      const size = Math.round(recording.sampleRate / 25);
      function strength(start, frequency) {
        let x = 0;
        let y = 0;
        for (let i = 0; i < size; i++) {
          const angle = i * 2 * Math.PI * frequency / recording.sampleRate;
          x += data[start + i] * Math.cos(angle);
          y += data[start + i] * Math.sin(angle);
        }
        return Math.hypot(x, y) / size;
      }
      const levels = [];
      for (let i = 0; i + size <= data.length; i += size)
        levels.push([440, 880, 1320].map((frequency) => strength(i, frequency)));
      return {
        duration: recording.duration,
        microphone: Math.max(...levels.map(([mic]) => mic)),
        assistant: Math.max(...levels.map(([, voice]) => voice)),
        micDuringAssistant: levels.filter(([, voice]) => voice > 0.025).map(([mic]) => mic),
        interruptedFrames: levels.filter(([, , cancelled]) => cancelled > 0.025).length,
      };
    } finally {
      await context.close();
    }
  }, Array.from(upload.postDataBuffer()));
  assert.ok(measured.microphone > 0.15, JSON.stringify(measured));
  assert.ok(measured.assistant > 0.025, JSON.stringify(measured));
  assert.ok(Math.abs(measured.duration - reportedDuration) < 0.2, JSON.stringify(measured));
  assert.ok(measured.micDuringAssistant.every((level) => level < 0.02), JSON.stringify(measured));
  assert.ok(measured.interruptedFrames < 12, JSON.stringify(measured));
});

test("uploads a partial recording after a disconnect and retries a temporary upload error", async (t) => {
  const { page, peer, messages } = await setup(t, (event, socket) => {
    if (event.recording_consent)
      accept(socket, { conversation_id: recordingId, recording_allowed: true });
  }, false, true);
  const attempts = [];
  await page.route(`**/conversations/${recordingId}/recording?*`, async (route) => {
    attempts.push(route.request());
    if (attempts.length === 1) await route.fulfill({ status: 503 });
    else if (attempts.length === 2) await route.fulfill({ status: 200 });
    else await route.fulfill({ json: recordingMetadata(route.request(), "partial") });
  });
  await waitForStatus(page, "ready");
  await until(() => countAudio(messages) > 10);
  peer.close({ code: 1011 });
  await waitForStatus(page, "ended");
  await until(() => attempts.length === 3);
  await until(() => page.evaluate(() => window.record.recordingStatuses.at(-1) === "partial"));
  assert.equal(new URL(attempts[0].url()).searchParams.get("partial"), "true");
  assert.deepEqual(attempts[0].postDataBuffer(), attempts[1].postDataBuffer());
  assert.deepEqual(attempts[0].postDataBuffer(), attempts[2].postDataBuffer());
  await assertReleased(page);
});

test("keeps an admitted call working without MediaRecorder", async (t) => {
  const { page, peer, messages } = await setup(t, (event, socket) => {
    if (event.type === "end") send(socket, { type: "ended", reason: "user_end" });
  }, false, true);
  const reports = [];
  await page.route(`**/conversations/${recordingId}/recording/status`, async (route) => {
    reports.push(route.request().postDataJSON());
    await route.fulfill({ status: 200 });
  });
  await page.evaluate(() => Object.defineProperty(window, "MediaRecorder", { value: undefined }));
  accept(peer, { conversation_id: recordingId, recording_allowed: true });
  await waitForStatus(page, "ready");
  await until(() => countAudio(messages) > 6);
  assert.deepEqual(await page.evaluate(() => window.record.recordingStatuses), ["unavailable"]);
  assert.equal(await page.evaluate(() => window.record.mediaRequests.length), 1);
  await page.evaluate(() => window.session.end());
  await waitForStatus(page, "ended");
  await until(() => reports.length === 1);
  assert.deepEqual(reports, [{ status: "unavailable" }]);
  await assertReleased(page);
});

test("reports microphone disconnect and releases browser audio", async (t) => {
  const { page } = await setup(t, (event, socket) => {
    if (event.type === "auth") accept(socket);
  });
  await waitForStatus(page, "ready");
  await page.evaluate(() =>
    window.record.streams[0]
      .getAudioTracks()[0]
      .dispatchEvent(new Event("ended")),
  );
  await waitForStatus(page, "ended");
  await assertReleased(page);
  const error = await page.evaluate(() =>
    window.record.events.find(({ type }) => type === "error"),
  );
  assert.equal(error.code, "microphone_lost");
});

test("warns on zero-only microphone input and keeps sending silence", async (t) => {
  const { page, messages } = await setup(
    t,
    (event, socket) => {
      if (event.type === "auth") accept(socket);
    },
    true,
  );
  await waitForStatus(page, "ready");
  await page.waitForFunction(() => window.record.silentInput, null, {
    timeout: deadline,
  });
  assert.ok(countAudio(messages) >= 200);
  assert.ok(
    messages.filter(Buffer.isBuffer).every((chunk) => !chunk.some(Boolean)),
  );
  const beforeMute = countAudio(messages);
  await until(() => countAudio(messages) > beforeMute);
  await page.evaluate(() => {
    window.session.setMuted(true);
    void window.record.silentContext.close();
  });
  assert.equal(await page.evaluate(() => window.record.silentInput), false);
  await waitForStatus(page, "ready");
});

test("gates Aangan calls and shows development diagnostics after sign-in", async (t) => {
  const page = await browser.newPage();
  page.setDefaultTimeout(deadline);
  t.after(() => page.close());
  const socketUrls = [];
  const controlEvents = [];
  let peer;
  await page.routeWebSocket(
    /\/api\/v1\/agents\/demo\/aangan\/voice/,
    (socket) => {
      peer = socket;
      socketUrls.push(new URL(socket.url()));
      socket.onMessage((message) => {
        if (typeof message !== "string") return;
        const event = JSON.parse(message);
        if (event.type === "auth") accept(socket);
        else if (event.type !== "ping") controlEvents.push(event);
        if (event.type === "end") {
          send(socket, { type: "ended", reason: "user_end" });
          socket.close({ code: 1000 });
        }
      });
    },
  );
  await page.addInitScript(() => {
    const getMedia = navigator.mediaDevices.getUserMedia.bind(
      navigator.mediaDevices,
    );
    window.demoStreams = [];
    window.demoMediaRequests = [];
    navigator.mediaDevices.getUserMedia = async (...args) => {
      window.demoMediaRequests.push(args[0].audio);
      const stream = await getMedia(...args);
      window.demoStreams.push(stream);
      return stream;
    };
  });
  await page.goto(`${origin}/demo/loan-agent`);
  const startCall = page.getByRole("button", { name: "Start call" });
  await startCall.waitFor();
  assert.equal(await page.getByText("Session diagnostics").count(), 0);
  assert.equal(await page.getByText("By starting a call", { exact: false }).count(), 0);
  assert.equal(
    await page.getByRole("button", { name: "Sign in to call" }).count(),
    0,
  );
  assert.equal(await page.evaluate(() => window.demoStreams.length), 0);
  assert.equal(socketUrls.length, 0);
  await startCall.click();
  const dialog = page.getByRole("dialog");
  await dialog.waitFor();
  assert.equal(await dialog.getByRole("link", { name: "Sign in to continue" }).getAttribute("href"), "/sign-in?demo=1");
  assert.equal(await page.evaluate(() => window.demoMediaRequests.length), 0);
  assert.equal(socketUrls.length, 0);
  await dialog.getByRole("button", { name: "Not now" }).click();
  await dialog.waitFor({ state: "hidden" });
  await page.evaluate(() => {
    window.demoSignedIn = true;
    window.renderDemo(true);
  });
  await page.getByText("Session diagnostics").waitFor();
  await page.getByRole("heading", { name: "Asha" }).waitFor();
  await page.getByRole("button", { name: "Start call" }).click();
  await page.getByRole("button", { name: "Mute microphone" }).waitFor();
  await page.getByRole("timer").waitFor();
  assert.equal(socketUrls[0].search, "");
  assert.deepEqual(controlEvents, []);
  assert.equal(socketUrls.length, 1);
  await page.getByRole("button", { name: "Mute microphone" }).click();
  assert.equal(
    await page.evaluate(
      () => window.demoStreams[0].getAudioTracks()[0].enabled,
    ),
    false,
  );
  await page.getByRole("button", { name: "Unmute microphone" }).click();
  assert.equal(
    await page.evaluate(
      () => window.demoStreams[0].getAudioTracks()[0].enabled,
    ),
    true,
  );
  const pcm = Buffer.alloc(24_000 * 2);
  for (let index = 0; index < 24_000; index++) {
    pcm.writeInt16LE(index % 48 < 24 ? 16_384 : -16_384, index * 2);
  }
  send(peer, { type: "speech_started" });
  send(peer, { type: "speech_stopped" });
  await page
    .getByRole("img", { name: "Aangan voice, preparing response" })
    .waitFor({ state: "attached" });
  send(peer, { type: "output_started" });
  peer.send(pcm);
  const visualizer = page.getByRole("img", {
    name: "Aangan voice, asha is speaking",
  });
  await visualizer.waitFor({ state: "attached" });
  assert.equal(await visualizer.getAttribute("data-muted"), "false");
  assert.equal(await visualizer.getAttribute("data-state"), "speaking");
  send(peer, { type: "output_finished", playback_id: 1 });
  assert.deepEqual(controlEvents, []);
  await until(() => controlEvents.length > 0);
  assert.deepEqual(controlEvents, [{ type: "playback_drained", id: 1 }]);
  send(peer, { type: "output_finished", playback_id: 1 });
  await page.getByText("Session diagnostics").click();
  await page
    .getByText("Transmitted", { exact: true })
    .locator("xpath=following-sibling::dd[1]")
    .filter({ hasText: /^[1-9][0-9]* frames \/ [1-9][0-9]* B$/ })
    .waitFor();
  await page
    .getByText("Fully rendered", { exact: true })
    .locator("xpath=following-sibling::dd[1]")
    .filter({ hasText: /^[1-9][0-9]* frames \/ [1-9][0-9]* B$/ })
    .waitFor();
  send(peer, { type: "metrics", session_inference_tokens: 53 });
  await page
    .getByText("Inference tokens", { exact: true })
    .locator("xpath=following-sibling::dd[1]")
    .filter({ hasText: /^53$/ })
    .waitFor();
  await page
    .getByText("Completed turns", { exact: true })
    .locator("xpath=following-sibling::dd[1]")
    .filter({ hasText: /^1$/ })
    .waitFor();
  await page
    .getByText("Latest response latency", { exact: true })
    .locator("xpath=following-sibling::dd[1]")
    .filter({ hasText: /^[0-9]+ ms$/ })
    .waitFor();

  send(peer, {
    type: "notice",
    code: "reply_dropped",
    message: "private provider message",
  });
  await page.getByText("Please repeat your answer.").waitFor();
  await page.getByText("reply_dropped").waitFor();
  assert.equal(await page.getByText("private provider message").count(), 0);
  send(peer, { type: "speech_started" });
  send(peer, { type: "speech_stopped" });
  send(peer, { type: "notice", code: "demo_time_remaining" });
  await page.getByText("About 1 minute left in this demo.").waitFor();
  await page
    .getByRole("img", { name: "Aangan voice, preparing response" })
    .waitFor({ state: "attached" });
  send(peer, { type: "speech_started" });
  await page
    .getByRole("img", { name: "Aangan voice, listening" })
    .waitFor({ state: "attached" });
  await page.getByText("About 1 minute left in this demo.").waitFor();
  await page.getByRole("button", { name: "End call" }).click();
  await page.getByRole("button", { name: "Call again" }).waitFor();
  assert.deepEqual(controlEvents, [
    { type: "playback_drained", id: 1 },
    { type: "end" },
  ]);
  assert.equal(
    await page.evaluate(
      () => window.demoStreams[0].getAudioTracks()[0].readyState,
    ),
    "ended",
  );

  await page.getByRole("button", { name: "Call again" }).click();
  await page.getByRole("button", { name: "Mute microphone" }).waitFor();
  assert.equal(socketUrls[1].search, "");
  assert.equal(
    await page.evaluate(() => window.demoMediaRequests[1].deviceId),
    undefined,
  );
  send(peer, {
    type: "error",
    code: "provider_disconnected",
    message: "private provider details",
  });
  peer.close({ code: 1011 });
  await page
    .getByRole("alert")
    .filter({
      hasText: "The voice service disconnected. Please try again.",
    })
    .waitFor();
  await page
    .getByText("provider_disconnected", { exact: true })
    .first()
    .waitFor();
  assert.equal(await page.getByText("private provider details").count(), 0);
  await page.waitForFunction(
    () => window.demoStreams[1].getAudioTracks()[0].readyState === "ended",
  );
  await page.getByRole("button", { name: "Call again" }).click();
  await page.getByRole("button", { name: "Mute microphone" }).waitFor();
  send(peer, { type: "notice", code: "demo_ending" });
  await page.getByText("The demo is ending.").waitFor();
  send(peer, { type: "ended", reason: "timeout" });
  peer.close({ code: 1000 });
  await page.getByText("Your free demo session has ended.").waitFor();
  assert.equal(await page.getByRole("alert").count(), 0);
});

test("discloses signed-in recording before start and shows the indicator only during capture", async (t) => {
  const page = await browser.newPage();
  t.after(() => page.close());
  await page.addInitScript(() => { window.demoSignedIn = true; });
  const controls = [];
  let peer;
  await page.routeWebSocket("**/api/v1/agents/demo/aangan/voice", (socket) => {
    peer = socket;
    socket.onMessage((message) => {
      if (typeof message !== "string") return;
      const event = JSON.parse(message);
      controls.push(event);
      if (event.type === "end") send(socket, { type: "ended", reason: "user_end" });
    });
  });
  await page.route(`**/conversations/${recordingId}/recording?*`, async (route) => {
    await route.fulfill({ json: recordingMetadata(route.request(), "available") });
  });
  let historyFinalized = false;
  await page.route(`**/conversations/${recordingId}/save-state`, async (route) => {
    await route.fulfill({
      json: { ended_at: historyFinalized ? "2026-12-04T00:00:00Z" : null, recording_status: "available" },
    });
  });
  await page.goto(`${origin}/demo/loan-agent`);
  const start = page.getByRole("button", { name: "Start call" });
  await start.waitFor();
  const disclosure = page.getByText("By starting a call", { exact: false });
  assert.equal(await disclosure.count(), 1);
  assert.equal(await start.getAttribute("aria-describedby"), await disclosure.getAttribute("id"));
  assert.equal(await page.getByRole("checkbox").count(), 0);
  await start.click();
  await until(() => controls.find((event) => event.type === "auth"));
  assert.equal(controls.find((event) => event.type === "auth").recording_consent, true);
  const toast = page.getByText("This call is being recorded. Audio and transcripts will be saved securely.");
  const indicator = page.getByText("Recording", { exact: true });
  assert.equal(await toast.count(), 0);
  assert.equal(await indicator.count(), 0);
  accept(peer, { conversation_id: recordingId, recording_allowed: true });
  await toast.waitFor();
  await indicator.waitFor();
  await toast.waitFor({ state: "hidden", timeout: 4_500 });
  assert.equal(await indicator.count(), 1);
  await page.getByRole("button", { name: "End call" }).click();
  await page.getByText("Recording saved", { exact: true }).waitFor();
  assert.equal(await indicator.count(), 0);
  await page.getByText("Saving your conversation…").waitFor();
  assert.equal(await page.getByRole("link", { name: "View call logs" }).count(), 0);
  historyFinalized = true;
  await page.getByText("Your conversation is saved").waitFor();
  await page.getByText("Review your transcript, listen to your recording and explore call insights.").waitFor();
  const logs = page.getByRole("link", { name: "View call logs" });
  assert.equal(await logs.getAttribute("href"), `/dashboard/conversations?conversation=${recordingId}`);
  assert.equal(await page.getByRole("link", { name: "View analytics" }).getAttribute("href"), `/dashboard/analytics?conversation=${recordingId}`);
  await page.getByRole("button", { name: "Dismiss" }).click();
  await logs.waitFor({ state: "hidden" });
});

test("shows signed-in call connection quality from matching WebSocket probes", async (t) => {
  const page = await browser.newPage();
  t.after(() => page.close());
  await page.addInitScript(() => { window.demoSignedIn = true; });
  const probes = [];
  let peer;
  await page.routeWebSocket(
    "**/api/v1/agents/demo/aangan/voice",
    (socket) => {
      peer = socket;
      socket.onMessage((message) => {
        if (typeof message !== "string") return;
        const event = JSON.parse(message);
        if (event.type === "ping") probes.push(event);
        if (event.type === "end") send(socket, { type: "ended" });
      });
    },
  );
  await page.goto(`${origin}/demo/loan-agent`);
  await page.getByRole("button", { name: "Start call" }).click();
  await until(() => peer);
  assert.deepEqual(probes, []);
  await page.clock.install();
  accept(peer);

  const checking = page.getByText("Checking connection", { exact: true });
  const good = page.getByText("Connection good", { exact: true });
  const unstable = page.getByText("Connection unstable", { exact: true });
  const poor = page.getByText("Connection poor", { exact: true });
  await checking.waitFor();
  await until(() => probes.length === 1);
  send(peer, { type: "pong", id: probes[0].id + 1 });
  assert.equal(await checking.count(), 1);
  send(peer, { type: "pong", id: probes[0].id });
  await good.waitFor();

  await page.clock.fastForward(5_000);
  await until(() => probes.length === 2);
  await page.clock.fastForward(800);
  send(peer, { type: "pong", id: probes[1].id });
  await unstable.waitFor();

  await page.clock.fastForward(5_000);
  await until(() => probes.length === 3);
  await page.clock.fastForward(5_000);
  await until(() => probes.length === 4);
  await unstable.waitFor();
  await page.clock.fastForward(5_000);
  await until(() => probes.length === 5);
  await poor.waitFor();
  send(peer, { type: "pong", id: probes[4].id });
  await good.waitFor();

  await page.getByRole("button", { name: "End call" }).click();
  await page.getByRole("button", { name: "Call again" }).waitFor();
  await page.clock.fastForward(5_000);
  assert.equal(probes.length, 5);
  assert.equal(await good.count(), 0);
});

test("shows numeric usage counters and redacts session credentials", async (t) => {
  const { page } = await setup(t);
  const redacted = await page.evaluate(async () => {
    const { redactVoiceEvent } = await import("/voice-connection.js");
    return redactVoiceEvent({
      session_inference_tokens: 18,
      input_audio_tokens: 7,
      output_audio_tokens: 5,
      session_token: "fixture-credential",
      total_tokens: "fixture-credential",
    });
  });
  assert.deepEqual(redacted, {
    session_inference_tokens: 18,
    input_audio_tokens: 7,
    output_audio_tokens: 5,
    session_token: "[redacted]",
    total_tokens: "[redacted]",
  });
});

test("renders jittered PCM continuously with and without recording", async (t) => {
  const defaultModes = ["recording off", "recording active", "recording unavailable"];
  const baselineRecording = playbackBaseline
    ? process.env.VOICE_PLAYBACK_RECORDING === "true"
      ? "recording active"
      : "recording off"
    : undefined;
  const modes = baselineRecording ? [baselineRecording] : defaultModes;
  const benchmark = playbackBaseline || process.env.VOICE_PLAYBACK_BENCHMARK;
  for (const mode of modes) {
    await t.test(mode, async (t) => {
      const recording = mode !== "recording off";
      const { page, peer } = await setup(t, undefined, false, recording, true);
      if (mode === "recording unavailable")
        await page.evaluate(() => Object.defineProperty(window, "MediaRecorder", { value: undefined }));
      accept(peer, recording ? { conversation_id: recordingId, recording_allowed: true } : {});
      await waitForStatus(page, "ready");
      if (recording)
        assert.equal(
          await page.evaluate(() => window.record.recordingStatuses.at(-1)),
          mode === "recording active" ? "recording" : "unavailable",
        );
      await page.evaluate(async () => {
        const { context, gain, socket } = window.session;
        await context.audioWorklet.addModule("/playback-probe.js");
        const probe = new AudioWorkletNode(context, "playback-probe");
        window.playbackEdges = [];
        window.playbackArrivals = [];
        socket.addEventListener("message", ({ data }) => {
          if (data instanceof ArrayBuffer)
            window.playbackArrivals.push(context.currentTime * 1000);
        });
        probe.port.onmessage = ({ data }) => window.playbackEdges.push(data);
        gain.connect(probe).connect(context.destination);
      });
      const devtools = benchmark ? await page.context().newCDPSession(page) : undefined;
      const browserMetrics = async () => {
        const snapshot = await devtools?.send("Performance.getMetrics");
        return Object.fromEntries(snapshot?.metrics.map(({ name, value }) => [name, value]) ?? []);
      };
      await devtools?.send("Performance.enable");
      const before = await browserMetrics();
      // Each frame represents 30 ms. The 75 ms provider pause is followed by
      // a catch-up burst at 25 and 20 ms intervals. Ordinary jitter stays
      // inside the initial buffer. The deliberate pause can starve it briefly.
      const offsets = [0, 30, 60, 135, 160, 180, 210, 240, 270, 300];
      send(peer, { type: "speech_stopped" });
      await new Promise((resolve) => setTimeout(resolve, 40));
      send(peer, { type: "output_started" });
      // Schedule against Chromium's audio clock. Node timers can advance while
      // Chromium is descheduled, changing a 75 ms pause into a much shorter one
      // in the renderer and accidentally exercising a different scenario.
      await page.evaluate(async (schedule) => {
        const { context, socket } = window.session;
        const start = context.currentTime + 0.05;
        for (const [index, offset] of schedule.entries()) {
          while (context.currentTime < start + offset / 1000) {
            await new Promise((resolve) => setTimeout(resolve, 1));
          }
          const pcm = new Int16Array(720).fill((index + 4) * 1024);
          socket.dispatchEvent(new MessageEvent("message", { data: pcm.buffer }));
        }
        socket.dispatchEvent(new MessageEvent("message", {
          data: JSON.stringify({ type: "output_finished" }),
        }));
      }, offsets);
      await page.waitForFunction(
        () => window.record.activities.at(-1) === "listening" && window.playbackEdges.at(-1)?.chunk === -1,
        null,
        { timeout: deadline },
      );
      const after = await browserMetrics();
      const playback = await page.evaluate(() => {
        const { sampleRate } = window.session.context;
        const transitions = window.playbackEdges.map(({ frame, chunk }) => ({ chunk, ms: frame * 1000 / sampleRate }));
        const edges = transitions.filter((event, index) =>
          index === 0 || (event.chunk < 0) !== (transitions[index - 1].chunk < 0),
        ).map(({ ms }) => ms);
        const arrivals = window.playbackArrivals;
        const metrics = window.record.events.find((event) => event.speech_stop_received_to_render_ms !== undefined);
        return {
          renderMs: edges.reduce((ms, edge, index) => index % 2 ? ms + edge - edges[index - 1] : ms, 0),
          gapMs: edges.slice(2).filter((_, index) => index % 2 === 0).map((edge, index) => edge - edges[2 * index + 1]),
          arrivalIntervalsMs: arrivals.slice(1).map((arrival, index) => arrival - arrivals[index]),
          arrivalToRenderMs: edges[0] - arrivals[0],
          firstRenderMs: metrics.speech_stop_received_to_render_ms,
          estimatedFirstAudibleMs: metrics.estimated_speech_stop_received_to_audible_ms,
          interruptions: window.record.events.filter(({ type }) => type === "interrupted").length,
          chunks: transitions.flatMap(({ chunk, ms }, index) =>
            chunk < 0 ? [] : [{ chunk, durationMs: transitions[index + 1].ms - ms }],
          ),
          underruns: window.record.events.flatMap(({ playback_underrun_ms }) =>
            playback_underrun_ms === undefined ? [] : [playback_underrun_ms],
          ),
        };
      });
      assert.ok(Math.abs(playback.renderMs - 300) < 1, JSON.stringify(playback));
      assert.equal(playback.interruptions, 0);
      assert.equal(playback.arrivalIntervalsMs.length, offsets.length - 1);
      assert.deepEqual(playback.chunks.map(({ chunk }) => chunk), offsets.map((_, index) => index));
      assert.ok(playback.chunks.every(({ durationMs }) => Math.abs(durationMs - 30) < 0.2), JSON.stringify(playback));
      if (!playbackBaseline) {
        assert.equal(playback.gapMs.length, 1, JSON.stringify(playback));
        assert.ok(playback.gapMs[0] < 29, JSON.stringify(playback));
        assert.deepEqual(playback.underruns, playback.gapMs.map(Math.round));
      }
      if (benchmark) {
        t.diagnostic(JSON.stringify({
          ...playback,
          mainThreadTaskMs: (after.TaskDuration - before.TaskDuration) * 1000,
          jsHeapChangeBytes: after.JSHeapUsedSize - before.JSHeapUsedSize,
        }));
      }
    });
  }
});

test("reviews a private recording lazily and synchronizes only explicit audio intervals", async () => {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, reducedMotion: "reduce" });
  const sampleRate = 8000;
  const frameCount = sampleRate * 4;
  const wave = Buffer.alloc(44 + frameCount * 2);
  wave.write("RIFF", 0);
  wave.writeUInt32LE(wave.length - 8, 4);
  wave.write("WAVEfmt ", 8);
  wave.writeUInt32LE(16, 16);
  wave.writeUInt16LE(1, 20);
  wave.writeUInt16LE(1, 22);
  wave.writeUInt32LE(sampleRate, 24);
  wave.writeUInt32LE(sampleRate * 2, 28);
  wave.writeUInt16LE(2, 32);
  wave.writeUInt16LE(16, 34);
  wave.write("data", 36);
  wave.writeUInt32LE(frameCount * 2, 40);
  for (let i = 0; i < frameCount; i++) {
    const amplitude = i < sampleRate * 2 ? 500 : 10000;
    wave.writeInt16LE(Math.round(amplitude * Math.sin(i * Math.PI * 2 / 32)), 44 + i * 2);
  }
  let signingRequests = 0;
  let mediaRequests = 0;
  await page.route("**/api/v1/conversations/fixture/recording", async (route) => {
    signingRequests++;
    assert.equal(route.request().headers().authorization, "Bearer fixture-owner-token");
    await route.fulfill({ json: { url: `${origin}/signed-fixture.wav`, expires_in: 120 } });
  });
  await page.route("**/signed-fixture.wav*", async (route) => {
    mediaRequests++;
    assert.equal(route.request().headers().authorization, undefined);
    const isDownload = new URL(route.request().url()).searchParams.has("download");
    await route.fulfill({
      status: 200,
      contentType: "audio/wav",
      headers: isDownload ? { "Content-Disposition": 'attachment; filename="fixture.wav"' } : undefined,
      body: wave,
    });
  });

  try {
    await page.goto(`${origin}/recording-review`);
    const call = {
      id: "fixture",
      recording_status: "available",
      recording_mime_type: "audio/wav",
      recording_duration_ms: 4000,
      started_at: "2026-01-01T00:00:00Z",
      transcript_complete: true,
      transcripts: [
        { sequence: 1, speaker: "user", text: "Historical timestamp only", timestamp: "2026-01-01T00:00:01Z" },
        { sequence: 2, speaker: "assistant", text: "Recorded interval", recording_start_ms: 2000, recording_end_ms: 3000 },
      ],
    };
    await page.evaluate((fixture) => window.renderReview(fixture), call);
    const load = page.getByRole("button", { name: "Load recording" });
    await load.waitFor();
    assert.equal(signingRequests, 0);
    assert.equal(mediaRequests, 0);
    await load.click();
    await page.waitForFunction(() => document.querySelectorAll(".cr-bars i").length === 160);
    const peaks = await page.locator(".cr-bars i").evaluateAll((bars) => bars.map((bar) => Number.parseFloat(bar.style.height)));
    assert.ok(Math.max(...peaks.slice(90)) > Math.max(...peaks.slice(0, 70)) * 2);
    assert.equal(signingRequests, 1);
    assert.equal(mediaRequests, 1);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true);
    assert.equal(await page.getByRole("button", { name: /^Seek to Caller/ }).count(), 0);
    await page.getByRole("button", { name: "Seek to Agent at 0:02" }).click();
    await page.locator('li[aria-current="true"]').getByText("Recorded interval").waitFor();
    await page.getByLabel("Playback speed").selectOption("1.5");
    assert.equal(await page.locator("audio").evaluate((audio) => audio.playbackRate), 1.5);
    await page.getByRole("button", { name: "Mute recording" }).click();
    assert.equal(await page.locator("audio").evaluate((audio) => audio.muted), true);
    await page.getByRole("button", { name: "Play recording" }).click();
    await page.getByRole("button", { name: "Pause recording" }).waitFor();
    downloadFixture = wave;
    const downloadEvent = page.waitForEvent("download");
    await page.getByRole("button", { name: "Download", exact: true }).click();
    const download = await downloadEvent;
    assert.equal(download.suggestedFilename(), "fixture.wav");
    assert.deepEqual(await readFile(await download.path()), wave);
    assert.equal(signingRequests, 2);
    await page.evaluate((fixture) => {
      window.priorAudio = document.querySelector("audio");
      window.renderReview({ ...fixture, id: "another-scope", transcripts: [fixture.transcripts[0]] });
    }, call);
    await page.getByText("Playback timestamps are unavailable.", { exact: false }).waitFor();
    assert.equal(await page.evaluate(() => window.priorAudio.paused && !window.priorAudio.hasAttribute("src")), true);
    assert.equal(await page.getByRole("button", { name: /^Seek to/ }).count(), 0);
    assert.equal(signingRequests, 2);
  } finally {
    downloadFixture = undefined;
    await page.close();
  }
});

test("opens linked calls, preserves refresh history and isolates conversation review by workspace", async () => {
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  const ids = {
    first: "11111111-1111-4111-a111-111111111111",
    second: "22222222-2222-4222-a222-222222222222",
    third: "33333333-3333-4333-a333-333333333333",
  };
  const makeCall = (id, name) => ({
    id, agent_name: name, started_at: "2026-12-04T01:00:00Z",
    duration_ms: 80_000, status: "completed", business_outcome: "declined",
    recording_status: "unavailable", transcripts: [], events: [],
    metrics: {}, facts: {}, outcome: { result: "declined" },
  });
  const totals = { calls: 54, completed: 42, duration_ms: 480_000, playable_recordings: 14 };
  const first = makeCall(ids.first, "First agent");
  const second = {
    ...makeCall(ids.second, "Second agent"),
    channel: "phone",
    direction: "inbound",
    masked_caller: "••••1234",
    metrics: { response_observations: [{ turn_number: 1, response_latency_ms: 900 }] },
    transcripts: Array.from({ length: 40 }, (_, index) => ({
      sequence: index,
      speaker: index % 2 ? "user" : "assistant",
      text: `Transcript message ${index + 1}`,
    })),
  };
  const third = makeCall(ids.third, "Third agent");
  const requests = [];
  let releaseHistory;
  let releaseThird;
  let releaseRefresh;
  let releaseNewWorkspace;
  let refreshGate;
  const historyGate = new Promise((resolve) => { releaseHistory = resolve; });
  const thirdGate = new Promise((resolve) => { releaseThird = resolve; });
  const workspaceGate = new Promise((resolve) => { releaseNewWorkspace = resolve; });

  await page.route("**/api/v1/conversations**", async (route) => {
    const url = new URL(route.request().url());
    const token = route.request().headers().authorization;
    requests.push({ path: url.pathname, query: url.searchParams, token });
    if (token === "Bearer new-owner") {
      await workspaceGate;
      if (url.pathname.endsWith("/conversations")) {
        await route.fulfill({ json: { items: [makeCall(ids.first, "New workspace agent")], next_offset: null } });
      } else {
        await route.fulfill({ status: 404 });
      }
    } else if (url.pathname.endsWith("/conversations")) {
      await historyGate;
      await refreshGate;
      await route.fulfill({ json: { items: [first, second, third], next_offset: 25, totals } });
    } else if (url.pathname.endsWith(ids.third)) {
      await thirdGate;
      await route.fulfill({ json: third }).catch(() => {});
    } else if (url.pathname.endsWith(ids.first) || url.pathname.endsWith(ids.second)) {
      await route.fulfill({ json: url.pathname.endsWith(ids.first) ? first : second });
    } else {
      await route.fulfill({ status: 404 });
    }
  });

  try {
    await page.goto(`${origin}/conversation-logs?conversation=${ids.second}`);
    const sheet = page.getByRole("dialog", { name: "Call details" });
    await sheet.getByRole("heading", { name: "Second agent" }).waitFor();
    await page.getByText("Loading call history").waitFor({ state: "attached" });
    releaseHistory();
    assert.equal(Math.round((await sheet.boundingBox()).width), 780);
    await page.keyboard.press("Escape");
    await sheet.waitFor({ state: "hidden" });
    const overview = page.getByRole("region", { name: "Totals for matching calls" });
    await overview.getByText("54", { exact: true }).waitFor();
    await overview.getByText("8:00", { exact: true }).waitFor();
    const columns = () => overview.evaluate((element) => getComputedStyle(element).gridTemplateColumns.split(" ").length);
    assert.equal(await columns(), 4);
    await page.setViewportSize({ width: 1024, height: 768 });
    assert.equal(await columns(), 4);

    await page.getByRole("row", { name: /Third agent/ }).getByText("Completed").click();
    await until(() => requests.some(({ path }) => path.endsWith(ids.third)));
    await page.evaluate((id) => history.pushState(null, "", `?conversation=${id}`), ids.second);
    await sheet.getByRole("heading", { name: "Second agent" }).waitFor();
    releaseThird();
    assert.equal(requests.filter(({ path }) => path.endsWith(ids.second)).length, 1);
    await sheet.getByRole("button", { name: "Performance", exact: true }).click();
    await sheet.getByText("0.90s", { exact: true }).waitFor();
    await page.keyboard.press("Escape");
    await sheet.waitFor({ state: "hidden" });

    refreshGate = new Promise((resolve) => { releaseRefresh = resolve; });
    await page.getByRole("button", { name: "Refresh", exact: true }).click();
    await page.getByText("Updating…").waitFor();
    assert.equal(await page.getByRole("button", { name: "First agent" }).isVisible(), true);
    releaseRefresh();
    await page.getByText("Updating…").waitFor({ state: "detached" });

    const searchRequest = page.waitForRequest((request) => new URL(request.url()).searchParams.get("q") === "declined");
    await page.getByRole("searchbox", { name: "Search call history" }).fill("declined");
    await searchRequest;
    await page.getByRole("combobox", { name: "Call status" }).selectOption("completed");
    await until(() => requests.some(({ query }) => query.get("status") === "completed" && query.get("q") === "declined"));
    const nextPage = page.waitForRequest((request) => new URL(request.url()).searchParams.get("offset") === "25");
    await page.getByRole("button", { name: "Next page" }).click();
    await nextPage;
    await page.getByText("26–28 of 54", { exact: true }).waitFor();

    await page.setViewportSize({ width: 390, height: 844 });
    assert.equal(await columns(), 2);
    const secondCall = page.getByRole("button", { name: "Second agent" });
    await secondCall.focus();
    await page.keyboard.press("Enter");
    await sheet.getByRole("heading", { name: "Second agent" }).waitFor();
    assert.equal(Math.round((await sheet.boundingBox()).width), 390);
    assert.equal(await sheet.evaluate((element) => element.scrollWidth <= element.clientWidth), true);
    await sheet.getByText("Transcript message 40", { exact: true }).scrollIntoViewIfNeeded();
    const close = sheet.getByRole("button", { name: "Close call details" });
    assert.ok((await close.boundingBox()).y < 80);
    await page.keyboard.press("Tab");
    assert.equal(await sheet.evaluate((element) => element.contains(document.activeElement)), true);
    await page.keyboard.press("Escape");
    await sheet.waitFor({ state: "hidden" });
    assert.equal(await secondCall.evaluate((element) => element === document.activeElement), true);
    await secondCall.click();
    await sheet.getByRole("heading", { name: "Second agent" }).waitFor();
    assert.equal(await page.locator(".cl-table").evaluate((table) => getComputedStyle(table).overflowY), "visible");
    await page.setViewportSize({ width: 1280, height: 800 });
    const roadmap = page.locator(".cl-coming-soon");
    assert.equal(await roadmap.locator("img").getAttribute("src"), "/gif/dashboard-gif/conversation-review.gif");
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.locator(".cl-detail-header").getByText("Phone", { exact: true }).waitFor();
    await page.getByText("Technical details", { exact: true }).click();
    await page.getByText("••••1234", { exact: true }).waitFor();
    const status = page.locator(".cl-detail-header .cl-status");
    const darkColor = await status.evaluate((element) => getComputedStyle(element).color);
    await page.evaluate(() => { document.documentElement.dataset.theme = "light"; });
    assert.notEqual(await status.evaluate((element) => getComputedStyle(element).color), darkColor);

    await page.evaluate(() => window.renderLogs({ userId: "new-owner", orgId: "new-org", isSignedIn: true, sessionId: "new-session" }));
    await page.getByRole("heading", { name: "Second agent" }).waitFor({ state: "detached" });
    await page.getByRole("button", { name: /First agent/ }).waitFor({ state: "detached" });
    releaseNewWorkspace();
    await page.getByRole("button", { name: /New workspace agent/, includeHidden: true }).waitFor();
    await page.getByRole("alert").filter({ hasText: "no longer available" }).waitFor();

    await page.evaluate(() => window.renderLogs({ userId: "new-owner", orgId: "another-org", isSignedIn: true, sessionId: "new-session", token: "owner" }));
    await page.getByRole("button", { name: /New workspace agent/ }).waitFor({ state: "detached" });
    await page.getByRole("heading", { name: "Second agent" }).waitFor();
    await page.evaluate(() => window.renderLogs({ isSignedIn: false }));
    await page.getByRole("heading", { name: "Sign in to view calls" }).waitFor();
    assert.equal(await page.getByRole("heading", { name: "Second agent" }).count(), 0);
  } finally {
    releaseHistory();
    releaseThird();
    releaseRefresh?.();
    releaseNewWorkspace();
    await page.close();
  }
});

test("shows measured analytics and keeps historical turn times unavailable", async (t) => {
  const page = await browser.newPage();
  t.after(() => page.close());
  const common = {
    organization_id: "authenticated-aangan-demo", agent_id: "asha", agent_name: "Asha",
    started_at: new Date().toISOString(), connected_at: new Date().toISOString(),
    ended_at: new Date().toISOString(), duration_ms: 12000, status: "completed",
    recording_status: "available", outcome: { result: "declined" },
  };
  await page.route("**/api/v1/conversations/analytics?*", async (route) => {
    assert.equal(route.request().headers().authorization, "Bearer owner");
    if (new URL(route.request().url()).searchParams.get("channel") === "phone") {
      await route.fulfill({ json: { history_capped: false, calls: [] } });
      return;
    }
    await route.fulfill({
      json: {
        history_capped: false,
        calls: [
          { ...common, id: "recent", metrics: { response_observations: [
            { turn_number: 1, response_latency_ms: 100 },
            { turn_number: 2, response_latency_ms: 300 },
          ] } },
          { ...common, id: "historical", metrics: { average_response_latency_ms: 400 } },
        ],
      },
    });
  });
  await page.goto(`${origin}/analytics-review`);
  assert.equal(await page.locator(".an-roadmap img").getAttribute("src"), "/gif/dashboard-gif/asha-performance.gif");
  const chooser = page.getByLabel("Conversation", { exact: true });
  await chooser.waitFor();
  await chooser.selectOption("recent");
  await page.getByText("200 ms", { exact: true }).first().waitFor();
  await chooser.selectOption("historical");
  await page.getByText("This call saved an average of 400 ms. Individual turn times are unavailable.").waitFor();
  await page.getByLabel("Call channel").selectOption("phone");
  await page.getByRole("heading", { name: "No calls in this period" }).waitFor();
  assert.equal(await chooser.count(), 0);
  assert.equal(await page.getByRole("link", { name: "Open voice demo" }).getAttribute("href"), "/demo/loan-agent");
  await page.setViewportSize({ width: 390, height: 844 });
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
});

test("dedupes, caches, expires and invalidates dashboard resources", async () => {
  const page = await browser.newPage();
  try {
    await page.goto(`${origin}/cache-fixture`);
    const loads = () =>
      page.evaluate(() => window.cacheLoads.map(({ id, key }) => `${id}:${key}`));
    const waitForLoads = (count) =>
      until(async () => (await loads()).length >= count);

    await page.evaluate(() =>
      window.renderCache([
        { probeId: "a", resourceKey: "cache:shared", delay: 80 },
        { probeId: "b", resourceKey: "cache:shared", delay: 80 },
      ]),
    );
    await page
      .locator('[data-probe="a"][data-value]:not([data-value=""])')
      .waitFor();
    await page
      .locator('[data-probe="b"][data-value]:not([data-value=""])')
      .waitFor();
    assert.equal((await loads()).length, 1, "concurrent reads share a request");

    await page.evaluate(() => window.renderCache([]));
    await page.evaluate(() =>
      window.renderCache([
        { probeId: "a", resourceKey: "cache:shared", delay: 80 },
      ]),
    );
    assert.notEqual(
      await page.locator('[data-probe="a"]').getAttribute("data-value"),
      "",
      "a warm cache renders before the effect runs",
    );
    assert.equal((await loads()).length, 1, "a warm cache avoids a request");

    await page.evaluate(() =>
      window.renderCache([
        {
          probeId: "a",
          resourceKey: "cache:shared",
          delay: 10,
          revision: 1,
        },
      ]),
    );
    await waitForLoads(2);
    const refreshed = await page
      .locator('[data-probe="a"]')
      .getAttribute("data-value");
    assert.notEqual(refreshed, "");

    await page.evaluate(() => window.invalidateCache("cache:shared"));
    await waitForLoads(3);
    await page
      .locator('[data-probe="a"][data-value]:not([data-value=""])')
      .waitFor();

    await page.evaluate(() =>
      window.renderCache([
        { probeId: "ttl", resourceKey: "cache:ttl", ttlMs: 20 },
        { probeId: "left", resourceKey: "cache:scope:left", delay: 20 },
        { probeId: "right", resourceKey: "cache:scope:right", delay: 20 },
      ]),
    );
    await page
      .locator('[data-probe="ttl"][data-value]:not([data-value=""])')
      .waitFor();
    await page.evaluate(() => window.renderCache([]));
    await new Promise((resolve) => setTimeout(resolve, 60));
    const beforeExpiry = (await loads()).length;
    await page.evaluate(() =>
      window.renderCache([
        { probeId: "ttl", resourceKey: "cache:ttl", ttlMs: 20, delay: 100 },
      ]),
    );
    assert.notEqual(
      await page.locator('[data-probe="ttl"]').getAttribute("data-value"),
      "",
      "an expired entry still renders from cache",
    );
    await waitForLoads(beforeExpiry + 1);
    await page
      .locator('[data-probe="ttl"][data-value]:not([data-value=""])')
      .waitFor();
    const scopes = await loads();
    assert.ok(
      scopes.includes("left:cache:scope:left") &&
        scopes.includes("right:cache:scope:right"),
      "scoped keys do not share cached data",
    );

    await page.evaluate(() =>
      window.renderCache([
        { probeId: "race", resourceKey: "cache:race", delay: 160 },
      ]),
    );
    await until(async () => (await loads()).some((key) => key.startsWith("race:")));
    await page.evaluate(() =>
      window.renderCache([
        {
          probeId: "race",
          resourceKey: "cache:race",
          delay: 10,
          revision: 1,
        },
      ]),
    );
    await page
      .locator('[data-probe="race"][data-value]:not([data-value=""])')
      .waitFor();
    const raced = await page
      .locator('[data-probe="race"]')
      .getAttribute("data-value");
    await new Promise((resolve) => setTimeout(resolve, 220));
    assert.equal(
      await page.locator('[data-probe="race"]').getAttribute("data-value"),
      raced,
      "a stale response cannot replace a newer one",
    );
  } finally {
    await page.close();
  }
});

test("a forced resource refresh runs once instead of looping", async () => {
  const page = await browser.newPage();
  try {
    await page.goto(`${origin}/cache-fixture`);
    const loads = () =>
      page.evaluate(() => window.cacheLoads.map(({ id, key }) => `${id}:${key}`));
    await page.evaluate(() =>
      window.renderCache([
        { probeId: "refresh", resourceKey: "cache:refresh", delay: 10 },
      ]),
    );
    await until(async () => (await loads()).length === 1);
    await page
      .locator('[data-probe="refresh"][data-value]:not([data-value=""])')
      .waitFor();
    await page.evaluate(() =>
      window.renderCache([
        {
          probeId: "refresh",
          resourceKey: "cache:refresh",
          delay: 10,
          revision: 1,
        },
      ]),
    );
    await until(async () => (await loads()).length === 2);
    await new Promise((resolve) => setTimeout(resolve, 250));
    assert.equal(
      (await loads()).length,
      2,
      "one manual refresh must not trigger a request loop",
    );
  } finally {
    await page.close();
  }
});

test("identifies history and analytics endpoint 404s as API failures", async (t) => {
  const historyPage = await browser.newPage();
  const analyticsPage = await browser.newPage();
  t.after(async () => {
    await historyPage.close();
    await analyticsPage.close();
  });
  await historyPage.route(/\/api\/v1\/conversations\?/, (route) =>
    route.fulfill({ status: 404, json: { detail: "Not Found" } }),
  );
  await historyPage.goto(`${origin}/conversation-logs`);
  await historyPage
    .getByText(
      "The conversation history endpoint returned 404. Check that the API is running the current version.",
    )
    .waitFor();
  assert.equal(
    await historyPage.getByText("This conversation or recording is no longer available.").count(),
    0,
  );

  await analyticsPage.route(/\/api\/v1\/conversations\/analytics\?/, (route) =>
    route.fulfill({ status: 404, json: { detail: "Not Found" } }),
  );
  await analyticsPage.goto(`${origin}/analytics-review`);
  await analyticsPage
    .getByText(
      "The analytics endpoint returned 404. Check that the API is running the current version.",
    )
    .waitFor();
});

test("renders Studio template, knowledge and published Playground in Chromium", async () => {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  const draft = { name: "Support desk", instructions: "Use the store policy.", language: "en", allowed_tools: [], knowledge_revision: "policy" };
  let created;
  let empty = true;
  await page.route(/\/api\/v1\/agents(?:[/?]|$)/, async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/publish")) return route.fulfill({ json: { version: 1, definition: draft } });
    if (route.request().method() === "POST") {
      created = route.request().postDataJSON();
      return route.fulfill({ json: { id: "support", draft: created }, status: 201 });
    }
    if (path.endsWith("/overview")) return route.fulfill({ json: {
      agents: empty ? [] : [{ id: "support", draft, draft_revision: 1, updated_at: "2026-12-04T10:00:00Z" }],
      versions: empty ? [] : [{ agent_id: "support", version: 1, definition: draft }],
      usage: { used: empty ? 0 : 1, limit: 1 },
    } });
    if (path.endsWith("/usage")) return route.fulfill({ json: { used: 0, limit: 1 } });
    if (path.endsWith("/versions")) return route.fulfill({ json: [{ version: 1, definition: draft }] });
    if (path.endsWith("/knowledge/policy")) return route.fulfill({ json: { documents: [{ source: "Returns.txt", text: "Returns within 30 days." }] } });
    if (path.endsWith("/voices")) return route.fulfill({ json: { voices: [{ name: "Tina", description: "Warm" }] } });
    return route.fulfill({ json: empty ? [] : [{ id: "support", draft, draft_revision: 1 }] });
  });
  let studioRecording;
  let holdRecording = false;
  let releaseUpload;
  const pendingUpload = new Promise((resolve) => { releaseUpload = resolve; });
  await page.route(`**/conversations/${recordingId}/recording?*`, async (route) => {
    studioRecording = route.request().postDataBuffer();
    if (holdRecording) await pendingUpload;
    await route.fulfill({ json: recordingMetadata(route.request(), "available") });
  });
  let studioPeer;
  let recordingExpected = true;
  await page.routeWebSocket("**/api/v1/agents/support/versions/1/voice", (socket) => {
    studioPeer = socket;
    socket.onMessage((message) => {
      if (typeof message !== "string") return;
      const event = JSON.parse(message);
      if (event.type === "auth") {
        assert.equal(Boolean(event.recording_consent), recordingExpected);
        accept(socket, { conversation_id: recordingId, recording_allowed: recordingExpected });
        socket.send(tone(660, 0.8));
        send(socket, { type: "transcript", role: "assistant", text: "Returns are accepted within 30 days." });
      }
      if (event.type === "end") {
        send(socket, { type: "ended", reason: "user_end" });
        socket.close({ code: 1000 });
      }
    });
  });
  const savePreview = async (name) => {
    if (!process.env.STUDIO_PREVIEW_DIR) return;
    await page.screenshot({ path: join(process.env.STUDIO_PREVIEW_DIR, name + ".png"), fullPage: true });
  };
  try {
    await page.goto(origin + "/studio-fixture?mode=builder&template=customer-support");
    assert.equal(await page.getByLabel("Name", { exact: true }).inputValue(), "Customer support");
    assert.match(await page.getByLabel("Opening greeting").inputValue(), /customer support/);
    await page.getByLabel("Name", { exact: true }).fill("Support desk");
    await page.locator('.studio-draft-preview img').evaluate((image) => image.decode());
    await savePreview("builder-top");
    await page.getByRole("link", { name: "Advanced settings" }).click();
    await page.locator("#agent-advanced summary").click();
    await page.getByLabel("Maximum call duration (seconds)").scrollIntoViewIfNeeded();
    assert.ok(await page.locator(".studio-scroll").evaluate((region) => region.scrollTop) > 0);
    assert.equal(await page.getByLabel("Maximum call duration (seconds)").isVisible(), true);
    await savePreview("builder-mobile");
    await page.getByRole("button", { name: "Create draft" }).click();
    await page.waitForURL(/dashboard\/knowledge\?agent=support&setup=1$/);
    assert.equal(created.name, "Support desk");
    empty = false;
    await page.goto(origin + "/studio-fixture?mode=knowledge&agent=support&setup=1");
    await page.getByText("Support desk is ready to learn").waitFor();
    await page.getByRole("button", { name: "Publish and continue" }).click();
    await page.waitForURL(/dashboard\/playground\?agent=support$/);
    await page.goto(origin + "/studio-fixture?mode=agents");
    await page.getByRole("link", { name: "Support desk" }).waitFor();
    await page.getByRole("heading", { name: "Keep building" }).waitFor();
    await savePreview("agents-populated");
    await page.goto(origin + "/studio-fixture?mode=knowledge&agent=support");
    await page.getByText("Returns.txt", { exact: true }).waitFor();
    await savePreview("knowledge-populated");
    await page.goto(origin + "/studio-fixture?mode=playground&agent=support");
    await page.getByRole("button", { name: "Start conversation" }).waitFor();
    assert.equal(await page.getByLabel("Published version").inputValue(), "1");
    assert.equal(await page.getByRole("button", { name: "Start conversation" }).isEnabled(), true);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await savePreview("playground-mobile");
    await page.getByRole("checkbox", { name: /Record both speakers/ }).check();
    await page.getByRole("button", { name: "Start conversation" }).click();
    await page.getByText("Returns are accepted within 30 days.").waitFor();
    for (let index = 0; index < 18; index++) {
      send(studioPeer, { type: "transcript", role: "customer", text: "Question " + index });
    }
    await page.getByText("Question 17").waitFor();
    const viewport = page.locator(".studio-transcript__scroll");
    await page.waitForFunction(() => {
      const el = document.querySelector(".studio-transcript__scroll");
      return el.scrollHeight - el.scrollTop - el.clientHeight < 3;
    });
    await viewport.evaluate((el) => { el.scrollTop = 0; el.dispatchEvent(new Event("scroll")); });
    send(studioPeer, { type: "transcript", role: "assistant", text: "New answer" });
    await page.getByRole("button", { name: "New messages" }).waitFor();
    await page.getByRole("button", { name: "New messages" }).click();
    await page.getByRole("button", { name: "New messages" }).waitFor({ state: "hidden" });

    await page.locator('.studio-call[data-phase="speaking"]').waitFor();
    await page.waitForFunction(() => Number(document.querySelector(".studio-orb").style.getPropertyValue("--speaker")) > 0);
    await page.getByRole("button", { name: "End conversation" }).click();
    await page.getByRole("heading", { name: "Conversation ended" }).waitFor();
    await page.getByText("Recording saved", { exact: true }).waitFor();
    assert.ok(studioRecording.length > 0);

    holdRecording = true;
    await page.getByRole("button", { name: "Start conversation" }).click();
    await page.getByText("Recording both speakers", { exact: true }).waitFor();
    await page.waitForFunction(() => Number(document.querySelector(".studio-orb").style.getPropertyValue("--speaker")) > 0);
    const previousUpload = page.waitForRequest((request) =>
      request.url().includes(`/conversations/${recordingId}/recording?`),
    );
    await page.getByRole("button", { name: "End conversation" }).click();
    await page.getByRole("heading", { name: "Conversation ended" }).waitFor();
    const upload = await previousUpload;
    recordingExpected = false;
    await page.getByRole("checkbox", { name: /Record both speakers/ }).uncheck();
    await page.getByRole("button", { name: "Start conversation" }).click();
    await page.getByText("Returns are accepted within 30 days.").waitFor();
    releaseUpload();
    const response = await upload.response();
    assert.equal(await response.finished(), null);
    await page.getByRole("button", { name: "End conversation" }).click();
    await page.getByRole("heading", { name: "Conversation ended" }).waitFor();
    assert.equal(await page.getByText("Recording saved", { exact: true }).count(), 0);

    await page.setViewportSize({ width: 1120, height: 800 });
    empty = true;
    await page.goto(origin + "/studio-fixture?mode=agents");
    await page.getByRole("heading", { name: "Create your first agent" }).waitFor();
    await page.evaluate(() => {
      document.documentElement.dataset.theme = "dark";
      document.body.style.cssText = "background:#1b1919;color:#f3eee8;font-family:system-ui;padding:20px";
    });
    await savePreview("agents-dark");
    await page.goto(origin + "/studio-fixture?mode=knowledge");
    await page.getByRole("heading", { name: "Give your agent the right answers" }).waitFor();
    await savePreview("knowledge-light");

  } finally {
    releaseUpload();
    await page.close();
  }
});

test("settings avatars show the signed-in user and the active organization image", async () => {
  const page = await browser.newPage({ viewport: { width: 1024, height: 800 } });
  try {
    await page.goto(origin + "/settings-fixture");
    await page.evaluate(() =>
      window.renderSettings({
        user: {
          id: "user-1",
          fullName: "Asha Rao",
          username: "asha",
          imageUrl: "/avatar-user.png",
          primaryEmailAddress: { emailAddress: "asha@example.com" },
        },
        organization: {
          id: "org-1",
          name: "Aangan Capital",
          slug: "aangan",
          hasImage: true,
          imageUrl: "/avatar-org.png",
        },
      }),
    );
    const userImage = page.locator(".dashboard-settings__avatar img");
    const organizationImage = page.locator(
      ".dashboard-settings__organization-avatar img",
    );
    await userImage.waitFor();
    await organizationImage.waitFor();
    assert.equal(await userImage.getAttribute("src"), "/avatar-user.png");
    assert.equal(await organizationImage.getAttribute("src"), "/avatar-org.png");
    const box = await userImage.boundingBox();
    assert.equal(Math.round(box.width), 32);
    assert.equal(Math.round(box.height), 32);
    assert.equal(
      await userImage.evaluate((element) => getComputedStyle(element).objectFit),
      "cover",
    );

    // Switching workspaces must swap the organization artwork, not the user's.
    await page.evaluate(() =>
      window.renderSettings({
        organization: {
          id: "org-2",
          name: "Second Workspace",
          slug: "second",
          hasImage: true,
          imageUrl: "/avatar-org-2.png",
        },
      }),
    );
    await page.waitForFunction(
      () =>
        document
          .querySelector(".dashboard-settings__organization-avatar img")
          ?.getAttribute("src") === "/avatar-org-2.png",
    );
    assert.equal(await userImage.getAttribute("src"), "/avatar-user.png");

    // Missing images fall back to initials instead of a broken image.
    await page.evaluate(() =>
      window.renderSettings({
        user: {
          id: "user-2",
          fullName: "Ravi Kumar",
          username: "ravi",
          imageUrl: "/avatar-missing.png",
          primaryEmailAddress: { emailAddress: "ravi@example.com" },
        },
        organization: {
          id: "org-3",
          name: "Beta Works",
          slug: "beta",
          hasImage: false,
          imageUrl: "",
        },
      }),
    );
    const userFallback = page.locator(
      ".dashboard-settings__avatar .dashboard-settings__avatar-fallback",
    );
    const organizationFallback = page.locator(
      ".dashboard-settings__organization-avatar .dashboard-settings__avatar-fallback",
    );
    await userFallback.waitFor();
    await organizationFallback.waitFor();
    assert.equal((await userFallback.textContent()).trim(), "RK");
    assert.equal((await organizationFallback.textContent()).trim(), "BW");
    assert.equal(
      await page.locator(".dashboard-settings__avatar img").count(),
      0,
    );
  } finally {
    await page.close();
  }
});

test("dashboard shell scrolls without horizontal overflow at every width", async () => {
  const page = await browser.newPage({ viewport: { width: 360, height: 640 } });
  try {
    for (const width of [360, 390, 430, 768, 1440]) {
      await page.setViewportSize({ width, height: width >= 768 ? 800 : 640 });
      await page.goto(origin + "/shell-fixture");
      const layout = await page.evaluate(() => {
        const content = document.querySelector(".dashboard-content");
        const drawer = document.querySelector(
          ".dashboard-drawer .dashboard-navigation",
        );
        const input = document.querySelector(".dashboard-content input");
        content.scrollTop = 400;
        const scrolled = content.scrollTop;
        content.scrollTop = 0;
        const drawerOverflow = getComputedStyle(drawer);
        return {
          pageOverflow: document.documentElement.scrollWidth - innerWidth,
          contentOverflow: content.scrollWidth - content.clientWidth,
          contentScrolls: content.scrollHeight > content.clientHeight,
          scrolled,
          drawerOverflowY: drawerOverflow.overflowY,
          drawerScrolls: drawer.scrollHeight > drawer.clientHeight,
          inputFontSize: Number.parseFloat(getComputedStyle(input).fontSize),
        };
      });
      assert.ok(
        layout.pageOverflow <= 1,
        `page overflows horizontally at ${width}px`,
      );
      assert.ok(
        layout.contentOverflow <= 1,
        `dashboard content overflows horizontally at ${width}px`,
      );
      assert.equal(layout.contentScrolls, true);
      assert.ok(layout.scrolled > 0);
      assert.equal(layout.drawerOverflowY, "auto");
      assert.equal(layout.drawerScrolls, true);
      if (width <= 900) {
        // 16px avoids the iOS focus zoom that breaks the mobile layout.
        assert.ok(layout.inputFontSize >= 16);
      } else {
        assert.ok(layout.inputFontSize < 16);
      }
    }

    await page.setViewportSize({ width: 360, height: 640 });
    await page.goto(origin + "/shell-fixture");
    assert.equal(
      await page.evaluate(() => {
        const drawer = document.querySelector(
          ".dashboard-drawer .dashboard-navigation",
        );
        drawer.scrollTop = drawer.scrollHeight;
        const settings = document.querySelector("#drawer-settings");
        return (
          drawer.scrollTop > 0 &&
          settings.getBoundingClientRect().bottom <= innerHeight + 1
        );
      }),
      true,
    );
  } finally {
    await page.close();
  }
});
