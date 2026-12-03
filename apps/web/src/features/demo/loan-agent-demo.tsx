"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type RefObject } from "react";
import {
  ArrowUpRight,
  Mic,
  MicOff,
  Phone,
  PhoneOff,
  Volume2,
  VolumeX,
} from "lucide-react";
import { AnimateIcon } from "@animate-ui/react/icons";
import {
  VoiceConnection,
  type BrowserAudioDiagnostics,
  type VoiceConnectionQuality,
} from "../../app/voice-connection";
import { AudioLines } from "../../components/animate-ui/icons/hugeicons/audio-lines";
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
  speaking: "Aangan is speaking",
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

function useSmoothLevel(ref: RefObject<HTMLDivElement | null>, target: number) {
  const valueRef = useRef(0);

  useEffect(() => {
    const node = ref.current;
    if (!node) return;

    const updateVariables = (level: number) => {
      node.style.setProperty("--level", level.toFixed(3));
      node.style.setProperty("--sphere-scale", (1 + level * 0.05).toFixed(3));
      node.style.setProperty("--halo-scale", (0.9 + level * 0.2).toFixed(3));
    };

    const prefersReducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    if (prefersReducedMotion || Math.abs(valueRef.current - target) < 0.002) {
      valueRef.current = target;
      updateVariables(target);
      return;
    }

    let frame = 0;
    const animateLevel = () => {
      const difference = target - valueRef.current;
      const next =
        Math.abs(difference) < 0.002
          ? target
          : valueRef.current + difference * 0.16;
      valueRef.current = next;
      updateVariables(next);

      if (next !== target) frame = window.requestAnimationFrame(animateLevel);
    };

    frame = window.requestAnimationFrame(animateLevel);
    return () => window.cancelAnimationFrame(frame);
  }, [ref, target]);
}

export function CallVisualizer({
  state,
  audioLevel = 0,
  microphoneLevel,
  agentAudioLevel,
  muted = false,
}: {
  state: LoanCallState;
  audioLevel?: number;
  microphoneLevel?: number;
  agentAudioLevel?: number;
  muted?: boolean;
}) {
  const sphereRef = useRef<HTMLDivElement>(null);
  const normalizeLevel = (value: number) =>
    Number.isFinite(value) ? Math.min(1, Math.max(0, value)) : 0;

  const level = muted
    ? 0
    : state === "listening"
      ? normalizeLevel(microphoneLevel ?? audioLevel)
      : state === "speaking"
        ? normalizeLevel(agentAudioLevel ?? audioLevel)
        : 0;

  useSmoothLevel(sphereRef, level);

  return (
    <div
      ref={sphereRef}
      className="voice"
      data-state={state}
      data-muted={muted}
      role="img"
      aria-label={`Aangan voice, ${callStateLabels[state].toLowerCase()}`}
    >
      <span className="voice__halo" aria-hidden="true" />
      <span className="voice__pulse" aria-hidden="true" />
      <span className="voice__sphere" aria-hidden="true">
        <span className="voice__fluid voice__fluid--one" />
        <span className="voice__fluid voice__fluid--two" />
        <span className="voice__fluid voice__fluid--three" />
        <span className="voice__fluid voice__fluid--shadow" />
        <span className="voice__shade" />
        <span className="voice__grain" />
        <span className="voice__dither" />
        <span className="voice__rim" />
      </span>
    </div>
  );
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
  "flex h-12 w-12 items-center justify-center rounded-full text-ink transition-colors duration-150 active:scale-95 disabled:opacity-50 disabled:pointer-events-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-canvas";

const IDLE_CIRCLE =
  "bg-ink/5 hover:bg-ink/10 dark:bg-white/10 dark:hover:bg-white/15";

const MUTED_CIRCLE =
  "bg-accent/15 text-accent hover:bg-accent/25 dark:bg-accent/20 dark:hover:bg-accent/30";

export function CallControls({
  state,
  microphoneMuted = false,
  speakerMuted = false,
  onStartCall,
  onToggleMicrophone,
  onToggleSpeaker,
  onEndCall,
}: {
  state: LoanCallState;
  microphoneMuted?: boolean;
  speakerMuted?: boolean;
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
            className={START_CALL_CLASS}
          >
            <PhoneCall aria-hidden="true" size={18} />
            {startLabel}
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
      <div className="flex w-14 flex-col items-center gap-2">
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
          {microphoneMuted ? "Mic off" : "Mic"}
        </span>
      </div>

      <div className="flex w-16 flex-col items-center gap-2">
        <AnimateIcon animateOnHover animateOnTap asChild>
          <button
            type="button"
            aria-label="End call"
            disabled={!onEndCall}
            onClick={onEndCall}
            className="flex h-14 w-14 items-center justify-center rounded-full bg-accent text-white shadow-[0_8px_24px_-12px_rgba(237,67,43,0.65)] transition-colors duration-150 hover:bg-accent-hover active:scale-95 disabled:opacity-50 disabled:pointer-events-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-canvas"
          >
            <PhoneOff aria-hidden="true" size={22} />
          </button>
        </AnimateIcon>
        <span className="text-[11px] text-ink-muted">End call</span>
      </div>

      <div className="flex w-14 flex-col items-center gap-2">
        <AnimateIcon animateOnHover animateOnTap asChild>
          <button
            type="button"
            aria-label={speakerMuted ? "Unmute speaker" : "Mute speaker"}
            aria-pressed={speakerMuted}
            disabled={!onToggleSpeaker}
            onClick={onToggleSpeaker}
            className={`${BASE_CIRCLE} ${speakerMuted ? MUTED_CIRCLE : IDLE_CIRCLE}`}
          >
            {speakerMuted ? (
              <VolumeX aria-hidden="true" size={18} />
            ) : (
              <Volume2 aria-hidden="true" size={18} />
            )}
          </button>
        </AnimateIcon>
        <span className="text-[11px] text-ink-muted">
          {speakerMuted ? "Speaker off" : "Speaker"}
        </span>
      </div>
    </div>
  );
}

function PhoneCallOption({ phone }: { phone: LoanDemoPhone }) {
  return (
    <a
      href={phone.href}
      className="loan-call-phone inline-flex items-center gap-1.5 text-xs text-ink-muted transition-colors hover:text-ink"
    >
      <Phone aria-hidden="true" size={14} />
      Call {phone.display}
    </a>
  );
}

type LoanAgentDemoProps = {
  phone: LoanDemoPhone | null;
  apiBase: string;
  showDiagnostics?: boolean;
};

const START_CALL_CLASS =
  "inline-flex h-12 items-center justify-center gap-2 rounded-full bg-call-ready px-6 text-sm font-medium text-white shadow-[0_8px_24px_-12px_rgba(38,115,79,0.5)] transition-colors duration-150 hover:bg-call-ready-hover active:scale-[0.98] disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-call-ready focus-visible:ring-offset-2 focus-visible:ring-offset-canvas";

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

const aanganPath = "/agents/public/aangan";

type VoiceChoice = { name: string; gender?: string; description?: string };
type VoiceCatalog = { default: string; voices: VoiceChoice[] };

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

export function LoanAgentDemo({
  phone,
  apiBase,
  showDiagnostics = false,
}: LoanAgentDemoProps) {
  const connection = useRef<VoiceConnection | null>(null);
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
  const [speakerMuted, setSpeakerMuted] = useState(false);
  const [microphoneLevel, setMicrophoneLevel] = useState(0);
  const [agentAudioLevel, setAgentAudioLevel] = useState(0);
  const [diagnostics, setDiagnostics] = useState(initialDiagnostics);
  const [audioDiagnostics, setAudioDiagnostics] =
    useState<BrowserAudioDiagnostics | null>(null);
  const [silentInput, setSilentInput] = useState(false);
  const [catalog, setCatalog] = useState<VoiceCatalog | null>(null);
  const [catalogUnavailable, setCatalogUnavailable] = useState(false);
  const [voice, setVoice] = useState("");
  const [microphones, setMicrophones] = useState<MediaDeviceInfo[]>([]);
  const [microphoneId, setMicrophoneId] = useState("");
  const muted = callState === "speaking" ? speakerMuted : microphoneMuted;
  const connected = connectedStates.includes(callState);
  const inCall =
    connected || callState === "connecting" || callState === "ending";
  const statusLabel =
    callState === "listening" && microphoneMuted
      ? "Microphone muted"
      : callStateLabels[callState];
  const selectedVoice = catalog?.voices.find(
    (choice) => choice.name === (voice || catalog.default),
  );
  const selectedMicrophone = microphones.some(
    (device) => device.deviceId === microphoneId,
  )
    ? microphoneId
    : "";

  useEffect(() => {
    const controller = new AbortController();
    const deadline = window.setTimeout(() => controller.abort(), 5_000);
    let active = true;
    void fetch(`${apiBase.replace(/\/+$/, "")}/api/v1${aanganPath}/voices`, {
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("Voice catalog unavailable");
        const data: VoiceCatalog = await response.json();
        if (!data.voices?.some((choice) => choice.name === data.default))
          throw new Error("Invalid voice catalog");
        if (active) {
          setCatalog(data);
          setCatalogUnavailable(false);
        }
      })
      .catch(() => {
        if (active) setCatalogUnavailable(true);
      })
      .finally(() => window.clearTimeout(deadline));
    return () => {
      active = false;
      window.clearTimeout(deadline);
      controller.abort();
    };
  }, [apiBase]);

  useEffect(() => {
    const devices = navigator.mediaDevices;
    if (!devices?.enumerateDevices) return;
    let active = true;
    const refresh = async () => {
      try {
        const available = await devices.enumerateDevices();
        if (active)
          setMicrophones(
            available.filter(
              (device) =>
                device.kind === "audioinput" &&
                device.deviceId &&
                device.deviceId !== "default" &&
                device.deviceId !== "communications",
            ),
          );
      } catch {
        if (active) setMicrophones([]);
      }
    };
    void refresh();
    devices.addEventListener("devicechange", refresh);
    return () => {
      active = false;
      devices.removeEventListener("devicechange", refresh);
    };
  }, [inCall, connectedAt]);

  useEffect(
    () => () => {
      const session = connection.current;
      connection.current = null;
      session?.dispose();
    },
    [],
  );

  function startCall() {
    if (connection.current) return;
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
    setSpeakerMuted(false);
    setMicrophoneLevel(0);
    setAgentAudioLevel(0);
    setSilentInput(false);

    let failed = false;
    let waitingForReply = false;
    let terminalNotice: string | null = null;
    const session = new VoiceConnection({
      status: (status) => {
        if (connection.current !== session) return;
        switch (status) {
          case "connecting":
          case "ending":
            setCallState(status);
            break;
          case "ready":
            setConnectedAt(Date.now());
            setCallState("listening");
            break;
          case "ended":
            connection.current = null;
            setEndedAt(Date.now());
            setDemoTimeNotice(null);
            setCallNotice(terminalNotice);
            setCallState(failed ? "disconnected" : "ended");
            break;
        }
      },
      activity: (activity) => {
        if (connection.current === session) setCallState(activity);
      },
      connectionQuality: (quality) => {
        if (connection.current === session) setConnectionQuality(quality);
      },
      levels: (microphone, speaker) => {
        if (connection.current !== session) return;
        setMicrophoneLevel(microphone);
        setAgentAudioLevel(speaker);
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
        if (event.type === "interrupted") setCallState("interrupted");
        if (event.type === "speech_started") {
          setCallState("listening");
          setCallNotice(null);
        }
        if (event.type === "notice" && event.code === "demo_time_remaining") {
          setDemoTimeNotice("About 1 minute left in this demo.");
        } else if (event.type === "notice" && event.code === "demo_ending") {
          setCallNotice(null);
          setDemoTimeNotice("The demo is ending.");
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
    void session.start(apiBase, aanganPath, undefined, undefined, {
      voice:
        selectedVoice?.name === catalog?.default
          ? undefined
          : selectedVoice?.name,
      microphoneId: selectedMicrophone || undefined,
      reportPlaybackDrain: true,
    });
  }

  return (
    <div className="flex min-h-dvh flex-col bg-canvas text-ink antialiased">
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
              <ArrowUpRight aria-hidden="true" size={13} />
            </Link>
          </div>
        </div>
      </header>

      <main
        id="main"
        className="loan-demo-main flex flex-1 flex-col items-center justify-center px-5 py-6 sm:py-10"
      >
        <section className="loan-call-panel" aria-labelledby="loan-call-title">
          <div className="loan-call-heading">
            <h1 id="loan-call-title">Aangan Loan Assistant</h1>
            {callState === "idle" ? (
              <p>
                Try a sample loan conversation with AI in English, Hindi, or
                Hinglish.
              </p>
            ) : (
              <div className="loan-call-status">
                <span
                  className="status-dot h-1.5 w-1.5 shrink-0 rounded-full"
                  data-call-state={callState}
                  data-muted={muted}
                  aria-hidden="true"
                />
                <span className="flex items-center gap-1.5" role="status">
                  <AudioLines
                    aria-hidden="true"
                    size={13}
                    animate={
                      (callState === "listening" || callState === "speaking") &&
                      !muted
                    }
                  />
                  {statusLabel}
                </span>
                {connectedAt !== null && (
                  <>
                    <span
                      className="loan-call-status-divider"
                      aria-hidden="true"
                    />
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
              </div>
            )}
          </div>

          <div className="loan-call-stage">
            <CallVisualizer
              state={callState}
              microphoneLevel={microphoneLevel}
              agentAudioLevel={agentAudioLevel}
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
                  "Your microphone is sending silence. Check your input or choose another microphone for your next call."}
              </p>
            ) : null}

            <CallControls
              state={callState}
              microphoneMuted={microphoneMuted}
              speakerMuted={speakerMuted}
              onStartCall={startCall}
              onToggleMicrophone={() => {
                connection.current?.setMuted(!microphoneMuted);
                setMicrophoneMuted(!microphoneMuted);
              }}
              onToggleSpeaker={() => {
                connection.current?.setSpeakerMuted(!speakerMuted);
                setSpeakerMuted(!speakerMuted);
              }}
              onEndCall={() => connection.current?.end()}
            />
            {phone && !inCall ? <PhoneCallOption phone={phone} /> : null}
          </div>

          <div className="loan-call-preferences">
            <label className="loan-call-preference">
              <span>
                <AudioLines aria-hidden="true" size={14} /> Agent voice
              </span>
              <select
                value={selectedVoice?.name ?? ""}
                onChange={(event) => setVoice(event.target.value)}
                disabled={!catalog}
              >
                {catalog ? (
                  catalog.voices.map((choice) => (
                    <option key={choice.name}>{choice.name}</option>
                  ))
                ) : (
                  <option value="">Default voice</option>
                )}
              </select>
            </label>
            <label className="loan-call-preference">
              <span>
                <Mic aria-hidden="true" size={14} /> Microphone
              </span>
              <select
                value={selectedMicrophone}
                onChange={(event) => setMicrophoneId(event.target.value)}
              >
                <option value="">System default</option>
                {microphones.map((device, index) => (
                  <option key={device.deviceId} value={device.deviceId}>
                    {device.label || `Microphone ${index + 1}`}
                  </option>
                ))}
              </select>
            </label>
            {(selectedVoice?.gender ||
              selectedVoice?.description ||
              catalogUnavailable ||
              inCall) && (
              <p className="loan-call-preferences-note">
                {[
                  selectedVoice?.gender,
                  selectedVoice?.description,
                  catalogUnavailable ? "Voice choices are unavailable." : null,
                  inCall ? "Applies to your next call." : null,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
            )}
          </div>

          {showDiagnostics && (
            <details className="mt-5 w-full max-w-75 border-t border-ink/10 pt-3 text-left text-xs text-ink-muted">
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
                    value={inCall && !speakerMuted ? agentAudioLevel : 0}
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
                      {audioDiagnostics.queuedFrames} frames /{" "}
                      {audioDiagnostics.queuedBytes} B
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
