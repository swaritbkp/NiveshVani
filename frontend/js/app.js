// Nivesh Vaani PWA entry: tabs, Live Coach wiring, HUD. All DOM writes use textContent.
import { LiveSocket } from "./ws-client.js";
import { AudioEngine } from "./audio.js";
import { initReadback } from "./readback.js";
import { initInsights } from "./insights.js";

const $ = (id) => document.getElementById(id);
const STAGES = ["S", "P", "I", "N", "READBACK"];

export const meeting = {
  clientId: "C001",
  lang: "pa",
  sessionId: "",
  mode: "",
  transcript: [],
  corrections: [],
  sipAmount: 3000,
  goalAmount: 1400000,
  years: 15,
};

let socket = null;
let audio = null;
let config = { mock_live: true, max_session_cost_inr: 60, max_session_seconds: 720 };
let startedAt = 0;
let timer = null;
let lastCard = "S";

function li(text, cls) {
  const el = document.createElement("li");
  if (cls) el.className = cls;
  el.textContent = text;
  return el;
}

function prepend(list, node, max = 60) {
  list.prepend(node);
  while (list.children.length > max) list.lastElementChild.remove();
}

// ---------- tabs (WAI-ARIA tabs pattern with roving tabindex) ----------
function initTabs() {
  const tabs = [...document.querySelectorAll('[role="tab"]')];
  const select = (tab) => {
    for (const t of tabs) {
      const on = t === tab;
      t.setAttribute("aria-selected", String(on));
      t.tabIndex = on ? 0 : -1;
      $(t.getAttribute("aria-controls")).hidden = !on;
    }
    tab.focus();
  };
  tabs.forEach((tab, i) => {
    tab.addEventListener("click", () => select(tab));
    tab.addEventListener("keydown", (e) => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (step) { e.preventDefault(); select(tabs[(i + step + tabs.length) % tabs.length]); }
      if (e.key === "Home") { e.preventDefault(); select(tabs[0]); }
      if (e.key === "End") { e.preventDefault(); select(tabs[tabs.length - 1]); }
    });
  });
}

// ---------- rendering ----------
function setStage(stage) {
  const idx = STAGES.indexOf(stage);
  if (idx < 0) { document.querySelector(".spin").classList.add("objection"); return; }
  document.querySelectorAll(".spin li").forEach((el) => {
    const i = STAGES.indexOf(el.dataset.stage);
    el.classList.toggle("active", i === idx);
    el.classList.toggle("done", idx > -1 && i < idx);
    if (i === idx) el.setAttribute("aria-current", "step"); else el.removeAttribute("aria-current");
  });
}

function setBadge(id, value, flag = false) {
  const el = $(id);
  el.textContent = value || "—";
  el.parentElement.classList.toggle("flag", flag);
}

function addCaption(speaker, text) {
  const node = document.createElement("li");
  node.className = speaker;
  const who = document.createElement("span");
  who.className = "who";
  who.textContent = speaker;
  node.append(who, document.createTextNode(text));
  prepend($("captions"), node);
  if (speaker !== "coach" && meeting.transcript.length < 200) {
    meeting.transcript.push({ speaker: speaker === "client" ? "client" : "distributor", text: text.slice(0, 600) });
  }
}

function logAction(text, cls) { prepend($("action-log"), li(text, cls)); }

// ---------- live indicators: VAD pill, interim caption ----------
const VAD = { SPEECH: ["Speech detected", "speech"], NON_SPEECH: ["Listening", ""], IN_PROGRESS: ["Processing", "processing"], IDLE: ["Listening", ""] };
function setVad(key) {
  const [label, cls] = VAD[key] || VAD.IDLE;
  const pill = $("vad-pill");
  if (pill.textContent === label) return;
  pill.textContent = label;
  pill.className = `vad ${cls}`.trim();
}
function setInterim(text) { $("interim-caption").textContent = text || ""; }

function setMode(mode, engine) {
  const badge = $("mode-badge");
  badge.className = `badge ${mode === "live" ? "live" : "silent"}`;
  badge.textContent = mode === "live" ? `Live · ${engine}` : "Silent Quick-Tap";
}

const handlers = {
  session(ev) {
    meeting.sessionId = ev.session_id;
    meeting.mode = ev.mode;
    setMode(ev.mode, ev.engine);
    $("cost-cap").textContent = `₹${ev.max_session_cost_inr}`;
  },
  engine(ev) {
    const via = ev.endpoint ? ` · ${ev.endpoint}` : "";
    logAction(`engine ready · ${ev.model || ev.engine}${via}${ev.config_fallback ? " · safe config" : ""}`, "src");
  },
  transcript(ev) {
    if (ev.final === false) { if (ev.speaker === "client") setInterim(ev.text); return; }
    if (ev.speaker === "client") setInterim("");
    addCaption(ev.speaker, ev.text);
  },
  speech_state(ev) { setVad(ev.state); },
  interim_input_transcription(ev) { setInterim(ev.text); },
  interaction_status(ev) { setVad(ev.status); },
  context_update(ev) {
    const label = ev.phase.replace(/_/g, " ").toLowerCase();
    logAction(`prompt card → ${label}${ev.simulated ? " (mock)" : ""}`, "card-badge");
  },
  whisper(ev) {
    $("whisper-text").textContent = ev.text;
    const ttft = ev.ttft_ms ? ` · TTFT ${Math.round(ev.ttft_ms)} ms` : "";
    $("whisper-meta").textContent = `${ev.trigger.replace(/_/g, " ")}${ttft}`;
    addCaption("coach", ev.text);
  },
  action(ev) {
    const line = `${ev.tool} · ${ev.latency_ms} ms · ${ev.source} · ${ev.status} — ${ev.summary}`;
    logAction(line, ev.status === "ok" ? "" : "err");
  },
  ui_state(ev) {
    setStage(ev.spin_stage);
    const card = ev.active_prompt_card || ev.spin_stage;
    if (card && card !== lastCard) { logAction(`card · ${lastCard} → ${card}`, "card-badge"); lastCard = card; }
    $("prompt-pill").textContent = `Card · ${card}`;
    setBadge("need-badge", ev.need_found);
    setBadge("objection-badge", ev.objection_heard);
    document.querySelector(".spin").classList.toggle("objection", Boolean(ev.objection_heard));
    setBadge("suit-badge", ev.suitability_flag, /mismatch|escalat/i.test(ev.suitability_flag || ""));
  },
  usage(ev) { $("cost-hud").textContent = `₹${ev.cost_inr_session.toFixed(2)}`; },
  barge_in(ev) { if (audio) audio.flush(); logAction(`barge-in · coach stopped in ${ev.latency_ms} ms`, "src"); },
  citation(ev) { logAction(`source · ${(ev.citations || []).join("; ")}`, "src"); },
  escalation(ev) { logAction(`escalated to Branch Head · ${ev.task_id}`, "err"); },
  correction(ev) {
    meeting.corrections = meeting.corrections.filter((c) => c.field !== ev.field);
    meeting.corrections.push({ field: ev.field, old: String(ev.old), new: String(ev.new) });
    logAction(`read-back correction · ${ev.field}: ${ev.old} → ${ev.new}`);
  },
  guardrail(ev) { logAction(`guardrail · ${ev.rule} blocked`, "err"); },
  compliance_flag(ev) { logAction(`compliance · ${(ev.rules || []).join(", ")}`, "err"); },
  session_end(ev) { endUi(`Session ended · ${ev.reason.replace(/_/g, " ")}`); },
  error(ev) { logAction(`error · ${ev.code}${ev.detail ? ` — ${ev.detail}` : ""}`, "err"); },
};

function onEvent(ev) { (handlers[ev.type] || (() => {}))(ev); }

function onState(state) {
  if (state !== "open") $("mic-status").textContent = `Connection: ${state}`;
  else $("mic-status").textContent = audio ? $("mic-status").dataset.mic || "" : "";
}

// ---------- session lifecycle ----------
async function start(consent) {
  meeting.clientId = $("client-select").value;
  meeting.lang = $("lang-select").value;
  meeting.transcript = [];
  meeting.corrections = [];
  $("consent-gate").hidden = true;
  $("coach").hidden = false;
  $("end-btn").disabled = false;
  setStage("S");
  if (consent) {
    audio = new AudioEngine((buf) => socket && socket.sendBinary(buf));
    try {
      const micOk = await audio.init({ useMic: true });
      $("mic-status").dataset.mic = micOk ? "Microphone on" : "Microphone unavailable · simulator only";
    } catch (err) {
      $("mic-status").dataset.mic = "Audio engine unavailable in this browser";
      audio = null;
    }
  }
  socket = new LiveSocket({
    params: { client_id: meeting.clientId, lang: meeting.lang, consent: consent ? "granted" : "declined" },
    onEvent,
    onAudio: (buf) => audio && audio.playCoachPcm(buf),
    onState,
  });
  socket.connect();
  startedAt = Date.now();
  timer = setInterval(() => {
    const s = Math.floor((Date.now() - startedAt) / 1000);
    $("time-hud").textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  }, 1000);
}

function endUi(message) {
  clearInterval(timer);
  $("end-btn").disabled = true;
  $("mic-status").textContent = message;
  if (audio) { audio.close(); audio = null; }
  lastCard = "S";
  setVad("IDLE");
  setInterim("");
}

function endMeeting() {
  if (socket) socket.close();
  endUi("Meeting ended · open Read-Back & Approve");
  document.getElementById("tab-readback-btn").click();
}

async function simBeat(beat) {
  if (!socket) return;
  if (audio) {
    try { await audio.playBeat(beat); } catch { logAction(`sim audio ${beat} missing`, "err"); }
  }
  // Mock engine is driven by the beat id; the live engine hears the WAV through the mixer.
  if (config.mock_live || !audio) socket.send({ type: "sim_beat", beat });
}

async function toggleTraffic() {
  if (!audio) { logAction("traffic needs consent + audio", "err"); return; }
  try {
    const on = await audio.toggleTraffic();
    $("traffic-btn").setAttribute("aria-pressed", String(on));
  } catch { logAction("traffic audio missing", "err"); }
}

function bindLive() {
  $("consent-yes").addEventListener("click", () => start(true));
  $("consent-no").addEventListener("click", () => start(false));
  $("end-btn").addEventListener("click", endMeeting);
  document.querySelectorAll("[data-card]").forEach((btn) => {
    btn.addEventListener("click", () => socket && socket.send({ type: "quick_tap", card: btn.dataset.card }));
  });
  document.querySelectorAll("[data-beat]").forEach((btn) => {
    btn.addEventListener("click", () => simBeat(Number(btn.dataset.beat)));
  });
  $("traffic-btn").addEventListener("click", toggleTraffic);
  $("cue-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const text = $("cue-input").value.trim();
    if (text && socket) socket.send({ type: "text_cue", text: text.slice(0, 500) });
    $("cue-input").value = "";
  });
  document.addEventListener("keydown", (e) => {
    if (e.target.closest("input, select, textarea") || e.metaKey || e.ctrlKey || e.altKey) return;
    if ($("coach").hidden || $("tab-live").hidden) return;
    if (["1", "2", "3", "4"].includes(e.key)) simBeat(Number(e.key));
    if (e.key === "t" || e.key === "T") toggleTraffic();
  });
}

async function loadClients() {
  const [cfg, clients] = await Promise.all([
    fetch("/api/config").then((r) => r.json()),
    fetch("/api/clients").then((r) => r.json()),
  ]);
  config = cfg;
  $("cost-cap").textContent = `₹${cfg.max_session_cost_inr}`;
  $("mode-badge").textContent = cfg.mock_live ? "Ready · mock engine" : `Ready · ${cfg.live_model}`;
  const sel = $("client-select");
  for (const c of clients) {
    const opt = document.createElement("option");
    opt.value = c.client_id;
    opt.textContent = `${c.display_name} · ${c.city}`;
    sel.append(opt);
  }
  sel.value = "C001";
}

initTabs();
bindLive();
initReadback(meeting);
initInsights();
loadClients().catch(() => { $("mode-badge").textContent = "Offline"; });
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
