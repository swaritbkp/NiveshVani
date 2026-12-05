// Client-proof panel under the what-if sliders: a 20% market-dip stress test and the cost of
// waiting 12 months. POST /api/wealth/client-proof is pure maths on the server (no CRM, no
// LLM, no client identity): only the goal numbers and slider values travel. textContent only.
import { $ } from "./ui-kit.js";

const DEBOUNCE_MS = 120;
let timer = 0;
let seq = 0;
const inr = (n) => `₹${Math.round(Number(n) || 0).toLocaleString("en-IN")}`;

export function proofBody(i) {
  return {
    goal_amount_today_inr: Number(i.goal_amount_today_inr),
    years: Math.round(Number(i.years)),
    inflation_pct: Number(i.inflation_pct ?? 8),
    expected_cagr_pct: Math.min(14, Number(i.expected_cagr_pct ?? 12)),
    existing_earmarked_inr: Number(i.existing_earmarked_inr || 0),
    monthly_sip_inr: Math.max(500, Number(i.monthly_sip_inr)),
    step_up_pct: Number(i.step_up_pct || 0),
    delay_months: 12,
    dip_year: 2,
    dip_pct: 20,
  };
}

function bar(id, value, top) {
  $(id).style.width = `${Math.max(2, Math.min(100, (value / top) * 100)).toFixed(1)}%`;
}

function paint(r) {
  const d = r.market_dip_stress_test;
  const w = r.cost_of_waiting;
  const top = Math.max(d.steady_corpus_inr, d.stress_corpus_inr, 1);
  $("dip-steady").textContent = inr(d.steady_corpus_inr);
  $("dip-stress").textContent = inr(d.stress_corpus_inr);
  bar("dip-steady-bar", d.steady_corpus_inr, top);
  bar("dip-stress-bar", d.stress_corpus_inr, top);
  $("dip-facts").textContent =
    `At the worst point the pot is ${Math.abs(d.dip_trough_drawdown_pct)}% below the steady path. ` +
    `The same SIP buys ${d.extra_units_bought_in_dip_pct}% more units in the dip, and the last ` +
    `${d.glide_path_protected_months} months move into debt to protect the deadline.`;
  const months = w.delay_months_applied;
  $("wait-line").textContent = w.extra_monthly_sip_inr > 0
    ? `Start Today ${inr(w.sip_start_now_inr)}/mo vs Wait ${months} Months ${inr(w.sip_after_delay_inr)}/mo (+${inr(w.extra_monthly_sip_inr)}/mo)`
    : w.line;
  $("wait-note").textContent = w.note || "";
  $("proof-note").textContent = r.disclaimer;
}

async function run(inputs) {
  const mine = ++seq;
  try {
    const resp = await fetch("/api/wealth/client-proof", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(proofBody(inputs)),
    });
    if (!resp.ok || mine !== seq) return;
    paint(await resp.json());
  } catch {
    $("proof-note").textContent = "The stress test is unavailable right now.";
  }
}

export function scheduleProof(inputs) {
  clearTimeout(timer);
  timer = setTimeout(() => run(inputs), DEBOUNCE_MS);
}
