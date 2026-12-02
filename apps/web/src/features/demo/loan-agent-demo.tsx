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
import { AudioLines } from "../../components/animate-ui/icons/hugeicons/audio-lines";
import { PhoneCall } from "../../components/animate-ui/icons/hugeicons/phone-call";
import { Brand } from "../../components/shared/brand";
import { ThemeToggle } from "../../components/shared/theme-switcher";
import { GitHubIcon } from "../landing/github-icon";

export type LoanCallState =
  | "idle"
  | "connecting"
  | "listening"
  | "speaking"
  | "interrupted"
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
  speaking: "Aangan is speaking",
  interrupted: "Interrupted",
  disconnected: "Connection lost",
  ended: "Call ended",
};

const callStateHints: Record<LoanCallState, string> = {
  idle: "Browser calling isn't connected in this preview.",
  connecting: "Setting up a private line…",
  listening: "Go ahead — I'm listening.",
  speaking: "Aangan is responding.",
  interrupted: "One moment…",
  disconnected: "The line dropped. Try again.",
  ended: "Call ended.",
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
  previewOnly = false,
  microphoneMuted = false,
  speakerMuted = false,
  onStartCall,
  onToggleMicrophone,
  onToggleSpeaker,
  onEndCall,
}: {
  state: LoanCallState;
  previewOnly?: boolean;
  microphoneMuted?: boolean;
  speakerMuted?: boolean;
  onStartCall?: () => void;
  onToggleMicrophone?: () => void;
  onToggleSpeaker?: () => void;
  onEndCall?: () => void;
}) {
  const connected =
    previewOnly || ["listening", "speaking", "interrupted"].includes(state);
  const startLabel =
    state === "ended" || state === "disconnected" ? "Call again" : "Start call";

  if (
    !previewOnly &&
    (state === "idle" || state === "ended" || state === "disconnected")
  ) {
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
            aria-label={startLabel}
            className="inline-flex h-12 items-center justify-center gap-2 rounded-full bg-call-ready px-6 text-sm font-medium text-white shadow-[0_8px_24px_-12px_rgba(38,115,79,0.5)] transition-colors duration-150 hover:bg-call-ready-hover active:scale-[0.98] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-call-ready focus-visible:ring-offset-2 focus-visible:ring-offset-canvas"
          >
            <PhoneCall aria-hidden="true" size={18} />
            {startLabel}
          </button>
        </AnimateIcon>
      </div>
    );
  }

  if (!previewOnly && state === "connecting") {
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
      className="loan-call-control-group flex items-start justify-center gap-6 sm:gap-8"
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
          {microphoneMuted ? "Unmute" : "Mute"}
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
          {speakerMuted ? "Unmute" : "Speaker"}
        </span>
      </div>
    </div>
  );
}

function PhoneCallOption({ phone }: { phone: LoanDemoPhone | null }) {
  return (
    <section
      className="flex flex-col items-center gap-2 pt-2 text-center"
      aria-labelledby="loan-demo-phone-title"
    >
      <h2
        id="loan-demo-phone-title"
        className="text-xs font-medium uppercase tracking-[0.14em] text-ink-muted"
      >
        Prefer a phone call?
      </h2>
      {phone ? (
        <a
          href={phone.href}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-ink underline-offset-4 transition-colors hover:text-accent hover:underline"
        >
          <Phone aria-hidden="true" size={14} />
          {phone.display}
        </a>
      ) : (
        <span className="text-sm text-ink-muted">Coming soon</span>
      )}
    </section>
  );
}

export type LoanAgentDemoProps = {
  phone: LoanDemoPhone | null;
  callState?: LoanCallState;
  connectedAt?: number | null;
  audioLevel?: number;
  microphoneLevel?: number;
  agentAudioLevel?: number;
  endedAt?: number | null;
  microphoneMuted?: boolean;
  speakerMuted?: boolean;
  onStartCall?: () => void;
  onToggleMicrophone?: () => void;
  onToggleSpeaker?: () => void;
  onEndCall?: () => void;
};

export function LoanAgentDemo({
  phone,
  callState = "idle",
  connectedAt = null,
  audioLevel = 0,
  microphoneLevel,
  agentAudioLevel,
  endedAt = null,
  microphoneMuted = false,
  speakerMuted = false,
  onStartCall,
  onToggleMicrophone,
  onToggleSpeaker,
  onEndCall,
}: LoanAgentDemoProps) {
  const [callNotice, setCallNotice] = useState<string | null>(null);
  const [previewControlsVisible, setPreviewControlsVisible] = useState(false);
  const [previewMicrophoneMuted, setPreviewMicrophoneMuted] = useState(false);
  const [previewSpeakerMuted, setPreviewSpeakerMuted] = useState(false);
  const activeCall = ["listening", "speaking", "interrupted"].includes(
    callState,
  );
  const completedCall = callState === "disconnected" || callState === "ended";
  const previewControls = !onStartCall && previewControlsVisible;
  const displayedMicrophoneMuted =
    microphoneMuted || (previewControls && previewMicrophoneMuted);
  const displayedSpeakerMuted =
    speakerMuted || (previewControls && previewSpeakerMuted);
  const muted = displayedMicrophoneMuted || displayedSpeakerMuted;

  function explainUnavailableCall() {
    if (onStartCall) {
      setCallNotice(null);
      onStartCall();
    } else {
      setPreviewControlsVisible(true);
      setPreviewMicrophoneMuted(false);
      setPreviewSpeakerMuted(false);
      setCallNotice(
        "UI-only preview. No call was placed and no microphone was accessed.",
      );
    }
  }

  function endCall() {
    if (previewControls) {
      setPreviewControlsVisible(false);
      setPreviewMicrophoneMuted(false);
      setPreviewSpeakerMuted(false);
      setCallNotice(null);
      return;
    }
    onEndCall?.();
  }

  return (
    <div className="flex min-h-dvh flex-col bg-canvas text-ink antialiased">
      <header className="loan-demo-header h-16 shrink-0">
        <div className="mx-auto flex h-full max-w-6xl items-center justify-between px-4 sm:px-6">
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
        <div className="flex w-full max-w-[480px] flex-col items-center">
          <h1 className="text-center text-[22px] font-semibold tracking-tight text-ink sm:text-2xl">
            Aangan Loan Assistant
          </h1>

          <div className="mt-3 flex items-center gap-2.5 text-xs text-ink-muted">
            <span
              className="status-dot h-1.5 w-1.5 shrink-0 rounded-full"
              data-call-state={callState}
              data-muted={muted}
              aria-hidden="true"
            />
            <span
              className="flex items-center gap-1.5"
              role="status"
              aria-live="polite"
            >
              <AudioLines
                aria-hidden="true"
                size={13}
                animate={
                  (callState === "listening" || callState === "speaking") &&
                  !muted
                }
              />
              {previewControls
                ? "UI preview · not connected"
                : callStateLabels[callState]}
            </span>

            {(activeCall || completedCall) && connectedAt !== null ? (
              <>
                <span
                  className="h-3 w-px bg-ink/15 dark:bg-white/15"
                  aria-hidden="true"
                />
                <CallTimer
                  connectedAt={connectedAt}
                  endedAt={completedCall ? endedAt : null}
                />
              </>
            ) : null}
          </div>

          <div className="voice-stage my-8 sm:my-10">
            <CallVisualizer
              state={callState}
              audioLevel={audioLevel}
              microphoneLevel={microphoneLevel}
              agentAudioLevel={agentAudioLevel}
              muted={muted}
            />
          </div>

          <p
            key={callState}
            className="voice-state-hint mb-8 min-h-[1.25rem] animate-hint-fade text-center text-sm text-ink-muted"
          >
            {callStateHints[callState]}
          </p>

          <CallControls
            state={callState}
            previewOnly={previewControls}
            microphoneMuted={displayedMicrophoneMuted}
            speakerMuted={displayedSpeakerMuted}
            onStartCall={explainUnavailableCall}
            onToggleMicrophone={
              previewControls
                ? () => setPreviewMicrophoneMuted((muted) => !muted)
                : onToggleMicrophone
            }
            onToggleSpeaker={
              previewControls
                ? () => setPreviewSpeakerMuted((muted) => !muted)
                : onToggleSpeaker
            }
            onEndCall={previewControls ? endCall : onEndCall}
          />

          {callNotice ? (
            <p
              role="status"
              className="mt-6 max-w-[340px] text-center text-xs leading-relaxed text-ink-muted"
            >
              {callNotice}
            </p>
          ) : null}

          <div className="phone-call-option-wrapper mt-10 w-full">
            <PhoneCallOption phone={phone} />
          </div>
        </div>
      </main>

      <footer className="loan-demo-footer shrink-0 pt-4 pb-[max(1rem,env(safe-area-inset-bottom))]">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-1.5 px-4 text-[11px] text-ink-muted sm:flex-row sm:px-6">
          <span>Public demo · Use sample information only</span>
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
