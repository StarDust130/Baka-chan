/* global AudioWorkletProcessor, currentFrame, registerProcessor, sampleRate */

const captureRate = 16000;
const playbackRate = 24000;
const captureSamples = 320;
const captureWindow = 8;
const playbackPreroll = 1440;
const playbackRecovery = 480;
const recoverySettleSeconds = 0.005;

class MicrophoneProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.muted = true;
    this.generation = 0;
    this.inFlight = 0;
    this.overrunReported = false;
    this.reset();
    this.port.onmessage = ({ data }) => {
      if (data.type === "ack") this.inFlight--;
      if (data.type === "mute") {
        this.muted = data.value;
        this.generation = data.generation;
        this.reset();
      }
    };
  }

  reset() {
    this.frame = new ArrayBuffer(captureSamples * 2);
    this.view = new DataView(this.frame);
    this.cursor = 0;
    this.nonzero = false;
    this.weight = 0;
    this.sum = 0;
  }

  process(inputs) {
    const samples = inputs[0]?.[0];
    if (!samples || this.muted) return true;
    // Average each output sample over its exact interval on the input timeline.
    const ratio = sampleRate / captureRate;
    for (const sample of samples) {
      const remaining = ratio - this.weight;
      const weight = Math.min(remaining, 1);
      this.sum += sample * weight;
      if (remaining > 1) {
        this.weight += 1;
        continue;
      }
      const value = Math.max(-1, Math.min(1, this.sum / ratio));
      const encoded = Math.trunc(value * (value < 0 ? 32768 : 32767));
      this.view.setInt16(this.cursor * 2, encoded, true);
      if (encoded !== 0) this.nonzero = true;
      this.cursor++;
      this.weight = 1 - weight;
      this.sum = sample * this.weight;
      if (this.cursor === captureSamples) {
        if (this.inFlight < captureWindow) {
          this.port.postMessage(
            {
              type: "pcm",
              pcm: this.frame,
              generation: this.generation,
              nonzero: this.nonzero,
            },
            [this.frame],
          );
          this.inFlight++;
          this.frame = new ArrayBuffer(captureSamples * 2);
          this.view = new DataView(this.frame);
          this.overrunReported = false;
        } else if (!this.overrunReported) {
          this.overrunReported = true;
          this.port.postMessage({
            type: "overrun",
            generation: this.generation,
          });
        }
        this.cursor = 0;
        this.nonzero = false;
      }
    }
    return true;
  }
}

class PlaybackProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.generation = 0;
    this.reset();
    this.port.onmessage = ({ data }) => {
      if (data.type === "clear") {
        this.generation = data.generation;
        this.reset();
        this.port.postMessage({ type: "cleared", generation: this.generation });
      }
      if (data.type === "stream") this.streaming = true;
      if (data.type === "drain") {
        this.streaming = false;
        this.draining = this.queued > 0;
        if (!this.queued) this.underrunFrames = 0;
      }
      if (data.type === "audio") {
        const view = new DataView(data.pcm);
        this.chunks.push(view);
        this.queued += view.byteLength / 2;
      }
    };
  }

  reset() {
    this.chunks = [];
    this.queued = 0;
    this.index = 0;
    this.fraction = 0;
    this.playing = false;
    this.streaming = false;
    this.draining = false;
    this.idleFrames = 0;
    this.underrunFrames = 0;
  }

  consume(count) {
    const consumed = Math.min(count, this.queued);
    this.queued -= consumed;
    this.index += consumed;
    while (this.chunks.length && this.index * 2 >= this.chunks[0].byteLength) {
      this.index -= this.chunks.shift().byteLength / 2;
      this.port.postMessage({ type: "ack", generation: this.generation });
    }
  }

  process(_inputs, outputs) {
    const output = outputs[0][0];
    if (!this.playing) {
      if (!this.queued) {
        if (this.underrunFrames) this.underrunFrames += output.length;
        return true;
      }
      // Keep the initial buffer, but resume promptly after a proven supply gap
      // so the browser does not add a second, full preroll in the middle of speech.
      const target = this.underrunFrames ? playbackRecovery : playbackPreroll;
      this.idleFrames += output.length;
      if (
        !this.draining &&
        ((this.underrunFrames && this.idleFrames <= recoverySettleSeconds * sampleRate) ||
          (this.queued < target && this.idleFrames < (target * sampleRate) / playbackRate))
      ) {
        if (this.underrunFrames) this.underrunFrames += output.length;
        return true;
      }
      this.playing = true;
      this.port.postMessage({
        type: "playing",
        generation: this.generation,
        frame: currentFrame,
        underrunFrames: this.underrunFrames,
        queuedSamples: this.queued,
      });
      this.underrunFrames = 0;
    }
    for (let i = 0; i < output.length; i++) {
      const chunk = this.chunks[0];
      if (!chunk) {
        this.playing = false;
        if (this.streaming) this.underrunFrames = output.length - i;
        this.draining = false;
        this.idleFrames = 0;
        this.fraction = 0;
        this.port.postMessage({ type: "idle", generation: this.generation });
        break;
      }
      const offset = this.index * 2;
      const current = chunk.getInt16(offset, true);
      const next =
        offset + 2 < chunk.byteLength
          ? chunk.getInt16(offset + 2, true)
          : (this.chunks[1]?.getInt16(0, true) ?? current);
      output[i] = (current + (next - current) * this.fraction) / 32768;
      this.fraction += playbackRate / sampleRate;
      const step = Math.floor(this.fraction);
      this.fraction -= step;
      this.consume(step);
    }
    return true;
  }
}

registerProcessor("baka-microphone", MicrophoneProcessor);
registerProcessor("baka-playback", PlaybackProcessor);
