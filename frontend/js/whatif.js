// Client View what-if (goal and plan cards): SIP, yearly step-up, horizon, inflation, assumed
// return and the client's tax slab. Read-only: POST /api/wealth/what-if runs deterministic
// wealth_math on the server, including the FD-after-tax comparison for the chosen slab, and
// refreshes the client-proof panel (market-dip stress test, cost of waiting) on the same inputs.
// Numbers only travel; textContent only on the way back.
import { $ } from "./ui-kit.js";
import { radioGroup } from "./controls.js";
import { scheduleProof } from "./client-proof.js";

const DEBOUNCE_MS = 120;
const SLIDERS = ["wi-sip", "wi-step", "wi-years", "wi-infl", "wi-cagr"];
const WITH_SEED = ["goal_math", "closure_plan"];
let seed = null;
let slab = 30;
let timer = 0;
let seq = 0;
let showSlab = () => {};
const inr = (n) => `₹${Math.round(Number(n) || 0).toLocaleString("en-IN")}`;

function readInputs() {
  return {
    ...seed,
    monthly_sip_inr: Number($("wi-sip").value),
    step_up_pct: Number($("wi-step").value),
    years: Number($("wi-years").value),
    inflation_pct: Number($("wi-infl").value),
    expected_cagr_pct: Number($("wi-cagr").value),
    tax_slab_pct: slab,
  };
}

function labels() {
  $("wi-sip-out").textContent = `${inr($("wi-sip").value)} a month`;
  $("wi-step-out").textContent = `${$("wi-step").value}%`;
  $("wi-years-out").textContent = `${$("wi-years").value} years`;
  $("wi-infl-out").textContent = `${$("wi-infl").value}%`;
  $("wi-cagr-out").textContent = `${$("wi-cagr").value}% a year`;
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
    $("wi-fd").textContent = r.fd ? `Same money in an FD: ${r.fd.formula}` : "";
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
  if (seed) scheduleProof(readInputs());
}

// Show the controls for the pinned goal or plan card; hide them for every other card.
export function showWhatIf(card) {
  const on = Boolean(card && WITH_SEED.includes(card.card_type) && card.what_if_seed);
  $("cv-whatif").hidden = !on;
  if (!on) { seed = null; return; }
  seed = { ...card.what_if_seed };
  $("wi-sip").value = String(seed.monthly_sip_inr);
  $("wi-step").value = String(seed.step_up_pct);
  $("wi-years").value = String(seed.years);
  $("wi-infl").value = String(seed.inflation_pct ?? 8);
  $("wi-cagr").value = String(seed.expected_cagr_pct ?? 12);
  showSlab(slab);
  labels();
  compute();
  scheduleProof(readInputs());
}

export function initWhatIf() {
  for (const id of SLIDERS) $(id).addEventListener("input", schedule);
  showSlab = radioGroup($("wi-tax"), "slab", (value) => {
    slab = Number(value);
    if (seed) schedule();
  });
}
