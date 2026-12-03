type Recording = {
  blob: Blob;
  durationMs: number;
  partial: boolean;
};

export type RecordingStatus =
  "recording" | "saving" | "saved" | "partial" | "unavailable" | "failed";

const maxRecordingBytes = 32 * 1024 * 1024;
const recordingFormats = [
  "audio/webm;codecs=opus",
  "audio/ogg;codecs=opus",
  "audio/mp4",
];

export class CallRecording {
  private readonly chunks: Blob[] = [];
  private readonly started: number;
  readonly finished: Promise<Recording | null>;
  private finish!: (recording: Recording | null) => void;
  private bytes = 0;
  private stoppedAt?: number;
  private partial = false;
  private timer?: ReturnType<typeof setTimeout>;
  private closed = false;
  private onCaptureStopped?: () => void;

  static start(
    context: AudioContext,
    microphone: AudioNode,
    playback: AudioNode,
    onCaptureStopped: () => void,
  ): CallRecording | undefined {
    if (typeof MediaRecorder === "undefined") return;
    let mix: MediaStreamAudioDestinationNode | undefined;
    try {
      const mimeType = recordingFormats.find((format) =>
        MediaRecorder.isTypeSupported(format),
      );
      if (!mimeType) return;
      mix = context.createMediaStreamDestination();
      mix.channelCount = 1;
      const input = context.createGain();
      // Give two simultaneous full-scale inputs room in the recording mix.
      input.gain.value = 0.5;
      const recorder = new MediaRecorder(mix.stream, {
        mimeType,
        audioBitsPerSecond: 48_000,
      });
      const recording = new CallRecording(
        mix, input, microphone, playback, recorder,
      );
      try {
        input.connect(mix);
        microphone.connect(input);
        playback.connect(input);
        recorder.start(1_000);
      } catch (error) {
        recording.complete(false);
        throw error;
      }
      recording.onCaptureStopped = onCaptureStopped;
      return recording;
    } catch {
      mix?.stream.getTracks().forEach((track) => track.stop());
    }
  }

  private constructor(
    private readonly mix: MediaStreamAudioDestinationNode,
    private readonly input: GainNode,
    private readonly microphone: AudioNode,
    private readonly playback: AudioNode,
    private readonly recorder: MediaRecorder,
  ) {
    this.started = mix.context.currentTime;
    this.finished = new Promise((resolve) => {
      this.finish = resolve;
    });
    recorder.ondataavailable = ({ data }) => {
      if (this.closed || !data.size) return;
      if (this.bytes + data.size > maxRecordingBytes) {
        this.complete(false);
        return;
      }
      this.bytes += data.size;
      this.chunks.push(data);
    };
    recorder.onerror = () => {
      this.partial = true;
      // The recorder can still deliver its final chunk after an error.
      void this.stop();
    };
    recorder.onstop = () => this.complete(true);
  }

  stop(): Promise<Recording | null> {
    if (this.closed || this.stoppedAt !== undefined) return this.finished;
    this.stoppedAt = this.mix.context.currentTime;
    this.timer = setTimeout(() => this.complete(false), 3_000);
    try {
      if (this.recorder.state !== "inactive") this.recorder.stop();
    } catch {
      this.complete(false);
    }
    this.notifyStopped();
    return this.finished;
  }

  private notifyStopped() {
    const notify = this.onCaptureStopped;
    this.onCaptureStopped = undefined;
    notify?.();
  }

  private complete(success: boolean) {
    if (this.closed) return;
    this.closed = true;
    clearTimeout(this.timer);
    this.recorder.ondataavailable =
      this.recorder.onstop =
      this.recorder.onerror =
        null;
    try {
      if (this.recorder.state !== "inactive") this.recorder.stop();
    } catch {
      // Releasing the graph still stops all recording inputs.
    }
    for (const node of [this.microphone, this.playback]) {
      try {
        node.disconnect(this.input);
      } catch {
        // The voice connection may already have disconnected this node.
      }
    }
    this.input.disconnect();
    this.mix.stream.getTracks().forEach((track) => track.stop());
    const recording =
      success && this.bytes > 0
        ? {
            blob: new Blob(this.chunks, { type: this.recorder.mimeType }),
            durationMs: Math.round(
              ((this.stoppedAt ?? this.mix.context.currentTime) -
                this.started) *
                1_000,
            ),
            partial: this.partial || this.stoppedAt === undefined,
          }
        : null;
    this.chunks.length = 0;
    this.notifyStopped();
    this.finish(recording);
  }
}

async function recordingToken(getToken: () => Promise<string | null>) {
  let deadline: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([
      getToken(),
      new Promise<never>((_, reject) => {
        deadline = setTimeout(() => reject(new Error("Recording sign-in timed out")), 5_000);
      }),
    ]);
  } finally {
    clearTimeout(deadline);
  }
}

export async function uploadCallRecording(
  apiBase: string,
  id: string,
  recording: Recording,
  getToken: () => Promise<string | null>,
): Promise<"saved" | "partial" | "failed"> {
  const url = new URL(
    `${apiBase.replace(/\/+$/, "")}/api/v1/conversations/${id}/recording`,
  );
  url.searchParams.set("duration_ms", String(recording.durationMs));
  url.searchParams.set("partial", String(recording.partial));

  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      const token = await recordingToken(getToken);
      if (!token) return "failed";
      const response = await fetch(url, {
        method: "PUT",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": recording.blob.type,
        },
        body: recording.blob,
        signal: AbortSignal.timeout(75_000),
      });
      if (response.ok) {
        const metadata = (await response.json()) as {
          recording_status?: unknown;
          recording_size?: unknown;
          recording_mime_type?: unknown;
          recording_duration_ms?: unknown;
        } | null;
        if (
          metadata?.recording_size === recording.blob.size &&
          metadata.recording_mime_type === recording.blob.type.split(";", 1)[0] &&
          metadata.recording_duration_ms === recording.durationMs
        ) {
          if (metadata.recording_status === "available") return "saved";
          if (metadata.recording_status === "partial") return "partial";
        }
      } else if (response.status < 500 && ![401, 404, 408, 429].includes(response.status)) {
        return "failed";
      }
    } catch {
      // The same conversation and payload can safely retry a lost response.
    }
    if (attempt < 2)
      await new Promise((resolve) => setTimeout(resolve, (attempt + 1) * 750));
  }
  return "failed";
}

export async function reportRecordingUnavailable(
  apiBase: string,
  id: string,
  status: "failed" | "unavailable",
  getToken: () => Promise<string | null>,
): Promise<void> {
  try {
    const token = await recordingToken(getToken);
    if (!token) return;
    await fetch(
      `${apiBase.replace(/\/+$/, "")}/api/v1/conversations/${id}/recording/status`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ status }),
        signal: AbortSignal.timeout(5_000),
      },
    );
  } catch {
    // Reporting a local failure is best effort.
  }
}
