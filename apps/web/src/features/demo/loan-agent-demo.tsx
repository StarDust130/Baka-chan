"use client";

import Link from "next/link";
import Image from "next/image";
import { useAuth } from "@clerk/nextjs";
import "./demo.css";
import type { RecordingStatus } from "../../app/call-recording";
import {
  useEffect,
  useEffectEvent,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
  type RefObject,
} from "react";
import {
  Check,
  Copy,
  Mic,
  MicOff,
  Phone,
  PhoneOff,
} from "lucide-react";
import { AnimateIcon } from "@animate-ui/react/icons";
import {
  VoiceConnection,
  type BrowserAudioDiagnostics,
  type VoiceConnectionQuality,
} from "../../app/voice-connection";
import { PhoneCall } from "../../components/animate-ui/icons/hugeicons/phone-call";
import { Brand } from "../../components/shared/brand";
import { ThemeToggle } from "../../components/shared/theme-switcher";
import { GitHubIcon } from "../landing/github-icon";

export type LoanCallState =
  | "idle"
  | "connecting"
  | "listening"
  | "thinking"
  | "speaking"
  | "interrupted"
  | "ending"
  | "disconnected"
  | "ended";

export type LoanDemoPhone = {
  display: string;
  href: string;
};

const callStateLabels: Record<LoanCallState, string> = {
  idle: "Not connected",
  connecting: "Connecting",
  listening: "Listening",
  thinking: "Preparing response",
  speaking: "Asha is speaking",
  interrupted: "Interrupted",
  ending: "Ending call",
  disconnected: "Call failed",
  ended: "Call ended",
};

const connectedStates: LoanCallState[] = [
  "listening",
  "thinking",
  "speaking",
  "interrupted",
];

const connectionQualityLabels: Record<VoiceConnectionQuality, string> = {
  checking: "Checking connection",
  good: "Connection good",
  unstable: "Connection unstable",
  poor: "Connection poor",
};

// Visual-only spring. The stable outer hit area never moves and pointer events
// never cause React state updates or touch the audio transport.
export function CallVisualizer({
  state,
  audioLevel = 0,
  microphoneLevel,
  agentAudioLevel,
  muted = false,
  levelSink: levelSinkRef,
}: {
  state: LoanCallState;
  audioLevel?: number;
  microphoneLevel?: number;
  agentAudioLevel?: number;
  muted?: boolean;
  levelSink?: RefObject<((microphone: number, speaker: number) => void) | null>;
}) {
  const surface = useRef<HTMLDivElement>(null);
  const elastic = useRef<HTMLDivElement>(null);
  const drag = useRef<{ id: number; x: number; y: number; limit: number } | null>(null);
  const bounds = useRef<DOMRect | null>(null);
  const target = useRef({ x: 0, y: 0, press: 0, level: 0 });
  const wake = useRef<() => void>(() => {});
  const reduced = useRef(false);

  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const current = { x: 0, y: 0, press: 0, level: 0 };
    const speed = { x: 0, y: 0, press: 0, level: 0 };
    let frame = 0;
    let previous = 0;
    const keys = ["x", "y", "press", "level"] as const;
    function render(time: number) {
      frame = 0;
      if (reduced.current || !elastic.current) return;
      // 30 fps is sufficient for this soft, decorative motion. Audio transport
      // remains independent; do not force a DOM update every display frame.
      if (previous && time - previous < 32) {
        frame = window.requestAnimationFrame(render);
        return;
      }
      const dt = previous ? Math.min(0.05, (time - previous) / 1000) : 1 / 30;
      previous = time;
      // Substeps keep the spring stable even when a browser drops a frame.
      const steps = Math.max(1, Math.ceil(dt * 120));
      for (let i = 0; i < steps; i++) {
        for (const key of keys) {
          const stiffness = key === "level" ? 160 : 210;
          const damping = key === "level" ? 25 : drag.current ? 26 : 17;
          speed[key] += (stiffness * (target.current[key] - current[key]) - damping * speed[key]) * dt / steps;
          current[key] += speed[key] * dt / steps;
        }
      }
      const level = Math.max(0, Math.min(1, current.level));
      const scale = 1 + level * .105 - current.press * .075;
      const stretchX = Math.min(.14, Math.abs(current.x) * .003);
      const stretchY = Math.min(.14, Math.abs(current.y) * .003);
      elastic.current.style.transform = `translate3d(${current.x.toFixed(2)}px, ${current.y.toFixed(2)}px, 0) rotate(${(current.x * .18).toFixed(2)}deg) scale(${(scale + stretchX - stretchY * .42).toFixed(4)}, ${(scale + stretchY - stretchX * .42).toFixed(4)})`;
      const moving = keys.some((key) => Math.abs(target.current[key] - current[key]) > .001 || Math.abs(speed[key]) > .01);
      if (moving) frame = window.requestAnimationFrame(render);
      else previous = 0;
    }
    wake.current = () => {
      if (!frame && !reduced.current) frame = window.requestAnimationFrame(render);
    };
    const syncMotion = () => {
      reduced.current = media.matches;
      if (media.matches) {
        window.cancelAnimationFrame(frame);
        frame = 0;
        previous = 0;
        target.current.x = target.current.y = target.current.press = 0;
        for (const key of keys) { current[key] = 0; speed[key] = 0; }
        if (elastic.current) elastic.current.style.transform = "";
      } else wake.current();
    };
    syncMotion();
    media.addEventListener("change", syncMotion);
    return () => {
      media.removeEventListener("change", syncMotion);
      window.cancelAnimationFrame(frame);
      wake.current = () => {};
    };
  }, []);

  const rawLevel = muted ? 0 : state === "listening"
    ? microphoneLevel ?? audioLevel
    : state === "speaking" ? agentAudioLevel ?? audioLevel : 0;
  const level = Number.isFinite(rawLevel) ? Math.min(1, Math.max(0, rawLevel)) : 0;
  const latestLevels = useRef({ microphone: 0, speaker: 0 });
  useEffect(() => {
    // The live path bypasses React state. Existing scalar props still work
    // for standalone uses of CallVisualizer.
    if (!levelSinkRef) {
      target.current.level = level;
      wake.current();
      return;
    }
    function update(microphone: number, speaker: number) {
      latestLevels.current = { microphone, speaker };
      const raw = muted ? 0 : state === "listening" ? microphone : state === "speaking" ? speaker : 0;
      const next = Number.isFinite(raw) ? Math.round(Math.max(0, Math.min(1, raw)) * 40) / 40 : 0;
      if (next === target.current.level) return;
      target.current.level = next;
      wake.current();
    }
    levelSinkRef.current = update;
    update(latestLevels.current.microphone, latestLevels.current.speaker);
    return () => { if (levelSinkRef.current === update) levelSinkRef.current = null; };
  }, [level, levelSinkRef, state, muted]);

  function hover(event: ReactPointerEvent<HTMLDivElement>) {
    if (reduced.current || !event.isPrimary) return;
    const origin = drag.current;
    if (origin) {
      if (origin.id !== event.pointerId) return;
      target.current.x = origin.limit * Math.tanh((event.clientX - origin.x) / 66);
      target.current.y = origin.limit * Math.tanh((event.clientY - origin.y) / 66);
    } else if (event.pointerType === "mouse") {
      const box = bounds.current ?? event.currentTarget.getBoundingClientRect();
      target.current.x = 12 * Math.max(-1, Math.min(1, (event.clientX - box.left - box.width / 2) / (box.width / 2)));
      target.current.y = 12 * Math.max(-1, Math.min(1, (event.clientY - box.top - box.height / 2) / (box.height / 2)));
    }
    wake.current();
  }
  function beginDrag(event: ReactPointerEvent<HTMLDivElement>) {
    if (reduced.current || !event.isPrimary || event.button !== 0 || drag.current) return;
    const node = event.currentTarget;
    drag.current = { id: event.pointerId, x: event.clientX, y: event.clientY, limit: Math.min(48, node.clientWidth * .14) };
    node.setPointerCapture(event.pointerId);
    node.dataset.dragging = "true";
    target.current.x = target.current.y = 0;
    target.current.press = 1;
    wake.current();
  }
  function resetHover() {
    if (drag.current) return;
    bounds.current = null;
    target.current.x = target.current.y = target.current.press = 0;
    wake.current();
  }
  function finishDrag(event: ReactPointerEvent<HTMLDivElement>) {
    if (drag.current?.id !== event.pointerId) return;
    drag.current = null;
    delete event.currentTarget.dataset.dragging;
    resetHover();
    if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId);
  }

  return (
    <div
      ref={surface}
      className="voice"
      data-state={state}
      data-muted={muted}
      onPointerEnter={(event) => { bounds.current = event.currentTarget.getBoundingClientRect(); }}
      onPointerLeave={resetHover}
      onPointerDown={beginDrag}
      onPointerMove={hover}
      onPointerUp={finishDrag}
      onPointerCancel={finishDrag}
      onLostPointerCapture={finishDrag}
      role="img"
      aria-label={`Aangan voice, ${callStateLabels[state].toLowerCase()}`}
    >
      <span className="voice__halo" aria-hidden="true" />
      <span className="voice__pulse" aria-hidden="true" />
      <div ref={elastic} className="voice__elastic" aria-hidden="true">
        <span className="voice__sphere">
          <span className="voice__fluid voice__fluid--one" />
          <span className="voice__fluid voice__fluid--two" />
          <span className="voice__fluid voice__fluid--three" />
          <span className="voice__shade" />
          <span className="voice__rim" />
        </span>
      </div>
    </div>
  );
}

// Local phone cues follow the connection and disconnection events.
function useCallSounds() {
  const audio = useRef<AudioContext | null>(null);
  const active = useRef<OscillatorNode[]>([]);
  const cancelCue = useRef<(() => void) | null>(null);

  function stop() {
    cancelCue.current?.();
    for (const tone of active.current) {
      try { tone.stop(); } catch { /* already ended */ }
    }
    active.current = [];
  }

  function play(kind: "start" | "end"): Promise<void> {
    stop();
    let ctx: AudioContext;
    try {
      if (!audio.current || audio.current.state === "closed") {
        audio.current = new AudioContext();
      }
      ctx = audio.current;
    } catch {
      return Promise.resolve();
    }
    return new Promise<void>((resolve) => {
      let finished = false;
      let guard = 0;
      const finish = () => {
        if (finished) return;
        finished = true;
        window.clearTimeout(deadline);
        window.clearTimeout(guard);
        if (cancelCue.current === finish) cancelCue.current = null;
        resolve();
      };
      // A sound failure must never block starting a real call.
      const deadline = window.setTimeout(() => {
        if (cancelCue.current === finish) stop();
      }, 240);
      cancelCue.current = finish;
      const schedule = () => {
        if (finished || ctx.state !== "running") { finish(); return; }
        try {
          const tone = ctx.createOscillator();
          const gain = ctx.createGain();
          const at = ctx.currentTime + 0.006;
          const duration = kind === "start" ? 0.105 : 0.16;
          tone.type = "sine";
          tone.frequency.setValueAtTime(kind === "start" ? 580 : 660, at);
          tone.frequency.exponentialRampToValueAtTime(
            kind === "start" ? 880 : 350, at + duration * 0.8,
          );
          gain.gain.setValueAtTime(0.0001, at);
          gain.gain.exponentialRampToValueAtTime(0.12, at + 0.012);
          gain.gain.exponentialRampToValueAtTime(0.0001, at + duration);
          tone.connect(gain).connect(ctx.destination);
          active.current.push(tone);
          tone.onended = () => {
            tone.disconnect();
            gain.disconnect();
            active.current = active.current.filter((item) => item !== tone);
            if (!finished) {
              // Small acoustic tail before opening a microphone in speaker mode.
              guard = window.setTimeout(finish, kind === "start" ? 45 : 0);
            }
          };
          tone.start(at);
          tone.stop(at + duration);
        } catch { stop(); }
      };
      // Resume synchronously from the start-button gesture when required.
      if (ctx.state === "running") schedule();
      else void ctx.resume().then(schedule, finish);
    });
  }

  useEffect(() => () => {
    stop();
    const ctx = audio.current;
    audio.current = null;
    if (ctx && ctx.state !== "closed") void ctx.close().catch(() => {});
  }, []);

  return {
    prepare: () => {
      try {
        if (!audio.current || audio.current.state === "closed") audio.current = new AudioContext();
        if (audio.current.state === "suspended") void audio.current.resume().catch(() => {});
      } catch { /* Calls can proceed without sound. */ }
    },
    playStart: () => play("start"),
    playEnd: () => { void play("end"); },
    stop,
  };
}

export function CallTimer({
  connectedAt,
  endedAt = null,
}: {
  connectedAt: number | null;
  endedAt?: number | null;
}) {
  const [now, setNow] = useState<number | null>(null);

  useEffect(() => {
    if (connectedAt === null || endedAt !== null) return;

    const timer = window.setInterval(() => setNow(Date.now()), 500);
    return () => window.clearInterval(timer);
  }, [connectedAt, endedAt]);

  const endTime = endedAt ?? now ?? connectedAt ?? 0;
  const elapsed =
    connectedAt === null
      ? 0
      : Math.max(0, Math.floor((endTime - connectedAt) / 1000));

  const hours = Math.floor(elapsed / 3600);
  const minutes = Math.floor((elapsed % 3600) / 60);
  const seconds = elapsed % 60;
  const time = [minutes, seconds]
    .map((part) => String(part).padStart(2, "0"))
    .join(":");

  return (
    <time
      className="text-xs font-medium tracking-wide text-ink-muted tabular-nums"
      role="timer"
      aria-label={`Call duration ${time}`}
    >
      {hours > 0 ? `${String(hours).padStart(2, "0")}:` : ""}
      {time}
    </time>
  );
}

const BASE_CIRCLE =
  "loan-experience__control flex h-12 w-12 items-center justify-center rounded-full text-ink transition-colors duration-150 active:scale-95 disabled:opacity-50 disabled:pointer-events-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-canvas";

const IDLE_CIRCLE =
  "bg-ink/5 hover:bg-ink/10 dark:bg-white/10 dark:hover:bg-white/15";

const MUTED_CIRCLE =
  "bg-accent/15 text-accent hover:bg-accent/25 dark:bg-accent/20 dark:hover:bg-accent/30";

export function CallControls({
  state,
  microphoneMuted = false,
  startDescriptionId,
  onStartCall,
  onToggleMicrophone,
  onEndCall,
}: {
  state: LoanCallState;
  microphoneMuted?: boolean;
  speakerMuted?: boolean;
  startDescriptionId?: string;
  onStartCall?: () => void;
  onToggleMicrophone?: () => void;
  onToggleSpeaker?: () => void;
  onEndCall?: () => void;
}) {
  const connected = connectedStates.includes(state);
  const startLabel =
    state === "ended" || state === "disconnected" ? "Call again" : "Start call";

  if (state === "idle" || state === "ended" || state === "disconnected") {
    return (
      <div
        className="loan-call-control-group flex justify-center"
        role="group"
        aria-label="Call controls"
      >
        <AnimateIcon animateOnHover animateOnTap asChild>
          <button
            type="button"
            onClick={onStartCall}
            disabled={!onStartCall}
            aria-label={startLabel}
            aria-describedby={startDescriptionId}
            className={START_CALL_CLASS}
          >
            <PhoneCall aria-hidden="true" size={20} />
            <span>{startLabel}</span>
          </button>
        </AnimateIcon>
      </div>
    );
  }

  if (state === "connecting") {
    if (!onEndCall) return null;
    return (
      <div
        className="loan-call-control-group flex justify-center"
        role="group"
        aria-label="Call controls"
      >
        <div className="flex flex-col items-center gap-2">
          <AnimateIcon animateOnHover animateOnTap asChild>
            <button
              type="button"
              onClick={onEndCall}
              aria-label="Cancel connection"
              className={`${BASE_CIRCLE} ${IDLE_CIRCLE}`}
            >
              <PhoneOff aria-hidden="true" size={18} />
            </button>
          </AnimateIcon>
          <span className="text-[11px] text-ink-muted">Cancel</span>
        </div>
      </div>
    );
  }

  if (!connected) return null;

  return (
    <div
      className="loan-call-control-group loan-call-control-dock"
      role="group"
      aria-label="Call controls"
    >
      <div className="loan-experience__control-item flex flex-col items-center gap-2">
        <AnimateIcon animateOnHover animateOnTap asChild>
          <button
            type="button"
            aria-label={
              microphoneMuted ? "Unmute microphone" : "Mute microphone"
            }
            aria-pressed={microphoneMuted}
            disabled={!onToggleMicrophone}
            onClick={onToggleMicrophone}
            className={`${BASE_CIRCLE} ${microphoneMuted ? MUTED_CIRCLE : IDLE_CIRCLE}`}
          >
            {microphoneMuted ? (
              <MicOff aria-hidden="true" size={18} />
            ) : (
              <Mic aria-hidden="true" size={18} />
            )}
          </button>
        </AnimateIcon>
        <span className="text-[11px] text-ink-muted">
          {microphoneMuted ? "Unmute" : "Mute"}
        </span>
      </div>

      <div className="loan-experience__control-item flex flex-col items-center gap-2">
        <AnimateIcon animateOnHover animateOnTap asChild>
          <button
            type="button"
            aria-label="End call"
            disabled={!onEndCall}
            onClick={onEndCall}
            className="loan-experience__end flex h-14 w-14 items-center justify-center rounded-full bg-accent text-white shadow-[0_8px_24px_-12px_rgba(237,67,43,0.65)] transition-colors duration-150 hover:bg-accent-hover active:scale-95 disabled:opacity-50 disabled:pointer-events-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-canvas"
          >
            <PhoneOff aria-hidden="true" size={22} />
          </button>
        </AnimateIcon>
        <span className="text-[11px] text-ink-muted">End call</span>
      </div>
    </div>
  );
}

function PhoneCallOption({ phone, visible }: { phone: LoanDemoPhone | null; visible: boolean }) {
  const [copyState, setCopyState] = useState<"idle" | "copied" | "failed">("idle");

  useEffect(() => {
    if (copyState === "idle") return;
    const timeout = window.setTimeout(() => setCopyState("idle"), 2400);
    return () => window.clearTimeout(timeout);
  }, [copyState]);

  async function copyNumber() {
    if (!phone) return;
    try {
      await navigator.clipboard.writeText(phone.href.slice(4));
      setCopyState("copied");
    } catch {
      setCopyState("failed");
    }
  }

  return (
    <div className="loan-phone-disclosure" data-visible={visible} inert={!visible} aria-hidden={!visible}>
      <div className="loan-phone-disclosure__clip">
        <section className="loan-phone-option" aria-labelledby="loan-phone-title">
          <div className="loan-phone-option__number">
            <h2 id="loan-phone-title">Prefer a real phone call?</h2>
            <span>{phone?.display ?? "Phone calling is currently unavailable."}</span>
          </div>
          {phone && <div className="loan-phone-option__actions">
            <a href={phone.href} className="loan-phone-option__dial">
              <Phone size={15} aria-hidden="true" /> Call
            </a>
            <button
              type="button"
              onClick={() => void copyNumber()}
              aria-label="Copy phone number"
              title="Copy phone number"
            >
              {copyState === "copied" ? <Check size={16} aria-hidden="true" /> : <Copy size={16} aria-hidden="true" />}
            </button>
            <span className="sr-only" role="status">
              {copyState === "copied" ? "Phone number copied." : copyState === "failed" ? "Could not copy the phone number. You can select the number to copy it." : ""}
            </span>
          </div>}
        </section>
      </div>
    </div>
  );
}

type LoanAgentDemoProps = {
  phone: LoanDemoPhone | null;
  apiBase: string;
  authEnabled: boolean;
  showDiagnostics?: boolean;
};

type LoanAgentAuth = {
  isSignedIn: boolean | undefined;
  getToken?: ReturnType<typeof useAuth>["getToken"];
};

const START_CALL_CLASS =
  "loan-experience__start inline-flex h-12 items-center justify-center gap-2 rounded-full bg-call-ready px-6 text-sm font-medium text-white shadow-[0_8px_24px_-12px_rgba(38,115,79,0.5)] transition-colors duration-150 hover:bg-call-ready-hover active:scale-[0.98] disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-call-ready focus-visible:ring-offset-2 focus-visible:ring-offset-canvas";

const initialDiagnostics = {
  speechStarts: 0,
  userSpeaking: false,
  completedTurns: 0,
  latestLatency: null as number | null,
  totalLatency: 0,
  latencySamples: 0,
  errorCode: null as string | null,
  endReason: null as string | null,
  clearLatency: null as number | null,
  inferenceTokens: null as number | null,
  sessionId: null as string | null,
};

const recordingLabels: Record<Exclude<RecordingStatus, "recording">, string> = {
  saving: "Saving recording…",
  saved: "Recording saved",
  partial: "Partial recording saved",
  failed: "Recording could not be saved",
  unavailable: "Recording unavailable",
};

function measuredNumber(value: unknown) {
  return typeof value === "number" && Number.isFinite(value) && value >= 0
    ? value
    : null;
}

function diagnosticCode(value: unknown) {
  return typeof value === "string" && /^[a-z0-9_]{1,64}$/.test(value)
    ? value
    : "unknown";
}

function publicCallError(code: unknown) {
  switch (code) {
    case "unauthenticated":
    case "auth_refresh_failed":
      return "Your sign-in expired. Sign in again to start a call.";
    case "microphone_denied":
    case "microphone_unavailable":
    case "microphone_device_unavailable":
    case "microphone_lost":
      return "We can't access your microphone.";
    case "startup_timeout":
      return "The call took too long to connect. Try starting a new call.";
    case "capture_backpressure":
    case "playback_backpressure":
    case "audio_processor_error":
      return "Browser audio stopped keeping up. Close other audio-heavy tabs and try again.";
    case "browser_offline":
      return "Your internet connection was lost.";
    case "upload_backpressure":
      return "Your connection is unstable.";
    case "audio_rate_limit":
      return "Microphone audio arrived too quickly. Close heavy tabs and try again.";
    case "provider_usage_limit":
      return "The voice service reached its usage limit.";
    case "audio_unavailable":
      return "Asha’s audio could not play. Try starting a new call.";
    case "provider_disconnected":
      return "The voice service disconnected. Please try again.";
    case "provider_timeout":
      return "The voice service did not respond in time. Please try again.";
    case "provider_error":
    case "provider_response_failed":
    case "provider_protocol":
    case "provider_unavailable":
      return "The voice service was interrupted. Try starting a new call.";
    case "demo_busy":
      return "Asha is on another call. Try again shortly.";
    case "demo_rate_limit":
      return "Too many calls. Try again in a minute.";
    case "session_timeout":
      return "The call reached its time limit. You can start a new call.";
    default:
      return "The voice connection failed. Try starting a new call.";
  }
}

export function LoanAgentDemo(props: LoanAgentDemoProps) {
  if (!props.authEnabled) {
    return <LoanAgentDemoContent {...props} isSignedIn={false} />;
  }

  return <ClerkLoanAgentDemo {...props} />;
}

function ClerkLoanAgentDemo(props: LoanAgentDemoProps) {
  const { isLoaded, isSignedIn, getToken, userId, orgId } = useAuth();
  return <LoanAgentDemoContent key={JSON.stringify([userId, orgId])} {...props} isSignedIn={isLoaded ? isSignedIn : undefined} getToken={getToken} />;
}

function LoanAgentDemoContent({
  phone,
  apiBase,
  showDiagnostics: diagnosticsRequested = false,
  isSignedIn,
  getToken,
}: LoanAgentDemoProps & LoanAgentAuth) {
  const showDiagnostics =
    diagnosticsRequested && process.env.NODE_ENV === "development";
  const signInDialog = useRef<HTMLDialogElement>(null);
  const connection = useRef<VoiceConnection | null>(null);
  const callSounds = useCallSounds();
  const pendingStart = useRef<symbol | null>(null);
  const recordingAttempt = useRef<symbol | null>(null);
  const [finishedConversation, setFinishedConversation] = useState<string | null>(null);
  const [savedConversation, setSavedConversation] = useState<{ id: string; recording: string } | null>(null);
  const [saveUnconfirmed, setSaveUnconfirmed] = useState(false);
  const [recordingStatus, setRecordingStatus] = useState<RecordingStatus | null>(null);
  const [showRecordingNotice, setShowRecordingNotice] = useState(false);
  const orbLevelSink = useRef<((microphone: number, speaker: number) => void) | null>(null);
  const [callState, setCallState] = useState<LoanCallState>("idle");
  const [connectionQuality, setConnectionQuality] =
    useState<VoiceConnectionQuality>("checking");
  const [startedAt, setStartedAt] = useState<number | null>(null);
  const [connectedAt, setConnectedAt] = useState<number | null>(null);
  const [endedAt, setEndedAt] = useState<number | null>(null);
  const [demoTimeNotice, setDemoTimeNotice] = useState<string | null>(null);
  const [callNotice, setCallNotice] = useState<string | null>(null);
  const [callError, setCallError] = useState<string | null>(null);
  const [microphoneMuted, setMicrophoneMuted] = useState(false);
  const [microphoneLevel, setMicrophoneLevel] = useState(0);
  const [agentAudioLevel, setAgentAudioLevel] = useState(0);
  const [diagnostics, setDiagnostics] = useState(initialDiagnostics);
  const [audioDiagnostics, setAudioDiagnostics] =
    useState<BrowserAudioDiagnostics | null>(null);
  const [silentInput, setSilentInput] = useState(false);
  const muted = callState === "speaking" ? false : microphoneMuted;
  const connected = connectedStates.includes(callState);
  const inCall =
    connected || callState === "connecting" || callState === "ending";
  const recordingDisclosureId = isSignedIn && !inCall
    ? "loan-recording-disclosure"
    : undefined;
  const statusLabel =
    callState === "listening" && microphoneMuted
      ? "Microphone muted"
      : callStateLabels[callState];
  useEffect(
    () => () => {
      pendingStart.current = null;
      recordingAttempt.current = null;
      const session = connection.current;
      connection.current = null;
      session?.dispose();
    },
    [],
  );
  useEffect(() => {
    if (!showRecordingNotice) return;
    const timer = setTimeout(() => setShowRecordingNotice(false), 3_000);
    return () => clearTimeout(timer);
  }, [showRecordingNotice]);

  const refreshSaveToken = useEffectEvent(() => getToken?.());
  useEffect(() => {
    if (!finishedConversation) return;
    const id = finishedConversation;
    const request = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    const stopAt = Date.now() + 45_000;
    async function check() {
      try {
        const token = await refreshSaveToken();
        if (request.signal.aborted) return;
        if (!token) {
          setSaveUnconfirmed(true);
          return;
        }
        const response = await fetch(
          `${apiBase.replace(/\/+$/, "")}/api/v1/conversations/${encodeURIComponent(id)}/save-state`,
          { headers: { Authorization: `Bearer ${token}` }, cache: "no-store", signal: AbortSignal.any([request.signal, AbortSignal.timeout(5_000)]) },
        );
        if (request.signal.aborted) return;
        if (response.ok) {
          const result = await response.json() as { ended_at: string | null; recording_status: string };
          if (request.signal.aborted) return;
          if (result.ended_at) {
            setSavedConversation({ id, recording: result.recording_status });
            if (result.recording_status !== "pending") return;
          }
        } else if (response.status === 401 || response.status === 403) {
          setSaveUnconfirmed(true);
          return;
        }
      } catch {
        if (request.signal.aborted) return;
      }
      if (Date.now() < stopAt) timer = setTimeout(() => void check(), 1_500);
      else setSaveUnconfirmed(true);
    }
    void check();
    return () => { request.abort(); clearTimeout(timer); };
  }, [apiBase, finishedConversation]);

  async function startCall() {
    if (isSignedIn === undefined || connection.current || pendingStart.current) return;
    if (!isSignedIn || !getToken) {
      signInDialog.current?.showModal();
      return;
    }
    const attempt = Symbol("call-start");
    pendingStart.current = attempt;
    recordingAttempt.current = attempt;
    const recordThisCall = isSignedIn === true;
    setFinishedConversation(null);
    setSavedConversation(null);
    setSaveUnconfirmed(false);
    setRecordingStatus(null);
    setShowRecordingNotice(false);
    setCallState("connecting");
    if (showDiagnostics) {
      setStartedAt(Date.now());
      setDiagnostics(initialDiagnostics);
      setAudioDiagnostics(null);
    }
    setConnectedAt(null);
    setEndedAt(null);
    setConnectionQuality("checking");
    setCallNotice(null);
    setDemoTimeNotice(null);
    setCallError(null);
    setMicrophoneMuted(false);
    orbLevelSink.current?.(0, 0);
    setMicrophoneLevel(0);
    setAgentAudioLevel(0);
    setSilentInput(false);

    callSounds.prepare();
    if (pendingStart.current !== attempt) return;
    pendingStart.current = null;

    let failed = false;
    let wasConnected = false;
    let waitingForReply = false;
    let lastLevelReport = -Infinity;
    let terminalNotice: string | null = null;
    let conversationId: string | null = null;
    const session = new VoiceConnection({
      recordingStatus: (status) => {
        if (recordingAttempt.current !== attempt) return;
        setRecordingStatus(status);
        setShowRecordingNotice(status === "recording");
      },
      status: (status) => {
        if (connection.current !== session) return;
        switch (status) {
          case "connecting":
          case "ending":
            setCallState(status);
            break;
          case "ready":
            wasConnected = true;
            void callSounds.playStart();
            setConnectedAt(Date.now());
            setCallState("listening");
            break;
          case "ended":
            connection.current = null;
            orbLevelSink.current?.(0, 0);
            if (wasConnected) callSounds.playEnd();
            else callSounds.stop();
            setEndedAt(Date.now());
            setDemoTimeNotice(null);
            setCallNotice(terminalNotice);
            setCallState(failed ? "disconnected" : "ended");
            if (conversationId) setFinishedConversation(conversationId);
            break;
        }
      },
      activity: (activity) => {
        if (connection.current === session) {
          if (activity === "speaking") callSounds.stop();
          setCallState(activity);
        }
      },
      connectionQuality: (quality) => {
        if (connection.current === session) setConnectionQuality(quality);
      },
      levels: (microphone, speaker) => {
        if (connection.current !== session) return;
        orbLevelSink.current?.(microphone, speaker);
        // Diagnostic meters don't need to rerender the page at audio rate.
        if (showDiagnostics && performance.now() - lastLevelReport >= 500) {
          lastLevelReport = performance.now();
          setMicrophoneLevel(microphone);
          setAgentAudioLevel(speaker);
        }
      },
      diagnostics: showDiagnostics
        ? (snapshot) => {
            if (connection.current === session) setAudioDiagnostics(snapshot);
          }
        : undefined,
      silentInput: (silent) => {
        if (connection.current === session) setSilentInput(silent);
      },
      event: (event) => {
        if (connection.current !== session) return;
        if (event.type === "ready" && typeof event.conversation_id === "string") {
          conversationId = event.conversation_id;
        }
        if (event.type === "output_started") {
          callSounds.stop();
          setCallNotice((notice) =>
            notice === "Taking a little longer than usual…" ? null : notice,
          );
        }
        if (event.type === "interrupted") setCallState("interrupted");
        if (event.type === "speech_started") {
          callSounds.stop();
          setCallState("listening");
          setCallNotice(null);
        }
        if (event.type === "notice" && event.code === "demo_time_remaining") {
          setDemoTimeNotice("About 1 minute left in this demo.");
        } else if (event.type === "notice" && event.code === "demo_ending") {
          setCallNotice(null);
          setDemoTimeNotice("The demo is ending.");
        } else if (event.type === "notice" && event.code === "closing_audio_unconfirmed") {
          terminalNotice = "The call ended before Asha’s goodbye could be confirmed.";
        } else if (event.type === "notice" && event.code === "reply_delayed") {
          setCallNotice("Taking a little longer than usual…");
        } else if (event.type === "notice") {
          setCallNotice(
            [
              "native_audio_unverified",
              "native_audio_interrupted",
              "native_response_busy",
            ].includes(String(event.code))
              ? "Asha’s audio could not play. You can ask her to continue."
              : event.code === "response_timed_out"
                ? "Asha did not respond in time. Please repeat your answer."
                : "Please repeat your answer.",
          );
        }
        if (event.type === "ended") {
          setCallNotice(null);
        }
        if (event.type === "ended" && event.reason === "timeout") {
          terminalNotice = "Your free demo session has ended.";
        }
        if (event.type === "ended" && event.reason === "limit") {
          terminalNotice =
            "The call reached its turn limit. You can start a new call.";
        }
        if (event.type === "ended" && event.reason === "usage_limit") {
          terminalNotice =
            "The call reached its voice usage limit. You can start a new call.";
        }
        if (event.type === "ended" && event.reason === "silence") {
          terminalNotice = "The call ended after a pause. You can call again.";
        }
        if (event.type === "error") {
          failed = true;
          setCallError(publicCallError(event.code));
        }
        if (event.type === "ended" && event.reason === "failure" && !failed) {
          failed = true;
          setCallError(publicCallError("audio_unavailable"));
        }
        if (
          event.type === "browser_ended" &&
          event.reason !== "cancelled_before_ready" &&
          !failed
        ) {
          failed = true;
          setCallError("The server did not confirm the end of the call.");
        }
        if (!showDiagnostics) return;
        switch (event.type) {
          case "speech_started":
            waitingForReply = false;
            setDiagnostics((current) => ({
              ...current,
              speechStarts: current.speechStarts + 1,
              userSpeaking: true,
            }));
            break;
          case "speech_stopped":
            waitingForReply = true;
            setDiagnostics((current) => ({ ...current, userSpeaking: false }));
            break;
          case "output_finished":
            if (!waitingForReply) break;
            waitingForReply = false;
            setDiagnostics((current) => ({
              ...current,
              completedTurns: current.completedTurns + 1,
            }));
            break;
          case "browser_metrics": {
            const latency = measuredNumber(
              event.speech_stop_received_to_render_ms,
            );
            const clearLatency = measuredNumber(event.playback_clear_ms);
            if (latency !== null || clearLatency !== null)
              setDiagnostics((current) => ({
                ...current,
                latestLatency: latency ?? current.latestLatency,
                totalLatency: current.totalLatency + (latency ?? 0),
                latencySamples:
                  current.latencySamples + Number(latency !== null),
                clearLatency: clearLatency ?? current.clearLatency,
              }));
            break;
          }
          case "ready":
            if (
              typeof event.session_id === "string" &&
              /^[a-z0-9-]{1,64}$/i.test(event.session_id)
            ) {
              const sessionId = event.session_id;
              setDiagnostics((current) => ({ ...current, sessionId }));
            }
            break;
          case "metrics": {
            const inferenceTokens = measuredNumber(
              event.session_inference_tokens ?? event.inference_tokens,
            );
            if (inferenceTokens !== null)
              setDiagnostics((current) => ({
                ...current,
                inferenceTokens,
              }));
            break;
          }
          case "notice":
          case "error":
            setDiagnostics((current) => ({
              ...current,
              errorCode: diagnosticCode(event.code),
            }));
            break;
          case "ended":
          case "browser_ended":
            setDiagnostics((current) => ({
              ...current,
              endReason: diagnosticCode(event.reason),
            }));
            break;
        }
      },
    });
    connection.current = session;
    const tokenProvider = (options: { skipCache: true }) => getToken(options);
    void session.start(
      apiBase,
      "/agents/demo/aangan",
      tokenProvider,
      undefined,
      { reportPlaybackDrain: true, recordingConsent: recordThisCall },
    );
  }

  function endCall() {
    if (pendingStart.current) {
      pendingStart.current = null;
      callSounds.stop();
      setEndedAt(Date.now());
      setCallState("ended");
      return;
    }
    connection.current?.end();
  }

  return (
    <div className="loan-experience flex min-h-dvh flex-col bg-canvas text-ink antialiased"
      data-call-state={callState}>
      <dialog ref={signInDialog} className="loan-sign-in-dialog" aria-labelledby="loan-sign-in-title" aria-describedby="loan-sign-in-description">
        <Image className="loan-sign-in-dialog__mascot" src="/artwork/characters/mascot-red-scarf.png" alt="" width={150} height={142} />
        <h2 id="loan-sign-in-title">Let&apos;s get you connected.</h2>
        <p id="loan-sign-in-description">Sign in to talk with Asha and access your saved conversations.</p>
        <div className="flex flex-wrap justify-center gap-2">
          <Link href="/sign-in?demo=1" className="btn">Sign in to continue</Link>
          <form method="dialog">
            <button className="btn btn--ghost">Not now</button>
          </form>
        </div>
      </dialog>
      <header className="loan-demo-header shrink-0">
        <div className="mx-auto flex min-h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Link
            href="/"
            aria-label="Baka-chan home"
            className="inline-flex items-center transition-opacity hover:opacity-80"
          >
            <Brand />
          </Link>

          <div className="flex items-center gap-1.5 sm:gap-2">
            <AnimateIcon animateOnHover animateOnTap asChild>
              <a
                href="https://github.com/StarDust130/baka-chan"
                target="_blank"
                rel="noreferrer"
                aria-label="Baka-chan on GitHub (opens in a new tab)"
                title="Baka-chan on GitHub"
                className="inline-flex h-9 w-9 items-center justify-center rounded-full text-ink/70 transition-colors hover:bg-ink/5 hover:text-ink dark:text-ink/60 dark:hover:bg-white/10 dark:hover:text-ink"
              >
                <GitHubIcon />
              </a>
            </AnimateIcon>

            <ThemeToggle />

            <Link
              href="/sign-up"
              className="ml-1 inline-flex h-9 items-center gap-1.5 rounded-full border border-ink/10 px-3.5 text-[13px] font-medium text-ink transition-colors hover:border-ink/20 hover:bg-ink/5 dark:border-white/10 dark:hover:border-white/20 dark:hover:bg-white/5"
            >
              Start building

            </Link>
          </div>
        </div>
      </header>

      <main
        id="main"
        className="loan-demo-main"
      >
        <section className="loan-call-panel" aria-labelledby="loan-call-title">
          <div className="loan-call-heading">
            <div className="loan-experience__eyebrow">
              <span aria-hidden="true" /> Aangan Loan Assistant
            </div>
            <h1 id="loan-call-title">Asha<span aria-hidden="true">.</span></h1>
            <p className="loan-experience__subtitle">Your AI loan advisor</p>
            {callState !== "idle" && (
              <div className="loan-call-status" data-state={callState}>
                <span
                  className="loan-experience__call-dot"
                  data-connected={connected}
                  aria-hidden="true"
                />
                <span role="status">
                  {connected
                    ? "On call"
                    : callState === "connecting"
                      ? "Connecting…"
                      : callState === "ending"
                        ? "Ending call…"
                        : callState === "disconnected"
                          ? "Call failed"
                          : "Call ended"}
                </span>
                {connectedAt !== null && (
                  <>
                    <span className="loan-call-status-divider" aria-hidden="true" />
                    <CallTimer connectedAt={connectedAt} endedAt={endedAt} />
                  </>
                )}
                {connected && (
                  <span
                    className="loan-connection-signal"
                    data-quality={connectionQuality}
                    title={connectionQualityLabels[connectionQuality]}
                    role="status"
                  >
                    <span className="sr-only">
                      {connectionQualityLabels[connectionQuality]}
                    </span>
                    <span aria-hidden="true" />
                    <span aria-hidden="true" />
                    <span aria-hidden="true" />
                  </span>
                )}
                {recordingStatus === "recording" && (
                  <span className="loan-recording-indicator">
                    <span className="loan-recording-dot" aria-hidden="true" />
                    Recording
                  </span>
                )}
              </div>
            )}
          </div>

          <div className="loan-call-stage">
            <CallVisualizer
              state={callState}
              levelSink={orbLevelSink}
              muted={muted}
            />
          </div>

          <div className="loan-call-actions">
            {callError ||
            callNotice ||
            demoTimeNotice ||
            (inCall && silentInput) ? (
              <p
                role={callError ? "alert" : "status"}
                className="loan-call-notice"
              >
                {callError ||
                  callNotice ||
                  demoTimeNotice ||
                  "Your microphone is sending silence. Check your browser or system microphone settings."}
              </p>
            ) : null}

            <CallControls
              state={callState}
              microphoneMuted={microphoneMuted}
              startDescriptionId={recordingDisclosureId}
              onStartCall={isSignedIn === undefined ? undefined : startCall}
              onToggleMicrophone={() => {
                connection.current?.setMuted(!microphoneMuted);
                setMicrophoneMuted(!microphoneMuted);
              }}
              onEndCall={endCall}
            />
            {recordingStatus && recordingStatus !== "recording" && (
              <p className="text-xs text-ink-muted" role="status">
                {recordingLabels[recordingStatus]}
              </p>
            )}
            {recordingDisclosureId && (
              <p id={recordingDisclosureId} className="loan-recording-disclosure">
                By starting a call, you agree to audio recording when available and to saving the transcript.
                {" "}<Link href="/privacy">Privacy policy</Link>
              </p>
            )}
          </div>
          <PhoneCallOption phone={phone} visible={!inCall} />

          {finishedConversation && (
            <aside className="loan-saved-note" aria-label="Call history">
              <div role="status">
                <strong>{savedConversation ? "Your conversation is saved" : saveUnconfirmed ? "Conversation save could not be confirmed" : "Saving your conversation…"}</strong>
                {savedConversation && <p>{savedConversation.recording === "available" || savedConversation.recording === "partial"
                  ? "Review your transcript, listen to your recording and explore call insights."
                  : savedConversation.recording === "pending"
                    ? saveUnconfirmed ? "Recording upload could not be confirmed." : "Your recording is still processing."
                    : "Review your available transcript in call logs. No recording is available."}</p>}
              </div>
              <div className="loan-saved-note__actions">
                {savedConversation && <>
                  <Link href={`/dashboard/conversations?conversation=${encodeURIComponent(savedConversation.id)}`}>View call logs</Link>
                  <Link href={`/dashboard/analytics?conversation=${encodeURIComponent(savedConversation.id)}`}>View analytics</Link>
                </>}
                <button type="button" onClick={() => { setFinishedConversation(null); setSavedConversation(null); }}>Dismiss</button>
              </div>
            </aside>
          )}

          {showRecordingNotice && (
            <div className="loan-recording-toast" role="status">
              <span className="loan-recording-dot" aria-hidden="true" />
              This call is being recorded. Audio and transcripts will be saved securely.
            </div>
          )}

          {showDiagnostics && (
            <details className="loan-experience__diagnostics mt-5 w-full max-w-75 border-t border-ink/10 pt-3 text-left text-xs text-ink-muted">
              <summary className="cursor-pointer text-center">
                Session diagnostics
              </summary>
              <dl className="mt-3 grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-2">
                <dt>Connection</dt>
                <dd>{statusLabel}</dd>
                <dt>Microphone input</dt>
                <dd>
                  <meter
                    aria-label="Microphone input level"
                    min={0}
                    max={1}
                    value={inCall && !microphoneMuted ? microphoneLevel : 0}
                  />
                </dd>
                <dt>Agent audio</dt>
                <dd>
                  <meter
                    aria-label="Agent audio level"
                    min={0}
                    max={1}
                    value={inCall ? agentAudioLevel : 0}
                  />
                </dd>
                <dt>User speech detections</dt>
                <dd>
                  {diagnostics.speechStarts}
                  {inCall && diagnostics.userSpeaking ? " · speaking" : ""}
                </dd>
                <dt>Completed turns</dt>
                <dd>{diagnostics.completedTurns}</dd>
                <dt>Latest response latency</dt>
                <dd>
                  {diagnostics.latestLatency === null
                    ? "—"
                    : `${diagnostics.latestLatency} ms`}
                </dd>
                <dt>Average response latency</dt>
                <dd>
                  {diagnostics.latencySamples
                    ? `${Math.round(diagnostics.totalLatency / diagnostics.latencySamples)} ms`
                    : "—"}
                </dd>
                <dt>Session duration</dt>
                <dd>
                  <CallTimer connectedAt={startedAt} endedAt={endedAt} />
                </dd>
                {audioDiagnostics && (
                  <>
                    <dt>WebSocket</dt>
                    <dd>{audioDiagnostics.socketState}</dd>
                    <dt>Microphone permission</dt>
                    <dd>{audioDiagnostics.microphonePermission}</dd>
                    <dt>Input device</dt>
                    <dd className="max-w-44 break-words text-right">
                      {audioDiagnostics.microphoneDevice || "—"}
                    </dd>
                    <dt>Audio context</dt>
                    <dd>
                      {audioDiagnostics.audioContext ?? "—"} ·{" "}
                      {audioDiagnostics.contextSampleRate ?? "—"} Hz
                    </dd>
                    <dt>Input wire format</dt>
                    <dd>16 kHz mono PCM16 LE</dd>
                    <dt>Microphone RMS / peak</dt>
                    <dd>
                      {audioDiagnostics.microphoneRms.toFixed(4)} /{" "}
                      {audioDiagnostics.microphonePeak.toFixed(4)}
                    </dd>
                    <dt>Captured</dt>
                    <dd>
                      {audioDiagnostics.capturedFrames} frames /{" "}
                      {audioDiagnostics.capturedBytes} B
                    </dd>
                    <dt>Transmitted</dt>
                    <dd>
                      {audioDiagnostics.sentFrames} frames /{" "}
                      {audioDiagnostics.sentBytes} B
                    </dd>
                    <dt>Received</dt>
                    <dd>
                      {audioDiagnostics.receivedFrames} frames /{" "}
                      {audioDiagnostics.receivedBytes} B
                    </dd>
                    <dt>Fully rendered</dt>
                    <dd>
                      {audioDiagnostics.renderedFrames} frames /{" "}
                      {audioDiagnostics.renderedBytes} B
                    </dd>
                    <dt>Playback queue</dt>
                    <dd>
                      Up to {audioDiagnostics.queuedMs} ms
                    </dd>
                    <dt>Latest audio chunk</dt>
                    <dd>
                      {audioDiagnostics.lastChunkDurationMs ?? "—"} ms audio /{" "}
                      {audioDiagnostics.lastChunkIntervalMs ?? "—"} ms since
                      previous
                    </dd>
                    <dt>Playback underruns</dt>
                    <dd>
                      {audioDiagnostics.underruns} /{" "}
                      {audioDiagnostics.underrunMs} ms total
                    </dd>
                  </>
                )}
                <dt>Latest playback clear</dt>
                <dd>
                  {diagnostics.clearLatency === null
                    ? "—"
                    : `${diagnostics.clearLatency} ms`}
                </dd>
                <dt>Inference tokens</dt>
                <dd>{diagnostics.inferenceTokens ?? "—"}</dd>
                <dt>Reported cost</dt>
                <dd>Unavailable</dd>
                {diagnostics.sessionId && (
                  <>
                    <dt>Session ID</dt>
                    <dd className="max-w-44 break-all text-right">
                      {diagnostics.sessionId}
                    </dd>
                  </>
                )}
                {diagnostics.errorCode && (
                  <>
                    <dt>Latest error or notice</dt>
                    <dd className="break-all">{diagnostics.errorCode}</dd>
                  </>
                )}
                {diagnostics.endReason && (
                  <>
                    <dt>End reason</dt>
                    <dd className="break-all">{diagnostics.endReason}</dd>
                  </>
                )}
              </dl>
              <p className="mt-3">
                Latency measures time from the browser receiving the speech-end
                event to its first response audio render.
              </p>
            </details>
          )}
        </section>
      </main>

      <footer className="loan-demo-footer shrink-0 pt-4 pb-[max(1rem,env(safe-area-inset-bottom))]">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-1.5 px-4 text-[11px] text-ink-muted sm:flex-row sm:px-6">
          <span>Voice demo · Use sample information only</span>
          <Link
            href="/"
            className="inline-flex items-center gap-1 transition-colors hover:text-ink"
          >
            Powered by <strong className="font-semibold">Baka-chan</strong>
          </Link>
        </div>
      </footer>
    </div>
  );
}
