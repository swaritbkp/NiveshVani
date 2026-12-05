// Acoustic Presence Ring: one calm signal of what the coach is doing, driven by mic RMS.
// idle (Slate) · flowing (Deep Forest, someone is speaking) · whisper (Warm Amber, the coach
// just spoke) · guardrail (Muted Terracotta, a compliance or guardrail flag fired).
import { $ } from "./ui-kit.js";

const HOLD_MS = { whisper: 3000, guardrail: 4000 };
const SPEAKING_RMS = 0.02;
const LABEL = { idle: "idle", flowing: "listening", whisper: "coach whisper", guardrail: "guardrail" };
const held = { whisper: 0, guardrail: 0 };
let level = 0;

function paint() {
  const ring = $("presence-ring");
  if (!ring) return;
  const now = performance.now();
  const state = now < held.guardrail ? "guardrail"
    : now < held.whisper ? "whisper"
    : level > SPEAKING_RMS ? "flowing" : "idle";
  if (ring.dataset.state !== state) {
    ring.dataset.state = state;
    ring.setAttribute("aria-label", `Coach presence: ${LABEL[state]}`);
    $("presence-label").textContent = LABEL[state];
  }
  ring.style.setProperty("--level", Math.min(1, level * 8).toFixed(3));
}

export const presence = {
  level(rms) { level = level * 0.6 + Number(rms || 0) * 0.4; paint(); },
  onEvent(ev) {
    const now = performance.now();
    if (ev.type === "whisper" && ev.text) held.whisper = now + HOLD_MS.whisper;
    if (ev.type === "compliance_flag" || ev.type === "guardrail") held.guardrail = now + HOLD_MS.guardrail;
    if (ev.type === "whisper" || ev.type === "compliance_flag" || ev.type === "guardrail") {
      paint();
      setTimeout(paint, HOLD_MS.guardrail + 50);
    }
  },
  reset() { level = 0; held.whisper = 0; held.guardrail = 0; paint(); },
};
