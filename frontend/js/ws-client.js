// Resilient WebSocket client: jittered exponential backoff + Gemini session resumption.
const FINAL_CODES = new Set([1000, 1008, 1009]);

export class LiveSocket {
  constructor({ params, onEvent, onAudio, onState }) {
    this.params = params;
    this.onEvent = onEvent;
    this.onAudio = onAudio;
    this.onState = onState;
    this.resumeHandle = null;
    this.sessionId = "";
    this.attempt = 0;
    this.maxAttempts = 6;
    this.closedByUser = false;
    this.ws = null;
    this.stats = { outboundBinaryFrames: 0, outboundBinaryBytes: 0, inboundBinaryFrames: 0, inboundBinaryBytes: 0 };
  }

  url() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const q = new URLSearchParams(this.params);
    // Server-side resumption restores SPIN stage, context and cost; the Gemini handle rides along.
    if (this.sessionId) q.set("resume_session", this.sessionId);
    if (this.resumeHandle) q.set("resume", this.resumeHandle);
    return `${proto}://${location.host}/ws/live?${q.toString()}`;
  }

  connect() {
    this.onState("connecting");
    const ws = new WebSocket(this.url());
    ws.binaryType = "arraybuffer";
    ws.onopen = () => { this.attempt = 0; this.onState("open"); };
    ws.onmessage = (msg) => {
      if (typeof msg.data !== "string") {
        if (msg.data instanceof Blob) {
          msg.data.arrayBuffer().then((buf) => {
            this.stats.inboundBinaryFrames += 1;
            this.stats.inboundBinaryBytes += buf.byteLength;
            this.onAudio(buf);
          }).catch(() => {});
        } else {
          this.stats.inboundBinaryFrames += 1;
          this.stats.inboundBinaryBytes += msg.data.byteLength || 0;
          this.onAudio(msg.data);
        }
        return;
      }
      let event;
      try { event = JSON.parse(msg.data); } catch { return; }
      if (event.type === "resumption" && event.handle) this.resumeHandle = event.handle;
      if (event.type === "session" && event.session_id) this.sessionId = event.session_id;
      if (event.type === "session_end" && event.reason !== "server_shutdown") this.closedByUser = true;
      this.onEvent(event);
    };
    ws.onclose = (ev) => {
      this.onState("closed");
      if (this.closedByUser || FINAL_CODES.has(ev.code)) return;
      this.scheduleReconnect();
    };
    this.ws = ws;
  }

  scheduleReconnect() {
    if (this.attempt >= this.maxAttempts) { this.onState("failed"); return; }
    const base = Math.min(8000, 500 * 2 ** this.attempt);
    const delay = base * (0.7 + Math.random() * 0.6);
    this.attempt += 1;
    this.onState(`reconnecting in ${Math.round(delay / 100) / 10}s`);
    setTimeout(() => this.connect(), delay);
  }

  get open() { return this.ws && this.ws.readyState === WebSocket.OPEN; }

  getStats() { return { ...this.stats }; }

  send(obj) { if (this.open) this.ws.send(JSON.stringify(obj)); }

  sendBinary(buf) {
    if (!this.open || !buf) return;
    this.stats.outboundBinaryFrames += 1;
    this.stats.outboundBinaryBytes += buf.byteLength || 0;
    this.ws.send(buf);
  }

  close() {
    this.closedByUser = true;
    if (this.open) this.send({ type: "end" });
    if (this.ws) this.ws.close(1000);
  }
}
