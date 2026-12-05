// Distributor controls on Tab 1: coaching intensity (Silent | Balanced | Active), Useful / Skip
// on the last whisper, four silent Quick-Capture chips, and the Closure Readiness ladder.
// Frames go over the live WebSocket as {type: "controls", ...}; nothing here speaks aloud.
// All DOM writes use textContent; the capture note is scrubbed on the server before storage.
import { $, toast } from "./ui-kit.js";
import { clearReadyPlan, setReadyPlan } from "./fairness.js";

let getSocket = () => null;
let intensity = "balanced";
let lastTrigger = "";
const LADDER = { goal: "goal", empathy: "objection", closure: "plan" };
const SKIP_NOTE = "Skipped. That nudge stays quiet until the client's next turn.";

function send(frame) {
  const socket = getSocket();
  if (!socket) { toast("Start the meeting first", "warn"); return false; }
  socket.send({ type: "controls", ...frame });
  return true;
}

// WAI-ARIA radio group with roving tabindex (arrow keys move and select).
export function radioGroup(group, attr, onPick) {
  const radios = [...group.querySelectorAll('[role="radio"]')];
  const pick = (radio, focus) => {
    for (const r of radios) {
      const on = r === radio;
      r.setAttribute("aria-checked", String(on));
      r.tabIndex = on ? 0 : -1;
    }
    if (focus) radio.focus();
    onPick(radio.dataset[attr]);
  };
  radios.forEach((radio, i) => {
    radio.addEventListener("click", () => pick(radio, false));
    radio.addEventListener("keydown", (e) => {
      const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
      if (!step) return;
      e.preventDefault();
      pick(radios[(i + step + radios.length) % radios.length], true);
    });
  });
  return (value) => {
    const radio = radios.find((r) => r.dataset[attr] === String(value));
    if (radio) for (const r of radios) {
      r.setAttribute("aria-checked", String(r === radio));
      r.tabIndex = r === radio ? 0 : -1;
    }
  };
}

let showIntensity = () => {};

function setLadder(step) {
  const item = document.querySelector(`#closure-ladder [data-step="${step}"]`);
  if (item && !item.dataset.done) {
    item.dataset.done = "true";
    item.setAttribute("aria-label", `${item.textContent}: done`);
  }
}

function setFeedbackTarget(trigger) {
  lastTrigger = trigger;
  $("fb-target").textContent = trigger ? `Last nudge: ${trigger.replace(/_/g, " ")}` : "No nudge yet";
  $("fb-useful").disabled = !trigger;
  $("fb-skip").disabled = !trigger;
}

function feedback(verdict) {
  if (!lastTrigger || !send({ feedback: { trigger: lastTrigger, verdict } })) return;
  toast(verdict === "skip" ? SKIP_NOTE : "Noted as useful.");
  $("fb-useful").disabled = true;
  $("fb-skip").disabled = true;
}

function capture(chip) {
  const note = $("capture-note").value.trim().slice(0, 300);
  if (send({ capture: { chip, note } })) $("capture-note").value = "";
}

// Every server event passes through here (after the main handlers) to keep the ladder current.
export function observe(ev) {
  if (ev.type === "whisper" && ev.text && /^[a-z_]+$/.test(ev.trigger || "")) setFeedbackTarget(ev.trigger);
  if (ev.type === "canvas_card") {
    const kind = Object.keys(LADDER).find((k) => ev.card_type.startsWith(k));
    if (kind) setLadder(LADDER[kind]);
  }
  if (ev.type === "ready_to_close") { setLadder("ready"); setReadyPlan(ev.plan); }
}

export const controlsHandlers = {
  controls(ev) { intensity = ev.intensity; showIntensity(ev.intensity); },
  capture_ack(ev) { toast(`${ev.label}${ev.note ? `: ${ev.note}` : ""}`); },
};

// Called when the live session opens: carry a choice made before the call started.
export function onSessionOpen() {
  if (intensity !== "balanced") send({ intensity });
}

export function resetControls() {
  setFeedbackTarget("");
  clearReadyPlan();
  document.querySelectorAll("#closure-ladder li").forEach((li) => {
    delete li.dataset.done;
    li.removeAttribute("aria-label");
  });
}

export function initControls(socketGetter) {
  getSocket = socketGetter;
  showIntensity = radioGroup($("intensity-group"), "intensity", (value) => {
    intensity = value;
    if (getSocket()) send({ intensity: value });
  });
  $("fb-useful").addEventListener("click", () => feedback("useful"));
  $("fb-skip").addEventListener("click", () => feedback("skip"));
  document.querySelectorAll("[data-capture]").forEach((btn) => {
    btn.addEventListener("click", () => capture(btn.dataset.capture));
  });
}
