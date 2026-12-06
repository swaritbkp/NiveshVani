// Moment Canvas: readiness ribbon, private card canvas, breadcrumb rail and the Client View.
// Every DOM write uses createElement + textContent (CSP/XSS-safe, no HTML string sinks).
// The Client View renders client_safe_view ONLY: never whispers, stages, alerts or logs.
import { $ } from "./ui-kit.js";
import { initWhatIf, showWhatIf } from "./whatif.js";
import { paintReady, paintTrace, paintTrust } from "./fairness.js";
import { tourForClientView } from "./tour.js";
import { isGuideOpen } from "./guide.js";
import { ruleLabel, ruleTokens } from "./rule-tags.js";
import { FD_CARD_ID, slabOf, withSlab } from "./fd-slab.js";
import { radioGroup } from "./controls.js";

const state = { cards: [], shownId: "", pinnedId: "", lastFocus: null, generation: 0, fdSlab: null };
let showFdSlab = () => {};
const RIBBON = {
  emergency: ["emergency_status", "Emergency Fund", { ok: "Ready", gap: "Gap" }],
  term: ["term_cover_status", "Term Cover", { ok: "Ready", gap: "Gap" }],
  nominee: ["nominee_status", "Nominee", { ok: "Registered", missing: "Missing" }],
};
const TONE = { calm: "Calm", hesitant: "Hesitant", anxious: "Anxious — Slow Down" };

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

// ---------- readiness ribbon ----------
function pill(id, label, value, tone) {
  const item = $(id);
  item.dataset.tone = tone;
  item.replaceChildren(el("span", "rb-label", label), el("strong", "rb-value", value));
}

export function renderRibbon(rb) {
  if (!rb) return;
  for (const [key, [field, label, words]] of Object.entries(RIBBON)) {
    const value = rb[field];
    pill(`rb-${key}`, label, words[value] || "—", value === "ok" ? "good" : "warn");
  }
  pill("rb-risk", "Binding Risk Profile", rb.binding_risk_profile || "—", "neutral");
  const tone = rb.client_tone || "calm";
  pill("rb-tone", "Client Tone", TONE[tone] || "Calm", tone === "calm" ? "good" : "warn");
}

// ---------- bars (pure CSS widths set through the CSSOM, allowed by style-src 'self') ----------
function bars(list, items) {
  list.replaceChildren(...(items || []).map((b) => {
    const row = el("li", `bar tone-${b.tone || "neutral"}`);
    const head = el("div", "bar-head");
    head.append(el("span", "bar-label", b.label), el("strong", "bar-value", b.value_text));
    row.append(head);
    if (typeof b.pct === "number") {
      const track = el("div", "bar-track");
      track.setAttribute("aria-hidden", "true");
      if (typeof b.target_pct === "number" && typeof b.band_pct === "number") {
        const band = el("span", "bar-band");
        band.style.left = `${Math.max(0, b.target_pct - b.band_pct)}%`;
        band.style.width = `${Math.min(100, b.band_pct * 2)}%`;
        track.append(band);
      }
      const fill = el("span", "bar-fill");
      fill.style.width = `${Math.max(0, Math.min(100, b.pct))}%`;
      track.append(fill);
      row.append(track);
    }
    return row;
  }));
}

// ---------- private Moment Card + breadcrumb rail ----------
function showCard(card) {
  const v = card.distributor_view;
  state.shownId = card.card_id;
  $("canvas-type").textContent = card.card_type.replace(/_/g, " ");
  $("canvas-headline").textContent = v.headline;
  $("canvas-cue").textContent = v.empathy_cue || "";
  $("canvas-bridge").textContent = v.bridge_question ? `Ask: ${v.bridge_question}` : "";
  paintAlert(v.guardrail_alert || "");
  bars($("canvas-bars"), v.metrics);
  $("canvas-cites").replaceChildren(...(card.citations || []).map((d) => el("li", "doc", d)));
  $("canvas-eligible").textContent = card.client_view_eligible ? "Client View ready" : "Private only";
  document.querySelectorAll("#card-rail button").forEach((b) => {
    b.setAttribute("aria-current", String(b.dataset.card === card.card_id));
  });
}

// Rule-ID alerts (tough cases) become readable pills; the raw ID stays in the tooltip.
function paintAlert(text) {
  const box = $("canvas-alert");
  const ids = ruleTokens(text);
  if (ids) {
    box.replaceChildren(...ids.map((id) => {
      const tag = el("span", "rule-tag", ruleLabel(id));
      tag.dataset.rule = id;
      tag.title = id;
      return tag;
    }));
  } else {
    box.textContent = text;
  }
  box.classList.toggle("rule-tags", Boolean(ids));
  box.hidden = !text;
}

function renderRail() {
  $("card-rail").replaceChildren(...state.cards.map((c) => {
    const b = el("button", "rail-pill", `${c.sequence_no} · ${c.card_type.replace(/_/g, " ")}`);
    b.type = "button";
    b.dataset.card = c.card_id;
    b.addEventListener("click", () => showCard(c));
    return b;
  }));
}

// A barge-in starts a new turn generation: fast-path cards from an older turn are stale.
export function noteGeneration(gen) { state.generation = Math.max(state.generation, Number(gen) || 0); }

export function addCard(card) {
  if (card.source === "fastpath" && (card.turn_generation_id || 0) < state.generation) return;
  const idx = state.cards.findIndex((c) => c.card_id === card.card_id);
  if (idx >= 0) state.cards[idx] = card; // in-place upgrade (fastpath -> tool): no new breadcrumb
  else state.cards = state.cards.concat(card).slice(-12);
  renderRail();
  if (idx < 0 || state.shownId === card.card_id) showCard(card);
  else showCard(state.cards.find((c) => c.card_id === state.shownId) || card);
  $("canvas-empty").hidden = true;
  // Client View pin lock: only the pinned card repaints; a new card never steals the screen.
  if (!$("client-view-overlay").hidden && state.pinnedId === card.card_id) paintClient(card);
  updateClientNav();
}

// ---------- Client View (dialog, focus trap, pin lock) ----------
const eligible = () => state.cards.filter((c) => c.client_view_eligible);

function paintClient(raw) {
  const isFd = Boolean(raw && raw.card_id === FD_CARD_ID);
  if (isFd && state.fdSlab === null) state.fdSlab = slabOf(raw);
  $("cv-fd-slab").hidden = !isFd;
  if (isFd) showFdSlab(state.fdSlab);
  const card = isFd ? withSlab(raw, state.fdSlab) : raw; // bars, readout and math move together
  const v = card ? card.client_safe_view : null;
  $("cv-title").textContent = v ? v.title_en : "Ready when you are";
  $("cv-local").textContent = v ? v.title_local : "";
  $("cv-roman").textContent = v && v.title_roman !== v.title_local ? v.title_roman || "" : "";
  $("cv-sub").textContent = v
    ? v.subtitle_en
    : "Trigger Beat [1] Goal or speak a client goal to reveal live client-safe visuals and interactive What-If sliders.";
  $("cv-disclaimer").textContent = v ? v.disclaimer : "";
  $("cv-visual").dataset.visual = v ? v.visual_type : "";
  bars($("cv-visual"), v ? v.bars_or_points : []);
  showWhatIf(card);
  paintTrace(card);
  paintReady();
  paintTrust($("lang-select").value);
  updateClientNav();
}

function updateClientNav() {
  const list = eligible();
  const idx = list.findIndex((c) => c.card_id === state.pinnedId);
  $("cv-count").textContent = list.length ? `${idx + 1} of ${list.length}` : "0 of 0";
  $("cv-prev").disabled = idx <= 0;
  $("cv-next").disabled = idx < 0 || idx >= list.length - 1;
}

function step(delta) {
  const list = eligible();
  const idx = list.findIndex((c) => c.card_id === state.pinnedId);
  const next = list[idx + delta];
  if (next) { state.pinnedId = next.card_id; paintClient(next); }
}

function telemetry(open) {
  const body = JSON.stringify({ event: "client_view_toggle", state: open ? "open" : "close" });
  fetch("/api/ui/telemetry", { method: "POST", headers: { "content-type": "application/json" }, body })
    .catch(() => {});
}

export function openClientView() {
  const list = eligible();
  const shown = list.find((c) => c.card_id === state.shownId);
  const pin = shown || list[list.length - 1] || null;
  state.pinnedId = pin ? pin.card_id : "";
  state.lastFocus = document.activeElement;
  paintTrust($("lang-select").value);
  paintClient(pin);
  $("client-view-overlay").hidden = false;
  $("tough-btn").hidden = true;
  tourForClientView(true);
  $("client-view-btn").setAttribute("aria-expanded", "true");
  const cvSheet = $("client-view-overlay").querySelector(".cv-sheet");
  if (cvSheet) cvSheet.scrollTop = 0;
  ($("cv-script").querySelector('[aria-checked="true"]') || $("cv-close")).focus();
  if (cvSheet) cvSheet.scrollTop = 0;
  telemetry(true);
}

export function closeClientView() {
  if ($("client-view-overlay").hidden) return;
  $("client-view-overlay").hidden = true;
  $("tough-btn").hidden = false;
  tourForClientView(false);
  $("client-view-btn").setAttribute("aria-expanded", "false");
  (state.lastFocus || $("client-view-btn")).focus();
  telemetry(false);
}

function trapFocus(e) {
  const nodes = [...$("client-view-overlay").querySelectorAll("button:not([disabled]), input, summary")]
    .filter((n) => !n.closest("[hidden]"));
  if (!nodes.length) return;
  const [first, last] = [nodes[0], nodes[nodes.length - 1]];
  if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
}

function onKey(e) {
  const open = !$("client-view-overlay").hidden;
  if (open && e.key === "Tab") { trapFocus(e); return; }
  if (open && e.key === "Escape") { e.preventDefault(); closeClientView(); return; }
  if (!$("walkin-dialog").hidden || isGuideOpen()) return;
  if (e.target.closest("input, select, textarea") || e.metaKey || e.ctrlKey || e.altKey) return;
  if (e.key === "v" || e.key === "V") { e.preventDefault(); open ? closeClientView() : openClientView(); }
}

// ---------- No-Mic Judge Mode ----------
export function judgeMode(on) {
  $("judge-banner").hidden = !on;
}

// ---------- server events ----------
export const canvasHandlers = {
  readiness_ribbon(ev) { renderRibbon(ev); },
  canvas_card(ev) { addCard(ev); },
  session_hydrated(ev) {
    renderRibbon(ev.ribbon);
    for (const card of ev.cards || []) addCard(card);
  },
};

export function resetCanvas() {
  closeClientView();
  Object.assign(state, { cards: [], shownId: "", pinnedId: "", generation: 0, fdSlab: null });
  $("card-rail").replaceChildren();
  $("canvas-empty").hidden = false;
  for (const id of ["canvas-type", "canvas-headline", "canvas-cue", "canvas-bridge", "canvas-eligible"]) {
    $(id).textContent = "";
  }
  $("canvas-alert").hidden = true;
  $("canvas-bars").replaceChildren();
  $("canvas-cites").replaceChildren();
  for (const id of ["rb-emergency", "rb-term", "rb-nominee", "rb-risk", "rb-tone"]) $(id).dataset.tone = "neutral";
  judgeMode(false);
}

export function initCanvas() {
  $("client-view-btn").addEventListener("click", openClientView);
  $("cv-close").addEventListener("click", closeClientView);
  $("cv-prev").addEventListener("click", () => step(-1));
  $("cv-next").addEventListener("click", () => step(1));
  $("judge-dismiss").addEventListener("click", () => judgeMode(false));
  initWhatIf();
  showFdSlab = radioGroup($("cv-fd-slab"), "slab", (value) => {
    state.fdSlab = Number(value);
    const pinned = state.cards.find((c) => c.card_id === state.pinnedId);
    if (pinned && pinned.card_id === FD_CARD_ID) paintClient(pinned);
  });
  document.addEventListener("keydown", onKey);
}
