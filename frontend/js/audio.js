// Audio pipeline: mic + simulator -> AudioWorklet mixer -> 16 kHz PCM frames,
// and 24 kHz PCM playback of the coach voice with instant barge-in flush.
export const SIM_FILES = {
  1: "/sim/beat1_goal_punjabi.wav",
  2: "/sim/beat2_objection_fd.wav",
  3: "/sim/beat3_pms_escalation.wav",
  4: "/sim/beat4_sip_confirm.wav",
  traffic: "/sim/ambient_ludhiana_traffic.wav",
};

export class AudioEngine {
  constructor(onPcm) {
    this.onPcm = onPcm;
    this.ctx = null;
    this.buffers = new Map();
    this.playing = [];
    this.playHead = 0;
    this.traffic = null;
    this.micStream = null;
  }

  async init({ useMic }) {
    this.ctx = new AudioContext();
    await this.ctx.audioWorklet.addModule("/worklets/pcm-mixer.js");
    this.mixer = new AudioWorkletNode(this.ctx, "pcm-mixer", { numberOfInputs: 2, numberOfOutputs: 1 });
    this.mixer.port.onmessage = (e) => this.onPcm(e.data);
    const sink = this.ctx.createGain(); // silent sink keeps the worklet in the render graph
    sink.gain.value = 0;
    this.mixer.connect(sink).connect(this.ctx.destination);
    this.simBus = this.ctx.createGain();
    this.simBus.connect(this.mixer, 0, 1);
    this.monitor = this.ctx.createGain();
    this.monitor.gain.value = 0.5; // presenter hears the simulated client; AEC removes it from the mic
    this.simBus.connect(this.monitor).connect(this.ctx.destination);
    let micOk = false;
    if (useMic && navigator.mediaDevices) {
      try {
        this.micStream = await navigator.mediaDevices.getUserMedia({
          audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        });
        this.ctx.createMediaStreamSource(this.micStream).connect(this.mixer, 0, 0);
        micOk = true;
      } catch { micOk = false; }
    }
    if (!micOk) {
      // No-Mic Judge Mode: a silent zero-gain source keeps mixer input 0 fed, so 16 kHz
      // PCM frames keep streaming and the simulator WAVs on input 1 are heard by the server.
      this.nullSource = this.ctx.createConstantSource();
      const silent = this.ctx.createGain();
      silent.gain.value = 0;
      this.nullSource.connect(silent).connect(this.mixer, 0, 0);
      this.nullSource.start();
    }
    return micOk;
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
    const buf = await this.load(beat);
    const src = this.ctx.createBufferSource();
    src.buffer = buf;
    src.connect(this.simBus);
    src.start();
    return buf.duration;
  }

  async toggleTraffic() {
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

  playCoachPcm(arrayBuffer) {
    if (!this.ctx) return;
    const pcm = new Int16Array(arrayBuffer);
    const audio = this.ctx.createBuffer(1, pcm.length, 24000);
    const ch = audio.getChannelData(0);
    for (let i = 0; i < pcm.length; i += 1) ch[i] = pcm[i] / 0x8000;
    const src = this.ctx.createBufferSource();
    src.buffer = audio;
    src.connect(this.ctx.destination);
    const startAt = Math.max(this.ctx.currentTime, this.playHead);
    src.start(startAt);
    this.playHead = startAt + audio.duration;
    this.playing.push(src);
    src.onended = () => { this.playing = this.playing.filter((s) => s !== src); };
  }

  flush() {
    for (const src of this.playing) { try { src.stop(); } catch { /* already stopped */ } }
    this.playing = [];
    this.playHead = 0;
  }

  async close() {
    this.flush();
    if (this.micStream) this.micStream.getTracks().forEach((t) => t.stop());
    if (this.nullSource) { try { this.nullSource.stop(); } catch { /* already stopped */ } }
    if (this.ctx) await this.ctx.close();
    this.ctx = null;
  }
}
