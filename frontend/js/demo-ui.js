// Demo-facing panels: Agent Loop drawer, bilingual subtitle strip, barge-in badge, Reset Demo.
import { $, toast } from "./ui-kit.js";

const LOOP = [
  ["perceive", "Perceive", "Hears the client: VAD + live transcription"],
  ["decide", "Decide", "Picks the SPIN stage and prompt card"],
  ["ground", "Ground", "Pulls playbook or factsheet facts, does maths in Python"],
  ["whisper", "Whisper", "Speaks ≤12 words in-ear, only when needed"],
  ["gate", "Draft & Gate", "Guardrails screen input, tools and output"],
  ["act", "Act & Learn", "Escalates, syncs approved notes, feeds Branch Insights"],
];

// Which loop step each server event lights up.
const STEP_FOR = {
  transcript: "perceive", speech_state: "perceive", interim_input_transcription: "perceive",
  ui_state: "decide", context_update: "decide", citation: "ground", whisper: "whisper",
  guardrail: "gate", compliance_flag: "gate", correction: "gate", escalation: "act",
};

function row(key, title, help) {
  const item = document.createElement("li");
  item.dataset.step = key;
  const name = document.createElement("strong");
  name.textContent = title;
  const desc = document.createElement("span");
  desc.className = "meta";
  desc.textContent = help;
  const last = document.createElement("span");
  last.className = "last";
  last.textContent = "waiting";
  item.append(name, desc, last);
  return item;
}

export function initAgentLoop(config) {
  const list = $("loop-steps");
  list.replaceChildren(...LOOP.map(([k, t, h]) => row(k, t, h)));
  const vad = config.vad || {};
  const facts = [
    ["Model", config.live_model || "—"],
    ["VAD", vad.tuned ? `tuned · ${vad.start}/${vad.end} · ${vad.silence_ms} ms` : "server default"],
    ["Guardrails", (config.guardrails || []).join(", ") || "—"],
    ["Distributor", config.distributor ? `${config.distributor.arn} · ${config.distributor.euin}` : "—"],
  ];
  $("loop-status").replaceChildren(...facts.flatMap(([k, v]) => {
    const dt = document.createElement("dt");
    dt.textContent = k;
    const dd = document.createElement("dd");
    dd.textContent = v;
    return [dt, dd];
  }));
}

export function markLoop(ev) {
  let step = STEP_FOR[ev.type];
  if (ev.type === "action") {
    step = /playbook|factsheet|calc/.test(ev.tool) ? "ground" : /escalate/.test(ev.tool) ? "act" : "decide";
  }
  if (!step) return;
  const item = document.querySelector(`#loop-steps [data-step="${step}"]`);
  if (!item) return;
  document.querySelectorAll("#loop-steps li").forEach((el) => el.classList.toggle("on", el === item));
  const detail = ev.tool || ev.rule || ev.trigger || ev.phase || ev.type;
  item.querySelector(".last").textContent = `${new Date().toLocaleTimeString()} · ${String(detail).replace(/_/g, " ")}`;
}

export function markAct(text) {
  markLoop({ type: "escalation", rule: text });
}

// ---------- live indicators: VAD pill, interim caption ----------
const VAD = { SPEECH: ["Speech detected", "speech"], NON_SPEECH: ["Listening", ""], IN_PROGRESS: ["Processing", "processing"], IDLE: ["Listening", ""] };
export function setVad(key) {
  const [label, cls] = VAD[key] || VAD.IDLE;
  const pill = $("vad-pill");
  if (pill.textContent === label) return;
  pill.textContent = label;
  pill.className = `vad ${cls}`.trim();
}
export function setInterim(text) { $("interim-caption").textContent = text || ""; }

// Subtitle strip: original line plus an English gloss when the server knows one.
export function subtitle(speaker, text, gloss) {
  $("sub-who").textContent = speaker === "coach" ? "Coach (in-ear)" : "Client";
  $("sub-text").textContent = text;
  $("sub-gloss").textContent = gloss || "";
  $("subtitles").hidden = false;
}

let bargeTimer = null;
export function bargeBadge(ev) {
  const el = $("barge-badge");
  el.textContent = `Interrupted · Flushed in ${Number(ev.flush_ms).toFixed(1)} ms`;
  el.hidden = false;
  clearTimeout(bargeTimer);
  bargeTimer = setTimeout(() => { el.hidden = true; }, 4000);
}

async function postReset(token) {
  const headers = token ? { "x-demo-token": token } : {};
  return fetch("/api/demo/reset", { method: "POST", headers });
}

function setDrawer(open) {
  $("agent-loop").hidden = !open;
  $("loop-btn").setAttribute("aria-expanded", String(open));
  (open ? $("loop-close") : $("loop-btn")).focus();
}

export function initDemoChrome(onReset) {
  $("loop-btn").addEventListener("click", () => setDrawer($("agent-loop").hidden));
  $("loop-close").addEventListener("click", () => setDrawer(false));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !$("agent-loop").hidden) setDrawer(false);
  });
  $("reset-btn").addEventListener("click", async () => {
    let token = sessionStorage.getItem("demoToken") || "";
    try {
      let resp = await postReset(token);
      if (resp.status === 403) {
        token = window.prompt("Demo reset token") || "";
        if (!token) { toast("Reset cancelled", "warn"); return; }
        resp = await postReset(token);
      }
      if (!resp.ok) { toast(`Reset failed (${resp.status})`, "err"); return; }
      if (token) sessionStorage.setItem("demoToken", token);
      onReset();
      toast("Demo reset · ready for a new meeting");
    } catch {
      toast("Reset failed: server unreachable", "err");
    }
  });
}
