import {
  CallRecording,
  reportRecordingUnavailable,
  uploadCallRecording,
  type RecordingStatus,
} from "./call-recording";

type VoiceToken = (options: { skipCache: true }) => Promise<string | null>;

export type VoiceEvent = Readonly<Record<string, unknown> & { type: string }>;

type Callbacks = {
  event: (event: VoiceEvent) => void;
  status: (status: VoiceStatus) => void;
  activity?: (activity: VoiceActivity) => void;
  levels?: (microphone: number, speaker: number) => void;
  diagnostics?: (diagnostics: BrowserAudioDiagnostics) => void;
  silentInput?: (silent: boolean) => void;
  connectionQuality?: (quality: VoiceConnectionQuality) => void;
  recordingStatus?: (status: RecordingStatus) => void;
};

export type BrowserAudioDiagnostics = {
  microphonePermission: PermissionState | "unknown";
  microphoneDevice: string;
  audioContext: AudioContextState | undefined;
  contextSampleRate: number | undefined;
  socketState: string;
  microphoneRms: number;
  microphonePeak: number;
  capturedFrames: number;
  capturedBytes: number;
  sentFrames: number;
  sentBytes: number;
  receivedFrames: number;
  receivedBytes: number;
  renderedFrames: number;
  renderedBytes: number;
  queuedFrames: number;
  queuedBytes: number;
  queuedMs: number;
  lastChunkIntervalMs: number | undefined;
  lastChunkDurationMs: number | undefined;
  underruns: number;
  underrunMs: number;
};

type PlaybackEvent =
  | { type: "ack" | "cleared" | "idle"; generation: number }
  | {
      type: "playing";
      generation: number;
      frame: number;
      underrunFrames: number;
      queuedSamples: number;
    };

type VoiceOptions = {
  voice?: string;
  microphoneId?: string;
  reportPlaybackDrain?: boolean;
  recordingConsent?: boolean;
};

export type VoiceStatus = "connecting" | "ready" | "ending" | "ended";
export type VoiceActivity = "listening" | "thinking" | "speaking";
export type VoiceConnectionQuality = "checking" | "good" | "unstable" | "poor";
export type StartingLanguage = "en" | "hi" | "hinglish";

const startupTimeoutMs = 30_000;
const endTimeoutMs = 5_000;
const playbackRate = 24_000;
const maxPlaybackChunks = 128;
const maxPlaybackBytes = playbackRate * 2 * 3;
const maxSocketUploadBytes = 16_000;
const networkStallTimeoutMs = 1_000;
const connectionProbeIntervalMs = 5_000;
const slowConnectionRttMs = 750;

const closeReasons: Record<number, string> = {
  4400: "The server rejected the voice protocol.",
  4401: "The Clerk session was rejected. Sign in again.",
  4403: "The organization cannot use this voice session.",
  4404: "The published agent version was unavailable.",
  1013: "The voice service was unavailable.",
};

const usageCount =
  /^(?:input|output|total|audio|text|cached|reasoning|prompt|completion|input_audio|output_audio|input_text|output_text|session_inference)_tokens$/;

const privateKey =
  /token|secret|authorization|cookie|password|phone|mobile|email|address|customer.?name|full.?name|aadhaar|pan.?number|account.?number|api.?key|audio(?:$|_data)/i;

function redactString(value: string): string {
  return value
    .replace(/\b(Bearer\s+)\S+/gi, "$1[redacted]")
    .replace(/\beyJ[\w-]+\.[\w-]+\.[\w-]+\b/g, "[redacted]")
    .replace(/\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b/gi, "[redacted]")
    .replace(/(?:\+\d{1,3}[ .-]?)?\b\d(?:[ .()-]*\d){9,15}\b/g, "[redacted]");
}

export function redactVoiceEvent(value: unknown, depth = 0): unknown {
  if (depth > 12) return "[omitted]";
  if (typeof value === "string") return redactString(value);
  if (!value || typeof value !== "object") return value;
  if (Array.isArray(value))
    return value.map((item) => redactVoiceEvent(item, depth + 1));
  return Object.fromEntries(
    Object.entries(value).map(([key, item]) => [
      key,
      privateKey.test(key) &&
      !(usageCount.test(key) && typeof item === "number")
        ? "[redacted]"
        : redactVoiceEvent(item, depth + 1),
    ]),
  );
}

function voiceUrl(
  apiBase: string,
  path: string,
  language?: StartingLanguage,
  voice?: string,
): string {
  const url = new URL(`${apiBase.replace(/\/+$/, "")}/api/v1${path}/voice`);
  if (url.protocol !== "http:" && url.protocol !== "https:")
    throw new Error("The API URL must use HTTP or HTTPS.");
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  if (language) url.searchParams.set("language", language);
  if (voice) url.searchParams.set("voice", voice);
  return url.href;
}

export class VoiceConnection {
  private context?: AudioContext;
  private startupRendered = false;
  private recordCall?: { apiBase: string; getToken: VoiceToken };
  private recording?: { id: string; capture?: CallRecording };
  private stream?: MediaStream;
  private source?: MediaStreamAudioSourceNode;
  private capture?: AudioWorkletNode;
  private playback?: AudioWorkletNode;
  private gain?: GainNode;
  private levelTimer?: ReturnType<typeof setInterval>;
  private analysers: AnalyserNode[] = [];
  private socket?: WebSocket;
  private deadline?: ReturnType<typeof setTimeout>;
  private interruptDeadline?: ReturnType<typeof setTimeout>;
  private turnDeadline?: ReturnType<typeof setTimeout>;
  private offlineDeadline?: ReturnType<typeof setTimeout>;
  private uploadDeadline?: ReturnType<typeof setTimeout>;
  private connectionProbeTimer?: ReturnType<typeof setTimeout>;
  private connectionProbe?: { id: number; sentAt: number };
  private nextProbeId = 0;
  private consecutiveMissedProbes = 0;
  private phase: VoiceStatus = "connecting";
  private disposed = false;
  private muted = false;
  private speakerMuted = false;
  private playbackClearing = false;
  private interruptPending = false;
  private interruptSentAt?: number;
  private playbackClearRequestedAt?: number;
  private generation = 0;
  private captureGeneration = 0;
  private queuedBytes: number[] = [];
  private totalQueued = 0;
  private lastRenderAt?: number;
  private firstPacket?: { receivedAt: number; contextTime: number };
  private lastPacketAt?: number;
  private lastChunkIntervalMs?: number;
  private lastChunkDurationMs?: number;
  private underruns = 0;
  private underrunMs = 0;
  private speechStoppedAt?: number;
  private activity?: VoiceActivity;
  private outputPending = false;
  private playing = false;
  private reportPlaybackDrain = false;
  private pendingPlaybackId?: number;
  private lastFinishedPlaybackId = 0;
  private renewal: "idle" | "fetching" | "awaiting_ack" = "idle";
  private sawEnd = false;
  private endRequested = false;
  private sawError = false;
  private readonly startedAt = performance.now();
  private microphonePermission: PermissionState | "unknown" = "unknown";
  private microphoneDevice = "";
  private zeroFrames = 0;
  private silent = false;
  private readonly counts = {
    capturedFrames: 0,
    capturedBytes: 0,
    sentFrames: 0,
    sentBytes: 0,
    receivedFrames: 0,
    receivedBytes: 0,
    renderedFrames: 0,
    renderedBytes: 0,
  };

  constructor(private readonly callbacks: Callbacks) {}

  get active() {
    return !this.disposed && this.phase !== "ended";
  }

  async start(
    apiBase: string,
    path: string,
    getToken?: VoiceToken,
    language?: StartingLanguage,
    options?: VoiceOptions,
  ) {
    this.reportPlaybackDrain = options?.reportPlaybackDrain ?? false;
    if (options?.recordingConsent && getToken)
      this.recordCall = { apiBase, getToken };
    this.callbacks.status("connecting");
    window.addEventListener("offline", this.onOffline);
    window.addEventListener("online", this.onOnline);
    if (navigator.onLine === false) this.onOffline();
    this.deadline = setTimeout(
      () => this.fail("Voice setup timed out.", "startup_timeout"),
      startupTimeoutMs,
    );
    let networkHint: HTMLLinkElement | undefined;
    try {
      if (!navigator.mediaDevices?.getUserMedia)
        return this.fail(
          "Microphone access requires HTTPS or localhost.",
          "microphone_unavailable",
        );
      const url = voiceUrl(apiBase, path, language, options?.voice);
      // Let the browser prepare the API origin during local audio setup.
      // This hint carries no credentials and opens no voice session.
      const apiOrigin = new URL(apiBase).origin;
      if (apiOrigin !== location.origin) {
        networkHint = document.createElement("link");
        networkHint.rel = "preconnect";
        networkHint.href = apiOrigin;
        document.head.append(networkHint);
      }
      this.context = new AudioContext({ latencyHint: "interactive" });
      this.reportDiagnostics();
      if (this.context.sampleRate < 16_000)
        throw new Error(
          "This audio device does not support a 16 kHz microphone.",
        );
      const stream = navigator.mediaDevices
        .getUserMedia({
          audio: {
            channelCount: 1,
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
            ...(options?.microphoneId
              ? { deviceId: { exact: options.microphoneId } }
              : {}),
          },
        })
        .then((value) => {
          if (this.disposed) value.getTracks().forEach((track) => track.stop());
          else {
            this.stream = value;
            this.microphonePermission = "granted";
            this.microphoneDevice = value.getAudioTracks()[0]?.label ?? "";
            this.reportDiagnostics();
          }
          return value;
        });
      const [media, token] = await Promise.all([
        stream,
        getToken?.({ skipCache: true }),
        this.context.resume(),
        this.context.audioWorklet.addModule("/voice-audio.js"),
      ]);
      if (this.disposed) return;
      if (getToken && !token)
        throw new Error("Clerk did not return a session token.");

      for (const track of media.getTracks()) {
        track.enabled = false;
        track.onended = () =>
          this.fail("The microphone was disconnected.", "microphone_lost");
      }
      this.source = this.context.createMediaStreamSource(media);
      this.capture = new AudioWorkletNode(this.context, "baka-microphone", {
        channelCount: 1,
        channelCountMode: "explicit",
        numberOfOutputs: 0,
      });
      this.source.connect(this.capture);
      this.capture.port.onmessage = ({ data }) => {
        if (data.type === "pcm") {
          this.capture?.port.postMessage({ type: "ack" });
          if (this.callbacks.diagnostics) {
            this.counts.capturedFrames++;
            this.counts.capturedBytes += data.pcm.byteLength;
          }
        }
        if (
          this.phase !== "ready" ||
          this.muted ||
          data.generation !== this.captureGeneration
        )
          return;
        if (data.type === "overrun") {
          this.fail(
            "Browser microphone recording could not keep up.",
            "capture_backpressure",
          );
          return;
        }
        const socket = this.socket;
        if (socket?.readyState !== WebSocket.OPEN) return;
        if (navigator.onLine === false) return;
        const frameBytes = data.pcm.byteLength;
        if (socket.bufferedAmount + frameBytes > maxSocketUploadBytes) {
          // Drop new frames while the socket drains its bounded upload queue.
          this.uploadDeadline ??= setTimeout(() => {
            this.uploadDeadline = undefined;
            if (
              this.phase === "ready" &&
              !this.muted &&
              navigator.onLine !== false &&
              socket.readyState === WebSocket.OPEN &&
              socket.bufferedAmount + frameBytes > maxSocketUploadBytes
            )
              this.fail(
                "The call connection could not keep up with the microphone.",
                "upload_backpressure",
              );
          }, networkStallTimeoutMs);
          return;
        }
        this.clearUploadDeadline();
        socket.send(data.pcm);
        if (this.callbacks.diagnostics) {
          this.counts.sentFrames++;
          this.counts.sentBytes += data.pcm.byteLength;
        }
        // Only flag sustained digital zero. Quiet rooms with a working input
        // still produce samples above zero. Keep sending silence for VAD.
        if (this.callbacks.silentInput) {
          this.zeroFrames = data.nonzero ? 0 : this.zeroFrames + 1;
          this.setSilent(this.zeroFrames >= 200);
        }
      };
      this.playback = new AudioWorkletNode(this.context, "baka-playback", {
        numberOfInputs: 0,
        outputChannelCount: [1],
      });
      this.gain = this.context.createGain();
      this.playback.connect(this.gain).connect(this.context.destination);
      this.updateSpeakerGain();
      if (this.callbacks.levels || this.callbacks.diagnostics)
        this.measureLevels(this.source, this.gain);
      this.playback.port.onmessage = ({ data }) => this.onPlayback(data);
      this.capture.onprocessorerror = this.playback.onprocessorerror = () =>
        this.fail(
          "The browser audio processor stopped.",
          "audio_processor_error",
        );

      const socket = new WebSocket(url);
      this.socket = socket;
      socket.binaryType = "arraybuffer";
      if (token)
        socket.onopen = () =>
          socket.send(
            JSON.stringify({
              type: "auth",
              token,
              ...(this.recordCall ? { recording_consent: true } : {}),
            }),
          );
      socket.onmessage = ({ data }) => this.receive(data, getToken);
      socket.onerror = () => {
        if (!this.sawEnd && !this.sawError) {
          if (!this.endRequested && navigator.onLine === false)
            return this.failOffline();
          this.fail(
            "The voice connection failed. Start a fresh session.",
            "socket_error",
          );
        }
      };
      socket.onclose = ({ code }) => {
        if (this.sawEnd) return;
        if (this.sawError) {
          this.finish(`socket_${code}`);
          return;
        }
        if (this.endRequested) {
          this.finish("connection_closed_before_confirmation");
          return;
        }
        if (navigator.onLine === false) return this.failOffline();
        this.fail(
          closeReasons[code] ?? "The voice connection closed unexpectedly.",
          `socket_${code}`,
        );
      };
    } catch (error) {
      if (this.disposed) return;
      if (error instanceof DOMException) {
        if (error.name === "NotAllowedError") {
          this.microphonePermission = "denied";
          return this.fail(
            "Microphone access was denied.",
            "microphone_denied",
          );
        }
        if (error.name === "OverconstrainedError")
          return this.fail(
            "The selected microphone is unavailable.",
            "microphone_device_unavailable",
          );
        if (error.name === "NotFoundError" || error.name === "NotReadableError")
          return this.fail("Could not use the microphone.", "microphone_lost");
      }
      this.fail(
        error instanceof Error
          ? error.message
          : "Could not set up browser audio.",
        "startup_failed",
      );
    } finally {
      networkHint?.remove();
    }
  }

  setMuted(muted: boolean) {
    this.muted = muted;
    this.clearUploadDeadline();
    this.zeroFrames = 0;
    this.setSilent(false);
    this.stream?.getTracks().forEach((track) => {
      track.enabled = !muted;
    });
    this.capture?.port.postMessage({
      type: "mute",
      value: muted,
      generation: ++this.captureGeneration,
    });
  }

  setSpeakerMuted(muted: boolean) {
    this.speakerMuted = muted;
    this.updateSpeakerGain();
  }

  interrupt() {
    if (this.phase !== "ready" || this.interruptPending) return;
    this.interruptPending = true;
    this.clearPlayback();
    this.speechStoppedAt = undefined;
    this.outputPending = false;
    this.setActivity("listening");
    this.interruptSentAt = performance.now();
    this.sendControl("interrupt");
    this.interruptDeadline = setTimeout(
      () =>
        this.fail(
          "The server did not confirm the interruption.",
          "interrupt_timeout",
        ),
      endTimeoutMs,
    );
  }

  end() {
    if (this.phase === "connecting") {
      this.finish("cancelled_before_ready");
      return;
    }
    if (this.phase !== "ready") return;
    this.endRequested = true;
    clearTimeout(this.interruptDeadline);
    clearTimeout(this.turnDeadline);
    this.stopConnectionProbes();
    this.phase = "ending";
    this.callbacks.status(this.phase);
    void this.recording?.capture?.stop();
    this.releaseMicrophone();
    this.clearPlayback();
    this.sendControl("end");
    this.deadline = setTimeout(
      () => this.finish("end_confirmation_timeout"),
      endTimeoutMs,
    );
  }

  dispose() {
    if (this.disposed) return;
    this.disposed = true;
    const recordingStopped = this.finishRecording();
    clearTimeout(this.deadline);
    clearTimeout(this.interruptDeadline);
    clearTimeout(this.turnDeadline);
    clearTimeout(this.offlineDeadline);
    clearInterval(this.levelTimer);
    this.stopConnectionProbes();
    window.removeEventListener("offline", this.onOffline);
    window.removeEventListener("online", this.onOnline);
    this.releaseMicrophone();
    this.clearPlayback();
    this.playback?.port.close();
    this.playback?.disconnect();
    this.gain?.disconnect();
    this.analysers.forEach((analyser) => analyser.disconnect());
    const context = this.context;
    if (context && context.state !== "closed") {
      const close = () => void context.close().catch(() => {});
      if (recordingStopped) void recordingStopped.then(close);
      else close();
    }
    const socket = this.socket;
    if (socket) {
      socket.onopen = socket.onmessage = socket.onerror = socket.onclose = null;
      if (
        socket.readyState === WebSocket.CONNECTING ||
        socket.readyState === WebSocket.OPEN
      )
        socket.close();
    }
  }

  private beginRecording(event: VoiceEvent) {
    if (!this.recordCall) return;
    const id = event.conversation_id;
    if (
      event.recording_allowed !== true ||
      typeof id !== "string" ||
      !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(id) ||
      !this.context ||
      !this.source ||
      !this.gain
    ) {
      this.callbacks.recordingStatus?.("unavailable");
      return;
    }
    // Branch from the existing mic and post-volume playback only.
    const capture = CallRecording.start(this.context, this.source, this.gain, () =>
      this.callbacks.recordingStatus?.("saving"),
    );
    this.recording = { id, capture };
    this.callbacks.recordingStatus?.(capture ? "recording" : "unavailable");
    if (capture) {
      void capture.finished.then(() => {
        if (this.recording?.capture === capture && !this.endRequested)
          this.finishRecording();
      });
    }
  }

  private finishRecording() {
    const { recording, recordCall } = this;
    this.recording = undefined;
    if (!recording || !recordCall) return;
    const getToken = () => recordCall.getToken({ skipCache: true });
    if (!recording.capture) {
      void reportRecordingUnavailable(
        recordCall.apiBase,
        recording.id,
        "unavailable",
        getToken,
      );
      return;
    }
    const stopped = recording.capture.stop();
    const incomplete = !this.sawEnd || this.sawError;
    void stopped
      .then(async (result) => {
        const status = result
          ? await uploadCallRecording(
              recordCall.apiBase,
              recording.id,
              { ...result, partial: result.partial || incomplete },
              getToken,
            )
          : "failed";
        this.callbacks.recordingStatus?.(status);
        if (status === "failed")
          await reportRecordingUnavailable(
            recordCall.apiBase,
            recording.id,
            status,
            getToken,
          );
      })
      .catch(() => this.callbacks.recordingStatus?.("failed"));
    return stopped;
  }

  private sendControl(type: "interrupt" | "end") {
    if (this.socket?.readyState === WebSocket.OPEN)
      this.socket.send(JSON.stringify({ type }));
  }

  private probeConnection = () => {
    const socket = this.socket;
    if (this.phase !== "ready" || socket?.readyState !== WebSocket.OPEN) return;

    const id = this.nextProbeId;
    const message = JSON.stringify({ type: "ping", id });
    const uploadBlocked =
      navigator.onLine === false ||
      socket.bufferedAmount + message.length > maxSocketUploadBytes;
    if (this.connectionProbe || uploadBlocked)
      this.recordConnectionSample("missed");
    this.connectionProbe = undefined;
    if (!uploadBlocked) {
      this.nextProbeId = (id + 1) % 65_536;
      this.connectionProbe = { id, sentAt: performance.now() };
      socket.send(message);
    }
    this.connectionProbeTimer = setTimeout(
      this.probeConnection,
      connectionProbeIntervalMs,
    );
  };

  private stopConnectionProbes() {
    clearTimeout(this.connectionProbeTimer);
    this.connectionProbe = undefined;
  }

  private recordConnectionSample(sample: "fast" | "slow" | "missed") {
    this.consecutiveMissedProbes =
      sample === "missed" ? this.consecutiveMissedProbes + 1 : 0;
    this.callbacks.connectionQuality?.(
      this.consecutiveMissedProbes >= 2
        ? "poor"
        : sample === "fast"
          ? "good"
          : "unstable",
    );
  }

  private releaseMicrophone() {
    this.clearUploadDeadline();
    this.stream?.getTracks().forEach((track) => {
      track.onended = null;
      track.stop();
    });
    this.capture?.port.close();
    this.capture?.disconnect();
    this.source?.disconnect();
    this.stream = this.capture = this.source = undefined;
  }

  private onOffline = () => {
    this.offlineDeadline ??= setTimeout(() => {
      this.offlineDeadline = undefined;
      if (
        navigator.onLine === false &&
        !this.sawEnd &&
        !this.sawError &&
        !this.endRequested
      )
        this.failOffline();
    }, networkStallTimeoutMs);
  };

  private onOnline = () => {
    clearTimeout(this.offlineDeadline);
    this.offlineDeadline = undefined;
  };

  private failOffline() {
    this.fail("Your browser is offline.", "browser_offline");
  }

  private clearUploadDeadline() {
    clearTimeout(this.uploadDeadline);
    this.uploadDeadline = undefined;
  }

  private clearPlayback() {
    this.pendingPlaybackId = undefined;
    const hadAudio = this.playing || this.totalQueued > 0;
    this.generation++;
    this.queuedBytes = [];
    this.totalQueued = 0;
    this.lastRenderAt = undefined;
    this.firstPacket = undefined;
    this.lastPacketAt = undefined;
    this.playing = false;
    this.playbackClearing = true;
    this.updateSpeakerGain();
    this.playbackClearRequestedAt = hadAudio ? performance.now() : undefined;
    this.playback?.port.postMessage({
      type: "clear",
      generation: this.generation,
    });
  }

  private updateSpeakerGain() {
    if (this.gain)
      this.gain.gain.value = this.speakerMuted || this.playbackClearing ? 0 : 1;
  }

  private setSilent(silent: boolean) {
    if (this.silent === silent) return;
    this.silent = silent;
    this.callbacks.silentInput?.(silent);
  }

  private reportDiagnostics(microphoneRms = 0, microphonePeak = 0) {
    this.callbacks.diagnostics?.({
      microphonePermission: this.microphonePermission,
      microphoneDevice: this.microphoneDevice,
      audioContext: this.context?.state,
      contextSampleRate: this.context?.sampleRate,
      socketState:
        ["Connecting", "Open", "Closing", "Closed"][
          this.socket?.readyState ?? -1
        ] ?? "Unavailable",
      microphoneRms,
      microphonePeak,
      ...this.counts,
      queuedFrames: this.queuedBytes.length,
      queuedBytes: this.totalQueued,
      queuedMs: Math.round((this.totalQueued / (2 * playbackRate)) * 1_000),
      lastChunkIntervalMs: this.lastChunkIntervalMs,
      lastChunkDurationMs: this.lastChunkDurationMs,
      underruns: this.underruns,
      underrunMs: Math.round(this.underrunMs),
    });
  }

  private measureLevels(microphone: AudioNode, speaker: AudioNode) {
    const readLevel = (node: AudioNode) => {
      const analyser = node.context.createAnalyser();
      analyser.fftSize = 512;
      this.analysers.push(analyser);
      node.connect(analyser);
      const samples = new Float32Array(analyser.fftSize);
      return (measurement: { rms: number; peak: number }) => {
        analyser.getFloatTimeDomainData(samples);
        let energy = 0;
        let peak = 0;
        for (const sample of samples) {
          energy += sample * sample;
          peak = Math.max(peak, Math.abs(sample));
        }
        measurement.rms = Math.sqrt(energy / samples.length);
        measurement.peak = peak;
      };
    };
    const readMicrophone = readLevel(microphone);
    const readSpeaker = readLevel(speaker);
    const microphoneLevel = { rms: 0, peak: 0 };
    const speakerLevel = { rms: 0, peak: 0 };
    let lastReport = 0;
    this.levelTimer = setInterval(() => {
      const ready = this.phase === "ready";
      if (ready && !this.muted) readMicrophone(microphoneLevel);
      if (ready && !this.speakerMuted) readSpeaker(speakerLevel);
      const rms = ready && !this.muted ? microphoneLevel.rms : 0;
      if (ready)
        this.callbacks.levels?.(
          Math.min(1, 4 * rms),
          this.speakerMuted ? 0 : Math.min(1, 4 * speakerLevel.rms),
        );
      const now = performance.now();
      if (this.callbacks.diagnostics && now - lastReport >= 500) {
        lastReport = now;
        this.reportDiagnostics(
          rms,
          ready && !this.muted ? microphoneLevel.peak : 0,
        );
      }
    }, 80);
  }

  private onPlayback(data: PlaybackEvent) {
    if (data.generation !== this.generation || this.disposed) return;
    if (data.type === "cleared") {
      this.playbackClearing = false;
      this.updateSpeakerGain();
      if (this.playbackClearRequestedAt !== undefined) {
        this.callbacks.event({
          type: "browser_metrics",
          playback_clear_ms: Math.round(
            performance.now() - this.playbackClearRequestedAt,
          ),
        });
        this.playbackClearRequestedAt = undefined;
      }
    }
    if (data.type === "playing") {
      clearTimeout(this.turnDeadline);
      this.playing = true;
      this.setActivity("speaking");
      if (data.underrunFrames && this.context) {
        const duration = (data.underrunFrames / this.context.sampleRate) * 1_000;
        this.underruns++;
        this.underrunMs += duration;
        this.callbacks.event({
          type: "browser_metrics",
          playback_underrun_ms: Math.round(duration),
          playback_resume_queue_ms: Math.round(
            (data.queuedSamples / playbackRate) * 1_000,
          ),
        });
      } else if (this.firstPacket && this.context) {
        const receiveToRender = Math.max(
          0,
          (data.frame / this.context.sampleRate - this.firstPacket.contextTime) *
            1_000,
        );
        const renderedAt = this.firstPacket.receivedAt + receiveToRender;
        const speechStopToRender =
          this.speechStoppedAt === undefined
            ? undefined
            : renderedAt - this.speechStoppedAt;
        const estimatedDeviceLatency =
          ((this.context?.baseLatency ?? 0) +
            (this.context?.outputLatency ?? 0)) *
          1_000;
        if (!this.startupRendered) {
          this.startupRendered = true;
          this.callbacks.event({
            type: "browser_metrics",
            start_to_first_render_ms: Math.round(renderedAt - this.startedAt),
          });
        }
        this.callbacks.event({
          type: "browser_metrics",
          receive_to_render_ms: Math.round(receiveToRender),
          speech_stop_received_to_render_ms:
            speechStopToRender === undefined
              ? undefined
              : Math.round(speechStopToRender),
          estimated_speech_stop_received_to_audible_ms:
            speechStopToRender === undefined
              ? undefined
              : Math.round(speechStopToRender + estimatedDeviceLatency),
          audio_output_latency_ms: Math.round(
            (this.context?.outputLatency ?? 0) * 1_000,
          ),
        });
        this.speechStoppedAt = undefined;
      }
      this.firstPacket = undefined;
    }
    if (data.type === "idle") {
      this.playing = false;
      this.sendPlaybackDrained();
      if (this.phase === "ready") {
        this.setActivity(this.outputPending ? "thinking" : "listening");
        this.callbacks.event({ type: "playback_idle" });
      }
    }
    if (data.type === "ack") {
      const bytes = this.queuedBytes.shift() ?? 0;
      this.totalQueued -= bytes;
      if (bytes) this.lastRenderAt = performance.now();
      if (bytes && this.callbacks.diagnostics) {
        this.counts.renderedFrames++;
        this.counts.renderedBytes += bytes;
      }
      this.sendPlaybackDrained();
      if (this.sawEnd && !this.totalQueued) {
        clearTimeout(this.deadline);
        this.finishAfterPlayback();
      }
    }
  }

  private sendPlaybackDrained() {
    const id = this.pendingPlaybackId;
    const socket = this.socket;
    if (
      id === undefined ||
      this.phase !== "ready" ||
      this.playing ||
      this.totalQueued ||
      socket?.readyState !== WebSocket.OPEN
    )
      return;
    this.pendingPlaybackId = undefined;
    socket.send(JSON.stringify({ type: "playback_drained", id }));
  }

  private setActivity(activity: VoiceActivity) {
    if (this.activity === activity || this.phase !== "ready") return;
    this.activity = activity;
    this.callbacks.activity?.(activity);
    this.callbacks.event({ type: "browser_activity", activity });
  }

  private async refreshAuth(getToken: VoiceToken) {
    const socket = this.socket;
    const active = () =>
      !this.disposed &&
      (this.phase === "connecting" || this.phase === "ready") &&
      socket?.readyState === WebSocket.OPEN;
    if (!socket || !active() || this.renewal === "fetching") return;
    this.renewal = "fetching";
    try {
      for (let attempt = 0; attempt < 3 && active(); attempt++) {
        let token: string | null;
        try {
          token = await getToken({ skipCache: true });
        } catch {
          if (attempt < 2 && active()) {
            await new Promise((resolve) =>
              setTimeout(resolve, 500 * (attempt + 1)),
            );
          }
          continue;
        }
        if (!active()) return;
        if (!token) {
          this.fail(
            "Your sign-in expired. Sign in again and start a fresh session.",
            "auth_refresh_failed",
          );
          return;
        }
        try {
          socket.send(JSON.stringify({ type: "auth", token }));
        } catch {
          return; // The socket lifecycle handles transport failures.
        }
        this.renewal = "awaiting_ack";
        return;
      }
    } finally {
      if (this.renewal === "fetching") this.renewal = "idle";
    }
  }

  private receive(data: unknown, getToken?: VoiceToken) {
    if (this.disposed || this.sawEnd) return;
    if (data instanceof ArrayBuffer) {
      if (this.callbacks.diagnostics) {
        this.counts.receivedFrames++;
        this.counts.receivedBytes += data.byteLength;
      }
      if (this.phase !== "ready" || this.interruptPending) return;
      if (!data.byteLength || data.byteLength % 2) {
        this.fail(
          "The server sent an invalid PCM frame.",
          "invalid_playback_frame",
        );
        return;
      }
      if (
        this.totalQueued + data.byteLength > maxPlaybackBytes ||
        this.queuedBytes.length >= maxPlaybackChunks
      ) {
        this.fail(
          "Browser playback could not keep up with the server.",
          "playback_backpressure",
        );
        return;
      }
      const first = !this.firstPacket && !this.queuedBytes.length && !this.playing;
      if (first || this.callbacks.diagnostics) {
        const receivedAt = performance.now();
        if (first && this.context)
          this.firstPacket = { receivedAt, contextTime: this.context.currentTime };
        if (this.callbacks.diagnostics) {
          this.lastChunkIntervalMs =
            this.lastPacketAt === undefined
              ? undefined
              : Math.round(receivedAt - this.lastPacketAt);
          this.lastChunkDurationMs = Math.round(
            (data.byteLength / (2 * playbackRate)) * 1_000,
          );
          this.lastPacketAt = receivedAt;
        }
      }
      this.queuedBytes.push(data.byteLength);
      this.totalQueued += data.byteLength;
      this.playback?.port.postMessage({ type: "audio", pcm: data }, [data]);
      return;
    }
    if (typeof data !== "string" || data.length > 128_000) {
      this.fail(
        "The server sent an invalid voice event.",
        "invalid_voice_event",
      );
      return;
    }
    let event: VoiceEvent;
    try {
      event = JSON.parse(data) as VoiceEvent;
      if (
        !event ||
        typeof event.type !== "string" ||
        !/^[a-z_]{1,48}$/.test(event.type)
      )
        throw new Error("Missing event type");
    } catch {
      this.fail(
        "The server sent a malformed voice event.",
        "invalid_voice_event",
      );
      return;
    }

    if (event.type === "pong") {
      const probe = this.connectionProbe;
      if (probe && event.id === probe.id) {
        this.connectionProbe = undefined;
        this.recordConnectionSample(
          performance.now() - probe.sentAt < slowConnectionRttMs
            ? "fast"
            : "slow",
        );
      }
      return;
    }
    if (event.type === "ready") {
      if (this.phase !== "connecting") return;
      if (
        event.input_sample_rate !== 16_000 ||
        event.output_sample_rate !== playbackRate
      ) {
        this.fail(
          "The server selected an unsupported audio format.",
          "unsupported_audio",
        );
        return;
      }
      clearTimeout(this.deadline);
      this.phase = "ready";
      this.beginRecording(event);
      this.setMuted(this.muted);
      this.callbacks.status(this.phase);
      this.setActivity("thinking");
      if (this.callbacks.connectionQuality) {
        this.callbacks.connectionQuality("checking");
        this.probeConnection();
      }
      this.callbacks.event({
        type: "browser_metrics",
        start_to_ready_ms: Math.round(performance.now() - this.startedAt),
      });
    }
    if (event.type === "speech_started" || event.type === "interrupted") {
      clearTimeout(this.turnDeadline);
      this.clearPlayback();
      this.speechStoppedAt = undefined;
      this.outputPending = false;
      this.setActivity("listening");
      if (event.type === "interrupted") {
        this.interruptPending = false;
        clearTimeout(this.interruptDeadline);
        if (this.interruptSentAt !== undefined) {
          this.callbacks.event({
            type: "browser_metrics",
            interrupt_ack_ms: Math.round(
              performance.now() - this.interruptSentAt,
            ),
          });
          this.interruptSentAt = undefined;
        }
      }
    }
    if (event.type === "speech_stopped") {
      this.speechStoppedAt = performance.now();
      this.setActivity("thinking");
      clearTimeout(this.turnDeadline);
      this.turnDeadline = setTimeout(() => {
        this.speechStoppedAt = undefined;
        this.outputPending = false;
        this.setActivity("listening");
        this.callbacks.event({ type: "notice", code: "response_timed_out" });
      }, startupTimeoutMs);
    }
    if (event.type === "output_started") {
      this.pendingPlaybackId = undefined;
      this.outputPending = true;
      this.lastPacketAt = undefined;
      this.playback?.port.postMessage({ type: "stream" });
      if (!this.playing) this.setActivity("thinking");
    }
    if (event.type === "output_finished") {
      clearTimeout(this.turnDeadline);
      this.outputPending = false;
      this.playback?.port.postMessage({ type: "drain" });
      const id = event.playback_id;
      if (
        this.reportPlaybackDrain &&
        !this.interruptPending &&
        typeof id === "number" &&
        Number.isSafeInteger(id) &&
        id > this.lastFinishedPlaybackId
      ) {
        this.lastFinishedPlaybackId = id;
        this.pendingPlaybackId = id;
        this.sendPlaybackDrained();
      }
      if (!this.playing && !this.totalQueued) this.setActivity("listening");
    }
    if (
      event.type === "notice" &&
      event.code !== "reply_delayed" &&
      event.code !== "demo_time_remaining" &&
      event.code !== "demo_ending" &&
      !this.playing &&
      !this.totalQueued
    ) {
      clearTimeout(this.turnDeadline);
      this.outputPending = false;
      this.setActivity("listening");
    }
    if (event.type === "auth_required") {
      if (!getToken)
        return this.fail(
          "The voice service returned an invalid session.",
          "unexpected_authentication",
        );
      void this.refreshAuth(getToken);
    }
    if (event.type === "auth_renewed" && this.renewal === "awaiting_ack") {
      this.renewal = "idle";
    }
    if (event.type === "error") {
      this.sawError = true;
      this.pendingPlaybackId = undefined;
      this.stopConnectionProbes();
    }
    this.callbacks.event(redactVoiceEvent(event) as VoiceEvent);
    if (event.type === "ended") {
      this.pendingPlaybackId = undefined;
      this.sawEnd = true;
      clearTimeout(this.deadline);
      clearTimeout(this.interruptDeadline);
      clearTimeout(this.turnDeadline);
      this.stopConnectionProbes();
      this.releaseMicrophone();
      this.phase = "ending";
      this.callbacks.status(this.phase);
      this.playback?.port.postMessage({ type: "drain" });
      if (!this.totalQueued) this.finishAfterPlayback();
      else this.deadline = setTimeout(() => this.finish(), endTimeoutMs);
    }
  }

  private finishAfterPlayback() {
    const context = this.context;
    const outputMs =
      ((context?.baseLatency ?? 0) + (context?.outputLatency ?? 0)) * 1_000;
    const remainingMs =
      this.lastRenderAt === undefined
        ? 0
        : this.lastRenderAt + outputMs - performance.now();
    if (remainingMs <= 0) this.finish();
    else
      this.deadline = setTimeout(
        () => this.finish(),
        Math.min(endTimeoutMs, remainingMs),
      );
  }

  private fail(message: string, code: string) {
    this.callbacks.event({
      type: "error",
      code,
      message: redactString(message),
    });
    this.finish(code);
  }

  private finish(reason?: string) {
    if (!this.sawEnd) this.callbacks.event({ type: "browser_ended", reason });
    this.callbacks.event({
      type: "browser_metrics",
      duration_ms: Math.round(performance.now() - this.startedAt),
    });
    this.phase = "ended";
    this.dispose();
    this.reportDiagnostics();
    this.callbacks.status(this.phase);
  }
}
