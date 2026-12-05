// Latency Waterfall HUD (Tab 1): Net RTT · Model TTFA · Tool/FastPath · Barge-in Flush.
// Net RTT and the browser-side flush are also posted as PII-free samples to /metrics.
import { $ } from "./ui-kit.js";

const last = { rtt: null, ttfa: null, tool: null, fast: null, flush: null };
let pingAt = 0;
let pingTimer = null;

function fmt(ms) { return typeof ms === "number" ? `${ms < 10 ? ms.toFixed(1) : Math.round(ms)} ms` : "—"; }

function paint() {
  $("wf-rtt").textContent = fmt(last.rtt);
  $("wf-ttfa").textContent = fmt(last.ttfa);
  $("wf-tool").textContent = `${fmt(last.tool)} / ${fmt(last.fast)}`;
  $("wf-flush").textContent = fmt(last.flush);
  const worst = Math.max(1, ...Object.values(last).filter((v) => typeof v === "number"));
  for (const [id, v] of [["rtt", last.rtt], ["ttfa", last.ttfa], ["tool", last.tool ?? last.fast], ["flush", last.flush]]) {
    $(`wf-${id}-bar`).style.width = `${typeof v === "number" ? Math.max(2, (v / worst) * 100) : 0}%`;
  }
}

function sample(metric, valueMs) {
  const body = JSON.stringify({ event: "latency_sample", metric, value_ms: Math.min(60000, Math.max(0, valueMs)) });
  fetch("/api/ui/telemetry", { method: "POST", headers: { "content-type": "application/json" }, body }).catch(() => {});
}

export const latency = {
  startPings(send) {
    clearInterval(pingTimer);
    const ping = () => { pingAt = performance.now(); send({ type: "ping" }); };
    ping();
    pingTimer = setInterval(ping, 5000);
  },
  stop() { clearInterval(pingTimer); pingTimer = null; },
  pong() {
    if (!pingAt) return;
    last.rtt = Math.round((performance.now() - pingAt) * 10) / 10;
    pingAt = 0;
    sample("net_rtt_ms", last.rtt);
    paint();
  },
  ttfa(ms) { if (typeof ms === "number") { last.ttfa = ms; paint(); } },
  action(ev) {
    if (typeof ev.latency_ms !== "number" || ev.tool === "prewarm") return;
    if (ev.tool === "fastpath") last.fast = ev.latency_ms; else last.tool = ev.latency_ms;
    paint();
  },
  flush(ms) { last.flush = ms; sample("barge_in_flush_ms", ms); paint(); },
  reset() { for (const k of Object.keys(last)) last[k] = null; paint(); },
};
