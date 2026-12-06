// First-page Landing & Interactive User Guide with persistent header ON/OFF toggle.
// Pure createElement/textContent/addEventListener (strict CSP, zero HTML sinks).
import { $ } from "./ui-kit.js";

const STORAGE_KEY = "nv_show_landing";

const STEP_HINTS = [
  "Keep C001 (Ludhiana) ready to go, click + New Walk-In for a 15-second zero-PII intake, or pick C002–C006 for multi-constraint tough cases.",
  "Click 'Client agrees, start live coach' (uses mic or built-in Punjabi simulator audio) or 'Client declines, use quick-tap' for silent mode.",
  "Press 1–4 for the 4 Punjabi beats, T for Ludhiana traffic noise, V for Turn-the-Laptop Client View, or 'Test Client's Tough Case' on C006.",
  "Open Tab 2 (Read-back & approve) for WhatsApp recaps and the NV-XXXXXXXX receipt, then Tab 3 (Branch insights) for the Google ADK agent.",
];

function readStartupPref() {
  try { return localStorage.getItem(STORAGE_KEY) !== "0"; } catch { return true; }
}

function writeStartupPref(on) {
  try { localStorage.setItem(STORAGE_KEY, on ? "1" : "0"); } catch { /* private mode */ }
}

function initialOpen() {
  const params = new URLSearchParams(location.search);
  const g = params.get("guide");
  if (g === "0" || params.get("view") === "cockpit") return false;
  if (g === "1") return true;
  return readStartupPref();
}

function hasOpenOverlay() {
  return !($("client-view-overlay").hidden && $("walkin-dialog").hidden
    && $("token-dialog").hidden && $("agent-loop").hidden);
}

export function isGuideOpen() {
  const guide = $("landing-guide");
  return Boolean(guide && !guide.hidden);
}

export function setGuideOpen(open, { focusTarget = "" } = {}) {
  const guide = $("landing-guide");
  const cockpit = $("cockpit-shell");
  const btn = $("guide-toggle-btn");
  guide.hidden = !open;
  guide.setAttribute("aria-hidden", String(!open));
  cockpit.hidden = open;
  cockpit.setAttribute("aria-hidden", String(open));
  btn.textContent = open ? "Guide: ON" : "Guide: OFF";
  btn.setAttribute("aria-pressed", String(open));
  btn.setAttribute("aria-expanded", String(open));
  if (!open && focusTarget === "cockpit") {
    const target = !$("consent-gate").hidden ? $("consent-yes") : $("client-select");
    target.focus();
  } else if (!open && focusTarget === "toggle") {
    btn.focus();
  }
}

function selectStep(cards, idx) {
  cards.forEach((card, i) => {
    const active = i === idx;
    card.setAttribute("aria-pressed", String(active));
    card.classList.toggle("active", active);
  });
  $("guide-step-hint").textContent = STEP_HINTS[idx] || STEP_HINTS[0];
}

export function initGuide() {
  const chk = $("guide-startup-chk");
  chk.checked = readStartupPref();
  chk.addEventListener("change", () => writeStartupPref(chk.checked));

  $("guide-toggle-btn").addEventListener("click", () => {
    setGuideOpen(!isGuideOpen());
  });
  $("guide-launch-btn").addEventListener("click", () => {
    setGuideOpen(false, { focusTarget: "cockpit" });
  });

  const cards = [...document.querySelectorAll("#guide-steps .guide-step")];
  cards.forEach((card, idx) => {
    card.addEventListener("click", () => selectStep(cards, idx));
  });
  selectStep(cards, 0);

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && isGuideOpen() && !hasOpenOverlay()) {
      e.preventDefault();
      setGuideOpen(false, { focusTarget: "toggle" });
    }
  });

  setGuideOpen(initialOpen());
}
