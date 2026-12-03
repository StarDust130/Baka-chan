import assert from "node:assert/strict";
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

let browser;
let server;
let origin;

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
      "exports.useAuth = () => ({ isLoaded: true, isSignedIn: false, getToken: async () => null });",
    ],
    ["./demo.css", ""],
    [
      "@animate-ui/react/icons",
      "exports.AnimateIcon = ({ children }) => children;",
    ],
    [
      "../../components/animate-ui/icons/hugeicons/audio-lines",
      "exports.AudioLines = () => null;",
    ],
    [
      "../../components/animate-ui/icons/hugeicons/phone-call",
      "exports.PhoneCall = () => null;",
    ],
    ["../../components/shared/brand", "exports.Brand = () => null;"],
    [
      "../../components/shared/theme-switcher",
      "exports.ThemeToggle = () => null;",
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
      root.render(createElement(LoanAgentDemo, { phone: null, apiBase: location.origin, showDiagnostics }));
    };
    window.renderDemo(false);
  `;
}

before(async () => {
  const source = await readFile(documentUrl, "utf8");
  const compiled = ts.transpileModule(source, {
    compilerOptions: {
      target: ts.ScriptTarget.ES2022,
      module: ts.ModuleKind.ESNext,
    },
  }).outputText;
  const worklet = await readFile(workletUrl, "utf8");
  const demo = await demoFixture();
  const scripts = new Map([
    ["/voice-connection.js", compiled],
    ["/call-recording", ts.transpileModule(await readFile(recordingUrl, "utf8"), {
      compilerOptions: {
        target: ts.ScriptTarget.ES2022,
        module: ts.ModuleKind.ESNext,
      },
    }).outputText],
    ["/voice-audio.js", worklet],
    ["/fixture.js", demo],
  ]);
  server = createServer((request, response) => {
    if (request.url === "/api/v1/agents/public/aangan/voices") {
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
    } else if (scripts.has(request.url)) {
      response.setHeader(
        "Content-Type",
        "application/javascript; charset=utf-8",
      );
      response.end(scripts.get(request.url));
    } else {
      response.setHeader("Content-Type", "text/html; charset=utf-8");
      response.end(
        request.url === "/demo/loan-agent"
          ? `<!doctype html><title>Aangan Loan Assistant test</title><div id="fixture"></div><script defer src="/fixture.js"></script>`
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

async function until(condition) {
  const expires = Date.now() + deadline;
  while (Date.now() < expires) {
    const result = await condition();
    if (result) return result;
    await new Promise((resolve) => setTimeout(resolve, heartbeat));
  }
  assert.fail("Timed out waiting for voice activity");
}

async function setup(t, onEvent, silentInput = false, recordingConsent = false) {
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
  await page.evaluate(async ({ silentInput, recordingConsent }) => {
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
      if (silentInput || recordingConsent) {
        const context = new AudioContext();
        window.record.silentContext = context;
        const destination = context.createMediaStreamDestination();
        const microphone = recordingConsent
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
  }, { silentInput, recordingConsent });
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
    if (event.type === "end") send(socket, { type: "ended", reason: "user_end" });
  }, false, true);
  let upload;
  await page.route(`**/conversations/${recordingId}/recording?*`, async (route) => {
    upload = route.request();
    await route.fulfill({ status: 200 });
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
  await page.evaluate(() => window.session.end());
  await waitForStatus(page, "ended");
  await until(() => upload);
  await assertReleased(page);
  assert.equal(upload.method(), "PUT");
  assert.equal(new URL(upload.url()).searchParams.get("partial"), "false");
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
    await route.fulfill({ status: attempts.length === 1 ? 503 : 200 });
  });
  await waitForStatus(page, "ready");
  await until(() => countAudio(messages) > 10);
  peer.close({ code: 1011 });
  await waitForStatus(page, "ended");
  await until(() => attempts.length === 2);
  await until(() => page.evaluate(() => window.record.recordingStatuses.at(-1) === "partial"));
  assert.equal(new URL(attempts[0].url()).searchParams.get("partial"), "true");
  assert.deepEqual(attempts[0].postDataBuffer(), attempts[1].postDataBuffer());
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

test("opens anonymous Aangan calls and shows private development diagnostics", async (t) => {
  const page = await browser.newPage();
  page.setDefaultTimeout(deadline);
  t.after(() => page.close());
  const socketUrls = [];
  const controlEvents = [];
  let peer;
  await page.routeWebSocket(
    /\/api\/v1\/agents\/public\/aangan\/voice/,
    (socket) => {
      peer = socket;
      socketUrls.push(new URL(socket.url()));
      accept(socket);
      socket.onMessage((message) => {
        if (typeof message !== "string") return;
        const event = JSON.parse(message);
        if (event.type !== "ping") controlEvents.push(event);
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
  assert.equal(
    await page.getByRole("button", { name: "Sign in to call" }).count(),
    0,
  );
  assert.equal(await page.evaluate(() => window.demoStreams.length), 0);
  assert.equal(socketUrls.length, 0);
  await page.evaluate(() => window.renderDemo(true));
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

test("shows public call connection quality from matching WebSocket probes", async (t) => {
  const page = await browser.newPage();
  t.after(() => page.close());
  const probes = [];
  let peer;
  await page.routeWebSocket(
    "**/api/v1/agents/public/aangan/voice",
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
