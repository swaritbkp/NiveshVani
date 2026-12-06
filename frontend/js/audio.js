// Audio pipeline: mic (85 Hz high-pass) + simulator -> AudioWorklet mixer -> 16 kHz PCM
// micro-frames (30 ms), and 24 kHz coach playback with a click-free barge-in flush.
export const HIGHPASS_HZ = 85;
const RAMP_S = 0.005; // 5 ms gain ramp: no click when the coach is cut off
const MIC_TIMEOUT_MS = 4000;
export const SIM_FILES = {
  1: "/sim/beat1_goal_punjabi.wav",
  2: "/sim/beat2_objection_fd.wav",
  3: "/sim/beat3_pms_escalation.wav",
  4: "/sim/beat4_sip_confirm.wav",
  traffic: "/sim/ambient_ludhiana_traffic.wav",
};

export class AudioEngine {
  constructor(onPcm, onLevel = () => {}) {
    this.onPcm = onPcm;
    this.onLevel = onLevel;
    this.ctx = null;
    this.buffers = new Map();
    this.playing = [];
    this.playHead = 0;
    this.traffic = null;
    this.micStream = null;
    this.sink = null;
    this.nullGain = null;
    this.stats = { outboundFrames: 0, outboundBytes: 0, inboundFrames: 0, inboundBytes: 0, lastRms: 0 };
  }

  async ensureRunning() {
    if (this.ctx && this.ctx.state === "suspended") {
      await this.ctx.resume().catch(() => {});
    }
  }

  async init({ useMic }) {
    this.ctx = new AudioContext();
    await this.ensureRunning();
    await this.ctx.audioWorklet.addModule("/worklets/pcm-mixer.js");
    this.mixer = new AudioWorkletNode(this.ctx, "pcm-mixer", {
      numberOfInputs: 2,
      numberOfOutputs: 1,
      outputChannelCount: [1],
      channelCount: 1,
      channelCountMode: "explicit",
    });
    this.mixer.port.onmessage = (e) => {
      if (e.data instanceof ArrayBuffer) {
        this.stats.outboundFrames += 1;
        this.stats.outboundBytes += e.data.byteLength;
        this.onPcm(e.data);
      } else if (e.data && typeof e.data.rms === "number") {
        this.stats.lastRms = e.data.rms;
        this.onLevel(e.data.rms);
      }
    };
    this.coachGain = this.ctx.createGain(); // every coach source plays through this gain
    this.coachGain.gain.value = 1.0;
    this.coachGain.connect(this.ctx.destination);
    // Silent sink keeps the AudioWorkletNode in Chromium/Edge's active render graph.
    this.sink = this.ctx.createGain();
    this.sink.gain.value = 0;
    this.mixer.connect(this.sink).connect(this.ctx.destination);
    this.simBus = this.ctx.createGain();
    this.simBus.connect(this.mixer, 0, 1);
    this.monitor = this.ctx.createGain();
    this.monitor.gain.value = 0.5; // presenter hears the simulated client; AEC removes it from the mic
    this.simBus.connect(this.monitor).connect(this.ctx.destination);
    let micOk = false;
    if (useMic && navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
      try {
        const stream = await Promise.race([
          navigator.mediaDevices.getUserMedia({
            audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
          }),
          new Promise((_, reject) => setTimeout(() => reject(new Error("mic_timeout")), MIC_TIMEOUT_MS)),
        ]);
        this.micStream = stream;
        // Mic branch only: an 85 Hz high-pass removes fan, traffic and handling rumble.
        // The simulator bus (input 1) and the no-mic null source stay unfiltered.
        this.highpass = this.ctx.createBiquadFilter();
        this.highpass.type = "highpass";
        this.highpass.frequency.value = HIGHPASS_HZ;
        this.ctx.createMediaStreamSource(this.micStream).connect(this.highpass).connect(this.mixer, 0, 0);
        micOk = true;
      } catch { micOk = false; }
    }
    if (!micOk) {
      // No-Mic Judge Mode: a silent zero-gain source keeps mixer input 0 fed, so 16 kHz
      // PCM frames keep streaming and the simulator WAVs on input 1 are heard by the server.
      this.nullSource = this.ctx.createConstantSource();
      this.nullGain = this.ctx.createGain();
      this.nullGain.gain.value = 0;
      this.nullSource.connect(this.nullGain).connect(this.mixer, 0, 0);
      this.nullSource.start();
    }
    return micOk;
  }

  getTelemetry() {
    return {
      ...this.stats,
      sampleRate: this.ctx ? this.ctx.sampleRate : 0,
      state: this.ctx ? this.ctx.state : "closed",
      coachPlaying: this.playing.length > 0,
    };
  }

  async load(key) {
    if (this.buffers.has(key)) return this.buffers.get(key);
    const resp = await fetch(SIM_FILES[key]);
    if (!resp.ok) throw new Error(`missing ${SIM_FILES[key]}`);
    const buf = await this.ctx.decodeAudioData(await resp.arrayBuffer());
    this.buffers.set(key, buf);
    return buf;
  }

  async playBeat(beat) {
    await this.ensureRunning();
    const buf = await this.load(beat);
    const src = this.ctx.createBufferSource();
    src.buffer = buf;
    src.connect(this.simBus);
    src.start();
    return buf.duration;
  }

  async toggleTraffic() {
    await this.ensureRunning();
    if (this.traffic) { this.traffic.stop(); this.traffic = null; return false; }
    const buf = await this.load("traffic");
    const src = this.ctx.createBufferSource();
    const gain = this.ctx.createGain();
    gain.gain.value = 0.35;
    src.buffer = buf;
    src.loop = true;
    src.connect(gain).connect(this.simBus);
    src.start();
    this.traffic = src;
    return true;
  }

  async playCoachPcm(data) {
    if (!this.ctx || !data) return;
    const arrayBuffer = data instanceof Blob ? await data.arrayBuffer() : data;
    if (!arrayBuffer || arrayBuffer.byteLength < 2) return;
    await this.ensureRunning();
    if (!this.ctx || !this.coachGain) return;
    const pcm = new Int16Array(arrayBuffer);
    const audio = this.ctx.createBuffer(1, pcm.length, 24000);
    const ch = audio.getChannelData(0);
    for (let i = 0; i < pcm.length; i += 1) ch[i] = pcm[i] / 0x8000;
    const src = this.ctx.createBufferSource();
    src.buffer = audio;
    src.connect(this.coachGain);
    const startAt = Math.max(this.ctx.currentTime, this.playHead);
    src.start(startAt);
    this.playHead = startAt + audio.duration;
    this.stats.inboundFrames += 1;
    this.stats.inboundBytes += arrayBuffer.byteLength;
    this.playing.push(src);
    src.onended = () => { this.playing = this.playing.filter((s) => s !== src); };
  }

  // Barge-in: ramp the active coach gain down over 5 ms and stop queued sources cleanly,
  // while immediately wiring a fresh unity gain node so the next turn never clips or mutes.
  flush() {
    const t0 = performance.now();
    if (!this.ctx || !this.coachGain) { this.playing = []; this.playHead = 0; return 0; }
    const now = this.ctx.currentTime;
    const oldGain = this.coachGain;
    const g = oldGain.gain;
    g.cancelScheduledValues(now);
    g.setValueAtTime(g.value, now);
    g.linearRampToValueAtTime(0, now + RAMP_S);
    for (const src of this.playing) { try { src.stop(now + RAMP_S + 0.002); } catch { /* already stopped */ } }
    setTimeout(() => { try { oldGain.disconnect(); } catch { /* already disconnected */ } }, 30);
    this.playing = [];
    this.playHead = 0;
    this.coachGain = this.ctx.createGain();
    this.coachGain.gain.value = 1.0;
    this.coachGain.connect(this.ctx.destination);
    return Math.round((performance.now() - t0 + RAMP_S * 1000) * 100) / 100;
  }

  async close() {
    this.flush();
    if (this.micStream) this.micStream.getTracks().forEach((t) => t.stop());
    if (this.nullSource) { try { this.nullSource.stop(); } catch { /* already stopped */ } }
    if (this.ctx) await this.ctx.close();
    this.ctx = null;
  }
}
