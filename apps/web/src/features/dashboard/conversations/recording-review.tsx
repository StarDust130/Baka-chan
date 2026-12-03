import { AudioLines, Copy, Pause, Play, Volume2, VolumeX } from "lucide-react";
import { useCallback, useLayoutEffect, useMemo, useRef, useState } from "react";
import { conversationRequest } from "./conversation-api";
import type {
  ConversationDetails,
  GetToken,
  SignedPlayback,
  Transcript,
} from "./conversation-api";
import "./recording-review.css";

const WAVE_BARS = 160;
const MAX_RECORDING_BYTES = 32 * 1024 * 1024;

function clock(seconds: number) {
  if (!Number.isFinite(seconds) || seconds < 0) return "—";
  return `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
}

function authorizedMediaUrl(address: string) {
  const link = new URL(address);
  const isLocalHttp =
    link.protocol === "http:" &&
    ["localhost", "127.0.0.1", "[::1]"].includes(link.hostname);
  if (link.protocol !== "https:" && !isLocalHttp)
    throw new Error("Invalid recording URL.");
  return link;
}

async function audioBlob(
  url: string,
  signal: AbortSignal,
  mime: string | null,
) {
  const response = await fetch(url, {
    cache: "no-store",
    credentials: "omit",
    referrerPolicy: "no-referrer",
    signal,
  });
  const reader = response.body?.getReader();
  if (!response.ok || !reader) throw new Error("Recording download failed.");
  const chunks: ArrayBuffer[] = [];
  let bytes = 0;
  try {
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      bytes += chunk.value.byteLength;
      if (bytes > MAX_RECORDING_BYTES)
        throw new Error("Recording exceeds the playback limit.");
      chunks.push(Uint8Array.from(chunk.value).buffer);
    }
    return new Blob(chunks, {
      type: mime ?? response.headers.get("Content-Type") ?? "",
    });
  } finally {
    await reader.cancel().catch(() => {});
  }
}

async function waveform(blob: Blob) {
  // Review needs an envelope, so decode at a lower sample rate to bound PCM memory.
  const context = new OfflineAudioContext(1, 1, 8000);
  const decoded = await context.decodeAudioData(await blob.arrayBuffer());
  const peaks = Array.from({ length: WAVE_BARS }, () => 0);
  for (let channel = 0; channel < decoded.numberOfChannels; channel++) {
    const data = decoded.getChannelData(channel);
    for (let bar = 0; bar < WAVE_BARS; bar++) {
      const start = Math.floor((bar * data.length) / WAVE_BARS);
      const end = Math.floor(((bar + 1) * data.length) / WAVE_BARS);
      for (let sample = start; sample < end; sample++) {
        peaks[bar] = Math.max(peaks[bar], Math.abs(data[sample]));
      }
    }
  }
  return { peaks, duration: decoded.duration };
}

export function useRecordingReview() {
  const audio = useRef<HTMLAudioElement>(null);
  const bindAudio = useCallback((player: HTMLAudioElement | null) => {
    audio.current = player;
  }, []);
  const [position, setPosition] = useState(0);
  const [duration, setDuration] = useState(0);
  function seek(seconds: number) {
    const player = audio.current;
    if (!player || !duration || !Number.isFinite(seconds)) return;
    try {
      player.currentTime = Math.min(duration, Math.max(0, seconds));
      setPosition(player.currentTime);
    } catch {
      // Media with an unavailable seek range can still be played.
    }
  }
  return { bindAudio, position, setPosition, duration, setDuration, seek };
}

type Review = ReturnType<typeof useRecordingReview>;
type Playback = { src: string; expiresAt: number };

export function RecordingPlayer({
  call,
  apiBase,
  getToken,
  review,
}: {
  call: ConversationDetails;
  apiBase: string;
  getToken: GetToken;
  review: Review;
}) {
  const playable =
    call.recording_status === "available" ||
    call.recording_status === "partial";
  const [source, setSource] = useState<Playback | null>(null);
  const [peaks, setPeaks] = useState<number[] | null>(null);
  const [phase, setPhase] = useState<"idle" | "loading" | "waveform" | "ready">(
    "idle",
  );
  const [error, setError] = useState<string | null>(null);
  const [playing, setPlaying] = useState(false);
  const [buffering, setBuffering] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState(false);
  const downloadRequest = useRef<AbortController | null>(null);
  const [speed, setSpeed] = useState(1);
  const [volume, setVolume] = useState(1);
  const [muted, setMuted] = useState(false);
  const request = useRef<AbortController | null>(null);
  const objectUrl = useRef<string | null>(null);
  const resumeAt = useRef(0);
  const audio = useRef<HTMLAudioElement>(null);
  const { bindAudio, duration, position, setDuration, setPosition, seek } =
    review;

  useLayoutEffect(() => {
    const player = audio.current;
    bindAudio(player);
    return () => {
      bindAudio(null);
      request.current?.abort();
      downloadRequest.current?.abort();
      if (player) {
        player.pause();
        player.removeAttribute("src");
        player.load();
      }
      if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
      objectUrl.current = null;
    };
  }, [bindAudio, playable]);

  async function load(seekTo?: number) {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    const timeout = window.setTimeout(
      () => controller.abort("timeout"),
      30_000,
    );
    const player = audio.current;
    if (player) {
      resumeAt.current = seekTo ?? (player.currentTime || 0);
      player.pause();
    }
    setPlaying(false);
    setError(null);
    setPhase("loading");
    setPeaks(null);
    try {
      const signed = await conversationRequest<SignedPlayback>(
        apiBase,
        `/${encodeURIComponent(call.id)}/recording`,
        getToken,
        controller.signal,
      );
      const link = authorizedMediaUrl(signed.url);
      const expiresAt = Date.now() + Math.max(0, signed.expires_in) * 1000;
      let blob: Blob;
      try {
        const downloadSignal = AbortSignal.any([
          controller.signal,
          AbortSignal.timeout(20_000),
        ]);
        blob = await audioBlob(
          link.href,
          downloadSignal,
          call.recording_mime_type,
        );
      } catch {
        if (controller.signal.aborted) return;
        // Native media playback can still work if storage disallows cross-origin fetch.
        if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
        objectUrl.current = null;
        setSource({ src: link.href, expiresAt });
        setPhase("ready");
        return;
      }
      controller.signal.throwIfAborted();
      if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
      objectUrl.current = URL.createObjectURL(blob);
      setSource({ src: objectUrl.current, expiresAt: Infinity });
      setPhase("waveform");
      void waveform(blob)
        .then((result) => {
          if (!controller.signal.aborted) {
            setPeaks(result.peaks);
            setDuration(result.duration);
          }
        })
        .catch(() => {
          // Some browser/codec pairs can play media that Web Audio cannot decode.
        })
        .finally(() => {
          if (!controller.signal.aborted) setPhase("ready");
        });
    } catch (reason) {
      if (
        !controller.signal.aborted ||
        controller.signal.reason === "timeout"
      ) {
        setError(
          controller.signal.reason === "timeout"
            ? "Playback request timed out."
            : reason instanceof Error
              ? reason.message
              : "Could not load the recording.",
        );
        setPhase("idle");
      }
    } finally {
      window.clearTimeout(timeout);
    }
  }

  async function download() {
    if (downloadRequest.current) return;
    const controller = new AbortController();
    downloadRequest.current = controller;
    setDownloadError(false);
    setDownloading(true);
    try {
      const signed = await conversationRequest<SignedPlayback>(
        apiBase,
        `/${encodeURIComponent(call.id)}/recording`,
        getToken,
        AbortSignal.any([controller.signal, AbortSignal.timeout(15_000)]),
      );
      controller.signal.throwIfAborted();
      const link = authorizedMediaUrl(signed.url);
      link.searchParams.set("download", "");
      const anchor = document.createElement("a");
      anchor.href = link.href;
      anchor.download = "";
      anchor.referrerPolicy = "no-referrer";
      anchor.click();
    } catch {
      if (!controller.signal.aborted) setDownloadError(true);
    } finally {
      downloadRequest.current = null;
      if (!controller.signal.aborted) setDownloading(false);
    }
  }

  async function togglePlayback() {
    if (source && playing) {
      audio.current?.pause();
      return;
    }
    if (!source || Date.now() >= source.expiresAt) {
      await load();
      return;
    }
    const player = audio.current;
    if (!player) return;
    if (!player.paused) {
      player.pause();
      return;
    }
    if (player.ended) seek(0);
    try {
      await player.play();
    } catch (reason) {
      if (!(reason instanceof DOMException && reason.name === "AbortError")) {
        setError("Audio could not be played. Reload the recording to retry.");
      }
    }
  }

  function syncMetadata() {
    const player = audio.current;
    if (!player) return;
    player.playbackRate = speed;
    player.volume = volume;
    player.muted = muted;
    setDuration(
      Number.isFinite(player.duration)
        ? player.duration
        : (call.recording_duration_ms ?? 0) / 1000,
    );
    if (resumeAt.current > 0) {
      try {
        player.currentTime = resumeAt.current;
      } catch {
        /* The range may still be loading. */
      }
      resumeAt.current = 0;
    }
  }

  return (
    <section className="cr-panel cr-player" aria-label="Call recording">
      <div className="cr-heading">
        <h3>
          <AudioLines size={16} aria-hidden="true" /> Call recording
        </h3>
        {playable && (
          <button type="button" className="cr-button" disabled={downloading} onClick={() => void download()}>
            {downloading ? "Preparing download…" : "Download"}
          </button>
        )}
      </div>
      {downloadError && <p role="alert" className="cr-note">Could not download this recording. Try again.</p>}
      {buffering && playing && <p role="status" className="cr-note">Buffering audio…</p>}
      {playable ? (
        <>
          <audio
            ref={audio}
            src={source?.src}
            preload="metadata"
            onLoadedMetadata={syncMetadata}
            onDurationChange={() => {
              const value = audio.current?.duration;
              if (value && Number.isFinite(value)) setDuration(value);
            }}
            onPlay={() => setPlaying(true)}
            onWaiting={() => setBuffering(true)}
            onPlaying={() => setBuffering(false)}
            onPause={() => { setPlaying(false); setBuffering(false); }}
            onEnded={() => setPlaying(false)}
            onTimeUpdate={() => setPosition(audio.current?.currentTime ?? 0)}
            onError={() => {
              if (source)
                setError(
                  Date.now() >= source.expiresAt
                    ? "The playback link expired. Reload to continue."
                    : "Audio could not be played.",
                );
            }}
          />
          {!source ? (
            <div className="cr-load">
              <button
                type="button"
                className="cr-play"
                aria-label="Load recording"
                disabled={phase === "loading"}
                onClick={() => void load()}
              >
                <Play size={17} aria-hidden="true" />
              </button>
              <div>
                <strong>
                  {phase === "loading" ? "Loading audio…" : "Load audio"}
                </strong>
                <span>{clock((call.recording_duration_ms ?? NaN) / 1000)}</span>
              </div>
            </div>
          ) : (
            <>
              <div className="cr-wave">
                {peaks && (
                  <div className="cr-bars" aria-hidden="true">
                    {peaks.map((peak, index) => (
                      <i
                        key={index}
                        data-heard={index / peaks.length < position / duration}
                        style={{
                          height: `${Math.max(5, Math.min(100, peak * 115))}%`,
                        }}
                      />
                    ))}
                  </div>
                )}
                <input
                  className={peaks ? "cr-wave-seek" : "cr-basic-seek"}
                  type="range"
                  aria-label="Seek recording"
                  aria-valuetext={clock(position)}
                  min={0}
                  max={duration || 1}
                  step={0.01}
                  value={Math.min(position, duration)}
                  disabled={!duration || phase === "loading"}
                  onChange={(event) => {
                    const next = Number(event.target.value);
                    if (Date.now() >= source.expiresAt) {
                      void load(next);
                    } else seek(next);
                  }}
                />
              </div>
              <div className="cr-controls">
                <button
                  type="button"
                  className="cr-play"
                  aria-label={playing ? "Pause recording" : "Play recording"}
                  disabled={phase === "loading"}
                  onClick={() => void togglePlayback()}
                >
                  {playing ? (
                    <Pause size={17} aria-hidden="true" />
                  ) : (
                    <Play size={17} aria-hidden="true" />
                  )}
                </button>
                <span className="cr-time">
                  {clock(position)} / {duration ? clock(duration) : "—"}
                </span>
                <label className="cr-speed">
                  <span className="cr-sr">Playback speed</span>
                  <select
                    value={speed}
                    onChange={(event) => {
                      const next = Number(event.target.value);
                      if (audio.current) audio.current.playbackRate = next;
                      setSpeed(next);
                    }}
                  >
                    {[0.5, 0.75, 1, 1.25, 1.5, 2].map((rate) => (
                      <option value={rate} key={rate}>
                        {rate}×
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  type="button"
                  className="cr-mute"
                  aria-label={muted ? "Unmute recording" : "Mute recording"}
                  onClick={() => {
                    if (audio.current) audio.current.muted = !muted;
                    setMuted(!muted);
                  }}
                >
                  {muted || !volume ? (
                    <VolumeX size={17} aria-hidden="true" />
                  ) : (
                    <Volume2 size={17} aria-hidden="true" />
                  )}
                </button>
                <input
                  className="cr-volume"
                  type="range"
                  aria-label="Recording volume"
                  min={0}
                  max={1}
                  step={0.05}
                  value={muted ? 0 : volume}
                  onChange={(event) => {
                    const next = Number(event.target.value);
                    if (audio.current) {
                      audio.current.volume = next;
                      audio.current.muted = false;
                    }
                    setVolume(next);
                    setMuted(false);
                  }}
                />
              </div>
              {phase === "waveform" && (
                <p role="status" className="cr-note">
                  Preparing waveform…
                </p>
              )}
              {phase === "ready" && !peaks && (
                <p className="cr-note">
                  Waveform unavailable for this recording.
                </p>
              )}
            </>
          )}
          {call.recording_status === "partial" && (
            <p className="cr-note">
              Partial recording. Some conversation audio may be missing.
            </p>
          )}
          {error && (
            <div className="cr-notice" role="alert">
              {error}
              <button
                type="button"
                className="cr-button"
                onClick={() => void load()}
              >
                Reload audio
              </button>
            </div>
          )}
        </>
      ) : (
        <p className="cr-note">
          {call.recording_status === "pending"
            ? "The recording is processing. Refresh the call details to check again."
            : "No playable recording is available for this call."}
        </p>
      )}
    </section>
  );
}

function speakerName(speaker: string) {
  if (speaker === "assistant") return "Agent";
  if (speaker === "user") return "Caller";
  return speaker.slice(0, 1).toUpperCase() + speaker.slice(1);
}

function cue(item: Transcript, duration: number) {
  const { recording_start_ms: start, recording_end_ms: end } = item;
  if (
    typeof start !== "number" ||
    typeof end !== "number" ||
    !Number.isFinite(start) ||
    !Number.isFinite(end) ||
    start < 0 ||
    end <= start ||
    end > duration * 1000
  )
    return null;
  return { start: start / 1000, end: end / 1000 };
}

export function TranscriptPanel({
  call,
  review,
}: {
  call: ConversationDetails;
  review: Review;
}) {
  const [copy, setCopy] = useState<"idle" | "copied" | "error">("idle");
  const items = useMemo(
    () => [...call.transcripts].sort((a, b) => a.sequence - b.sequence),
    [call.transcripts],
  );
  const start = Date.parse(call.connected_at ?? call.started_at);
  const playable =
    call.recording_status === "available" ||
    call.recording_status === "partial";
  const duration = playable
    ? review.duration || (call.recording_duration_ms ?? 0) / 1000
    : 0;
  const cues = useMemo(
    () => items.map((item) => cue(item, duration)),
    [items, duration],
  );
  const current = review.duration
    ? cues.findLastIndex(
        (range) =>
          range !== null &&
          range.start <= review.position &&
          review.position < range.end,
      )
    : -1;
  const hasCues = cues.some(Boolean);
  const observedTime = (item: Transcript) =>
    item.timestamp ? clock((Date.parse(item.timestamp) - start) / 1000) : "—";

  async function copyTranscript() {
    try {
      await navigator.clipboard.writeText(
        items
          .map(
            (item) =>
              `[${observedTime(item)}] ${speakerName(item.speaker)}${item.delivery && item.delivery !== "delivered" ? ` (${item.delivery})` : ""}: ${item.text}`,
          )
          .join("\n\n"),
      );
      setCopy("copied");
    } catch {
      setCopy("error");
    }
  }

  return (
    <section
      className="cr-panel cr-transcript"
      aria-label="Conversation transcript"
    >
      <div className="cr-heading">
        <h3>Conversation transcript</h3>
        <button
          type="button"
          className="cr-button"
          disabled={!items.length}
          onClick={() => void copyTranscript()}
        >
          <Copy size={14} aria-hidden="true" />
          {copy === "copied" ? "Copied" : "Copy transcript"}
        </button>
      </div>
      {items.length > 0 && !hasCues && (
        <p className="cr-note">
          Playback timestamps are unavailable. Times shown are relative to the
          call.
        </p>
      )}
      {(!call.transcript_complete || call.content_truncated) && (
        <p className="cr-note">
          {call.content_truncated
            ? "Some captured content was truncated."
            : "Transcript completeness is unconfirmed."}
        </p>
      )}
      {copy === "error" && (
        <p className="cr-note" role="alert">
          Could not copy. You can select and copy the text manually.
        </p>
      )}
      {!items.length ? (
        <p className="cr-note">No messages were captured for this call.</p>
      ) : (
        <ol className="cr-messages">
          {items.map((item, index) => {
            const range = cues[index];
            const speaker = speakerName(item.speaker);
            return (
              <li
                key={`${item.sequence}-${index}`}
                data-speaker={item.speaker}
                aria-current={index === current ? "true" : undefined}
              >
                <div className="cr-message-meta">
                  <strong>{speaker}</strong>
                  {range ? (
                    <button
                      className="cr-jump"
                      type="button"
                      aria-label={`Seek to ${speaker} at ${clock(range.start)}`}
                      disabled={!review.duration}
                      onClick={() => review.seek(range.start)}
                    >
                      <Play size={11} aria-hidden="true" />
                      {clock(range.start)}
                    </button>
                  ) : (
                    <time>{observedTime(item)}</time>
                  )}
                  {item.transcription_status === "unreliable" && (
                    <span>Transcription uncertain</span>
                  )}
                  {item.delivery && item.delivery !== "delivered" && (
                    <span>{speakerName(item.delivery)}</span>
                  )}
                </div>
                <p dir="auto">{item.text}</p>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
