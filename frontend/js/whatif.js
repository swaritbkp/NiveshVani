// Client View what-if sliders (goal_math cards only): SIP, yearly step-up, horizon.
// Read-only: POST /api/wealth/what-if runs deterministic wealth_math on the server.
// Numbers only travel; textContent only on the way back.
import { $ } from "./ui-kit.js";

const DEBOUNCE_MS = 120;
let seed = null;
let timer = 0;
let seq = 0;
const inr = (n) => `₹${Math.round(Number(n) || 0).toLocaleString("en-IN")}`;

function readInputs() {
  return {
    ...seed,
    monthly_sip_inr: Number($("wi-sip").value),
    step_up_pct: Number($("wi-step").value),
    years: Number($("wi-years").value),
  };
}

function labels() {
  $("wi-sip-out").textContent = `${inr($("wi-sip").value)}/mo`;
  $("wi-step-out").textContent = `${$("wi-step").value}%`;
  $("wi-years-out").textContent = `${$("wi-years").value} yrs`;
}

async function compute() {
  const mine = ++seq;
  try {
    const resp = await fetch("/api/wealth/what-if", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(readInputs()),
    });
    if (!resp.ok || mine !== seq) return;
    const r = await resp.json();
    $("wi-target").textContent = inr(r.target_inr);
    $("wi-projected").textContent = inr(r.projected_corpus_inr);
    $("wi-funded").textContent = `${r.funded_pct}%`;
    $("wi-note").textContent = r.note;
    $("wi-note").dataset.tone = r.step_up_bridges_gap ? "good" : r.gap_inr > 0 ? "warn" : "good";
  } catch {
    $("wi-note").textContent = "What-if is unavailable right now.";
  }
}

function schedule() {
  labels();
  clearTimeout(timer);
  timer = setTimeout(compute, DEBOUNCE_MS);
}

// Show the sliders for the pinned goal card; hide them for every other card.
export function showWhatIf(card) {
  const on = Boolean(card && card.card_type === "goal_math" && card.what_if_seed);
  $("cv-whatif").hidden = !on;
  if (!on) { seed = null; return; }
  seed = { ...card.what_if_seed };
  $("wi-sip").value = String(seed.monthly_sip_inr);
  $("wi-step").value = String(seed.step_up_pct);
  $("wi-years").value = String(seed.years);
  labels();
  compute();
}

export function initWhatIf() {
  for (const id of ["wi-sip", "wi-step", "wi-years"]) $(id).addEventListener("input", schedule);
}
