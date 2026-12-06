// Acoustic Presence Ring + 5-bar RMS meter: calm real-time telemetry of what the coach
// and audio stream are doing.
// idle (Slate) · flowing (Emerald) · whisper (Gold) · guardrail (Crimson).
import { $ } from "./ui-kit.js";

const HOLD_MS = { whisper: 3000, guardrail: 4000, barge: 2200 };
const SPEAKING_RMS = 0.015;
const LABEL = {
  idle: "Idle",
  flowing: "Streaming Audio",
  whisper: "Coach Speaking",
  guardrail: "Guardrail",
};
const BAR_WEIGHTS = [0.55, 0.85, 1.0, 0.8, 0.5];
const held = { whisper: 0, guardrail: 0, barge: 0 };
let level = 0;

function paintBars(norm, state) {
  const meter = $("audio-meter");
  if (!meter) return;
  meter.dataset.state = state;
  const bars = meter.querySelectorAll(".meter-bar");
  const floor = state === "idle" ? 0.18 : 0.25;
  bars.forEach((bar, i) => {
    const weight = BAR_WEIGHTS[i % BAR_WEIGHTS.length];
    const scale = state === "whisper"
      ? Math.max(0.38, Math.min(1, 0.55 + norm * 0.45 * weight))
      : Math.max(floor, Math.min(1, floor + norm * weight));
    bar.style.transform = `scaleY(${scale.toFixed(2)})`;
  });
}

function paint() {
  const ring = $("presence-ring");
  if (!ring) return;
  const now = performance.now();
  const state = now < held.guardrail ? "guardrail"
    : now < held.whisper ? "whisper"
    : level > SPEAKING_RMS ? "flowing" : "idle";
  const labelText = now < held.barge && state !== "guardrail" ? "Barge-In Flushed" : LABEL[state];
  if (ring.dataset.state !== state || $("presence-label").textContent !== labelText) {
    ring.dataset.state = state;
    ring.setAttribute("aria-label", `Coach presence: ${labelText}`);
    $("presence-label").textContent = labelText;
  }
  const norm = Math.min(1, level * 9);
  ring.style.setProperty("--level", norm.toFixed(3));
  paintBars(norm, state);
}

export const presence = {
  level(rms) { level = level * 0.55 + Number(rms || 0) * 0.45; paint(); },
  onEvent(ev) {
    const now = performance.now();
    if (ev.type === "whisper" && ev.text) held.whisper = now + HOLD_MS.whisper;
    if (ev.type === "barge_in") held.barge = now + HOLD_MS.barge;
    if (ev.type === "compliance_flag" || ev.type === "guardrail") held.guardrail = now + HOLD_MS.guardrail;
    if (ev.type === "whisper" || ev.type === "barge_in" || ev.type === "compliance_flag" || ev.type === "guardrail") {
      paint();
      setTimeout(paint, HOLD_MS.guardrail + 50);
    }
  },
  reset() { level = 0; held.whisper = 0; held.guardrail = 0; held.barge = 0; paint(); },
};
