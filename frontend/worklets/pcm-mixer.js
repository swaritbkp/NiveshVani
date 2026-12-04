// AudioWorklet: mixes input 0 (live mic) and input 1 (simulator WAVs + traffic)
// into 16 kHz mono 16-bit PCM and posts 100 ms frames to the main thread.
class PcmMixer extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / 16000;
    this.frame = new Int16Array(1600);
    this.filled = 0;
    this.pos = 0;
    this.acc = 0;
    this.count = 0;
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
        this.filled += 1;
        this.acc = 0;
        this.count = 0;
        if (this.filled === this.frame.length) {
          const out = this.frame.buffer.slice(0);
          this.port.postMessage(out, [out]);
          this.filled = 0;
        }
      }
    }
    return true;
  }
}

registerProcessor("pcm-mixer", PcmMixer);
