// Nivesh Vaani PWA entry: tabs, Live Coach wiring, HUD. All DOM writes use textContent.
import { LiveSocket } from "./ws-client.js";
import { AudioEngine } from "./audio.js";
import { initReadback } from "./readback.js";
import { initInsights } from "./insights.js";
import { $, initTabs, li, prepend, toast } from "./ui-kit.js";
import { bargeBadge, initAgentLoop, initDemoChrome, markLoop, setInterim, setVad, subtitle } from "./demo-ui.js";
import { canvasHandlers, initCanvas, judgeMode, noteGeneration, resetCanvas } from "./canvas.js";
import { latency } from "./latency.js";
import { initBrief, warmClient } from "./brief.js";
import { presence } from "./presence.js";
import { controlsHandlers, initControls, observe, onSessionOpen, resetControls } from "./controls.js";
import { initScript, setFairness } from "./fairness.js";
import { dropWalkins, initWalkin } from "./walkin.js";
import { initTour } from "./tour.js";
import { initXray } from "./xray.js";
import { initGuide, isGuideOpen, setGuideOpen } from "./guide.js";

const STAGES = ["S", "P", "I", "N", "READBACK"];

export const meeting = {
  clientId: "C001",
  lang: "pa",
  sessionId: "",
  mode: "",
  transcript: [],
  corrections: [],
  sipAmount: 8610,
  goalAmount: 800000,
  years: 5,
};
const DEFAULT_SIP = meeting.sipAmount; // C001 goal maths until a starter SIP is agreed

let socket = null;
let audio = null;
let config = { mock_live: true, max_session_cost_inr: 60, max_session_seconds: 720 };
let startedAt = 0;
let timer = null;
let zeroPcmTimer = null;
let lastCard = "S";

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

function addCaption(speaker, text, gloss) {
  if (speaker === "client") subtitle(speaker, text, gloss); // the whisper block already shows the coach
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
const tail = (xs, pre, sep, post = "") => (xs?.length ? `${pre}${xs.join(sep)}${post}` : "");

function setMode(mode, engine) {
  const badge = $("mode-badge");
  badge.className = `badge ${mode === "live" ? "live" : "silent"}`;
  badge.textContent = mode === "live" ? `Live · ${engine}` : "Silent Quick-Tap";
}

// Beat 4 / closure: the starter SIP the client just agreed (e.g. ₹5,000 instead of the goal
// maths' ₹8,610) becomes the Tab 2 figure and a tracked read-back correction.
function adoptAgreedSip(card) {
  const agreed = Math.round(Number(card?.what_if_seed?.monthly_sip_inr) || 0);
  if (card?.card_id !== "closure_plan" || agreed < 100 || agreed === meeting.sipAmount) return;
  meeting.corrections = meeting.corrections.filter((c) => c.field !== "sip_amount_inr");
  meeting.corrections.push({ field: "sip_amount_inr", old: String(meeting.sipAmount), new: String(agreed) });
  meeting.sipAmount = agreed;
  $("sip-input").value = String(agreed);
}

const handlers = {
  ...canvasHandlers,
  canvas_card(ev) { canvasHandlers.canvas_card(ev); adoptAgreedSip(ev); },
  ...controlsHandlers,
  tough_case(ev) {
    const n = (ev.traps || []).length;
    logAction(ev.ok ? `${ev.case}: ${n} checks fired` : "No tough case for this client", ev.ok ? "card-badge" : "err");
  },
  ready_to_close() { logAction("client ready to lock the plan", "card-badge"); },
  session(ev) {
    meeting.sessionId = ev.session_id;
    meeting.mode = ev.mode;
    setMode(ev.mode, ev.engine);
    $("cost-cap").textContent = `₹${ev.max_session_cost_inr}`;
    onSessionOpen();
    if (ev.resumed) {
      setStage(ev.spin_stage);
      logAction(`session resumed · stage ${ev.spin_stage} · ₹${Number(ev.cost_inr_session).toFixed(2)} so far`, "src");
    }
  },
  engine(ev) {
    const via = ev.endpoint ? ` · ${ev.endpoint}` : "";
    logAction(`engine ready · ${ev.model || ev.engine}${via}${ev.config_fallback ? " · safe config" : ""}`, "src");
  },
  transcript(ev) {
    if (ev.final === false) { if (ev.speaker === "client") setInterim(ev.text); return; }
    if (ev.speaker === "client") setInterim("");
    addCaption(ev.speaker, ev.text, ev.gloss);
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
    latency.ttfa(ev.ttft_ms);
    addCaption("coach", ev.text, ev.gloss);
  },
  pong() { latency.pong(); },
  action(ev) { latency.action(ev); logAction(`${ev.tool} · ${ev.latency_ms} ms · ${ev.source} · ${ev.status} — ${ev.summary}`, ev.status === "ok" ? "" : "err"); },
  ui_state(ev) {
    setStage(ev.spin_stage);
    const card = ev.active_prompt_card || ev.spin_stage || "";
    const ids = [ev.prompt_card_id, ev.cite_doc_id].filter((x, i, xs) => x && x !== card && xs.indexOf(x) === i);
    const cid = ids.map((x) => ` · ${x}`).join("");
    if (card && card !== lastCard) { logAction(`card · ${lastCard} → ${card}${cid}`, "card-badge"); lastCard = card; }
    const pill = $("prompt-pill");
    pill.textContent = card ? `Card ${card}${cid}` : ""; // empty pill hides (.pill:empty)
    pill.title = pill.textContent;
    setBadge("need-badge", ev.need_found);
    setBadge("objection-badge", ev.objection_heard);
    document.querySelector(".spin").classList.toggle("objection", Boolean(ev.objection_heard));
    setBadge("suit-badge", ev.suitability_flag, /mismatch|escalat/i.test(ev.suitability_flag || ""));
  },
  usage(ev) { $("cost-hud").textContent = `₹${ev.cost_inr_session.toFixed(2)}`; },
  barge_in(ev) {
    const browserMs = audio ? audio.flush() : 0;
    noteGeneration(ev.generation);
    latency.flush(browserMs || ev.flush_ms);
    bargeBadge(ev);
    logAction(`barge-in · server ${ev.flush_ms} ms, ${ev.frames_dropped} frames · browser ramp ${browserMs} ms · gen ${ev.generation}`, "src");
  },
  citation(ev) { logAction(`source · ${(ev.citations || []).join("; ")}${tail(ev.wisdom_principles, " · ", " | ")}`, "src"); },
  escalation(ev) { logAction(`escalated to Branch Head · ${ev.task_id}`, "err"); },
  correction(ev) {
    meeting.corrections = meeting.corrections.filter((c) => c.field !== ev.field);
    meeting.corrections.push({ field: ev.field, old: String(ev.old), new: String(ev.new) });
    logAction(`read-back correction · ${ev.field}: ${ev.old} → ${ev.new}`);
  },
  guardrail(ev) { logAction(`guardrail · ${ev.rule} blocked`, "err"); },
  compliance_flag(ev) {
    const fix = ev.detail ? ` — ${ev.detail}` : "";
    logAction(`compliance · ${(ev.rules || []).join(", ")}${fix}${tail(ev.doc_ids, " [", ", ", "]")}`, "err");
  },
  session_end(ev) { endUi(`Session ended · ${ev.reason.replace(/_/g, " ")}`); },
  error(ev) { logAction(`error · ${ev.code}${ev.detail ? ` — ${ev.detail}` : ""}`, "err"); },
};

function onEvent(ev) { markLoop(ev); presence.onEvent(ev); (handlers[ev.type] || (() => {}))(ev); observe(ev); }

function onState(state) {
  const micEl = $("mic-status");
  if (state !== "open") {
    micEl.textContent = `Connection: ${state}`;
    delete micEl.dataset.tone;
  } else {
    micEl.textContent = audio ? micEl.dataset.mic || "" : "";
    delete micEl.dataset.tone;
  }
  if (state === "open" && socket) {
    latency.startPings((msg) => socket && socket.send(msg));
    clearTimeout(zeroPcmTimer);
    if (audio) {
      zeroPcmTimer = setTimeout(() => {
        if (meeting.mode === "live" && socket && socket.open && socket.getStats().outboundBinaryFrames === 0) {
          micEl.textContent = "Warning: 0 outbound audio frames after 3s — check mic or audio worklet";
          micEl.dataset.tone = "warn";
          toast("No outbound PCM audio frames after 3s in Live mode.", "warn");
        }
      }, 3000);
    }
  }
}

// ---------- session lifecycle ----------
async function start(consent) {
  meeting.clientId = $("client-select").value;
  meeting.lang = $("lang-select").value;
  meeting.transcript = [];
  meeting.corrections = [];
  meeting.sipAmount = DEFAULT_SIP; // goal maths' figure until the client agrees a starter SIP
  $("sip-input").value = String(DEFAULT_SIP);
  $("consent-gate").hidden = true;
  $("coach").hidden = false;
  $("end-btn").disabled = false;
  setStage("S");
  let micOk = false;
  if (consent) {
    audio = new AudioEngine((buf) => {
      if (!socket || !socket.open) return;
      socket.sendBinary(buf);
      if (zeroPcmTimer) { clearTimeout(zeroPcmTimer); zeroPcmTimer = null; }
      const micEl = $("mic-status");
      if (micEl.dataset.tone === "warn") {
        delete micEl.dataset.tone;
        micEl.textContent = micEl.dataset.mic || "";
      }
    }, presence.level);
    try {
      micOk = await audio.init({ useMic: true });
      $("mic-status").dataset.mic = micOk ? "Microphone on" : "Microphone unavailable · simulator only";
      judgeMode(!micOk);
    } catch (err) {
      $("mic-status").dataset.mic = "Audio engine unavailable in this browser";
      audio = null;
    }
  }
  socket = new LiveSocket({
    params: {
      client_id: meeting.clientId,
      lang: meeting.lang,
      consent: consent ? "granted" : "declined",
      mic_available: String(micOk),
    },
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
  clearTimeout(zeroPcmTimer);
  zeroPcmTimer = null;
  latency.stop();
  $("end-btn").disabled = true;
  $("mic-status").textContent = message;
  delete $("mic-status").dataset.tone;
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
  $("tough-btn").addEventListener("click", () => {
    if (!socket) { toast("Start the meeting first", "warn"); return; }
    if ($("client-view-overlay").hidden) {
      socket.send({ type: "simulate_tough", client_id: $("client-select").value });
    }
  });
  $("cue-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const text = $("cue-input").value.trim();
    if (text && socket) socket.send({ type: "text_cue", text: text.slice(0, 500) });
    $("cue-input").value = "";
  });
  document.addEventListener("keydown", (e) => {
    if (e.target.closest("input, select, textarea") || e.metaKey || e.ctrlKey || e.altKey) return;
    if (isGuideOpen() || $("coach").hidden || $("tab-live").hidden || !$("client-view-overlay").hidden) return;
    if (!$("walkin-dialog").hidden) return;
    if (["1", "2", "3", "4"].includes(e.key)) simBeat(Number(e.key));
    if (e.key === "t" || e.key === "T") toggleTraffic();
  });
}

function resetUi() {
  if (socket) { socket.close(); socket = null; }
  endUi("Demo reset");
  resetCanvas();
  resetControls();
  latency.reset(); presence.reset();
  for (const id of ["captions", "action-log", "diffs"]) $(id).replaceChildren();
  $("whisper-text").textContent = "Listening. The coach speaks only when needed.";
  $("whisper-meta").textContent = "";
  ["need-badge", "objection-badge", "suit-badge"].forEach((id) => setBadge(id, ""));
  $("subtitles").hidden = true;
  $("coach").hidden = true;
  $("consent-gate").hidden = false;
  $("cost-hud").textContent = "₹0.00";
  $("time-hud").textContent = "0:00";
  $("tab-live-btn").click();
  dropWalkins();
  warmClient($("client-select").value);
}

async function loadClients() {
  const [cfg, clients] = await Promise.all([
    fetch("/api/config").then((r) => r.json()),
    fetch("/api/clients").then((r) => r.json()),
  ]);
  config = cfg;
  setFairness(cfg);
  initAgentLoop(cfg);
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
  sel.addEventListener("change", () => {
    meeting.clientId = sel.value;
    warmClient(sel.value);
    if (socket && socket.open) socket.send({ type: "select_client", client_id: sel.value });
  });
  initBrief();
  warmClient(sel.value);
}

window.__nvAudioStats = () => ({
  audio: audio ? audio.getTelemetry() : null,
  ws: socket ? socket.getStats() : null,
});

initTabs(() => { if (isGuideOpen()) setGuideOpen(false); });
bindLive();
initDemoChrome(resetUi);
initCanvas();
initControls(() => socket);
initReadback(meeting);
initInsights();
initWalkin();
initTour();
initGuide();
initXray(() => meeting.sessionId);
initScript((value) => { $("takehome-lang").value = value; });
loadClients().catch(() => { $("mode-badge").textContent = "Offline"; });
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
