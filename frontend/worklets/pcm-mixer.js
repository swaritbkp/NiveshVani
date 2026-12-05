// AudioWorklet: mixes input 0 (live mic, already high-passed at 85 Hz on the main thread)
// and input 1 (simulator WAVs + traffic) into 16 kHz mono 16-bit PCM micro-frames.
// Frames are 480 samples = 30 ms (inside the 20-40 ms window the Live API likes), and
// each frame also reports its RMS level for the Acoustic Presence Ring.
const FRAME_SAMPLES = 480;

class PcmMixer extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / 16000;
    this.frame = new Int16Array(FRAME_SAMPLES);
    this.filled = 0;
    this.pos = 0;
    this.acc = 0;
    this.count = 0;
    this.energy = 0;
  }

  process(inputs) {
    const mic = inputs[0] && inputs[0][0];
    const sim = inputs[1] && inputs[1][0];
    const len = (mic && mic.length) || (sim && sim.length) || 0;
    for (let i = 0; i < len; i += 1) {
      const sample = (mic ? mic[i] : 0) + (sim ? sim[i] : 0);
      this.acc += sample;
      this.count += 1;
      this.pos += 1;
      if (this.pos >= this.ratio) {
        this.pos -= this.ratio;
        const avg = Math.max(-1, Math.min(1, this.acc / this.count));
        this.frame[this.filled] = avg < 0 ? avg * 0x8000 : avg * 0x7fff;
        this.energy += avg * avg;
        this.filled += 1;
        this.acc = 0;
        this.count = 0;
        if (this.filled === FRAME_SAMPLES) this.flushFrame();
      }
    }
    return true;
  }

  flushFrame() {
    const out = this.frame.buffer.slice(0);
    this.port.postMessage(out, [out]);
    this.port.postMessage({ rms: Math.sqrt(this.energy / FRAME_SAMPLES) });
    this.filled = 0;
    this.energy = 0;
  }
}

registerProcessor("pcm-mixer", PcmMixer);
