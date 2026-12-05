// Tab 2 wealth cards: Portfolio Benchmark vs Goals, IPS & Review Schedule, warm recap.
// All figures come from the deterministic engine; every write uses textContent.
import { $, li } from "./ui-kit.js";

const inr = (n) => `₹${Number(n).toLocaleString("en-IN")}`;
const pct = (n) => `${n > 0 ? "+" : ""}${n}%`;
const LABELS = { equity: "Equity", debt: "Debt", hybrid: "Hybrid", gold_liquid: "Gold & liquid" };

function cell(row, text, cls) {
  const td = document.createElement("td");
  td.textContent = text;
  if (cls) td.className = cls;
  row.append(td);
}

function fill(id, items, cls) {
  const list = $(id);
  list.replaceChildren(...items.map((t) => li(t, cls)));
}

function renderBenchmark(b) {
  const r = b.risk;
  $("bench-risk").textContent =
    `${b.client_ref} · ${inr(b.total_value_inr)} · Risk: capacity ${r.capacity}, tolerance ` +
    `${r.tolerance} → ${r.effective} (binding: ${r.binding_constraint})` +
    (r.required_return_exceeds_effective ? " · goals need more return than this risk allows" : "");
  const body = $("bench-alloc");
  body.replaceChildren();
  for (const a of b.allocation) {
    const row = document.createElement("tr");
    cell(row, LABELS[a.asset_class] || a.asset_class);
    cell(row, `${a.actual_pct}%`);
    cell(row, `${a.target_pct}%`);
    cell(row, pct(a.drift_pct), Math.abs(a.drift_pct) > 5 ? "breach" : "");
    body.append(row);
  }
  fill("bench-goals", b.goals.map((g) =>
    `${g.goal}: ${inr(g.inflation_adjusted_target_inr)} in ${g.years} y · ${g.funded_ratio_pct}% ` +
    `funded · +${inr(g.additional_monthly_sip_inr)}/mo or step-up from ` +
    `${inr(g.step_up_10pct_sip_inr)}/mo`));
  fill("bench-flags", [...b.concentration_flags, ...b.protection_flags], "flag");
  $("bench-cite").textContent = `Grounded in ${b.doc_ids.join(", ")} · ${b.assumptions_note}`;
}

function renderIps(card) {
  const { ips, review_schedule: s } = card;
  $("ips-risk").textContent =
    `${ips.purpose} Effective risk: ${ips.risk.effective}; drift band ±${ips.drift_band_pct}%.`;
  fill("ips-bands", ips.target_allocation.map((b) =>
    `${LABELS[b.asset_class] || b.asset_class}: ${b.min_pct}–${b.max_pct}% (target ${b.target_pct}%)`));
  fill("ips-prereq", ips.prerequisites, "");
  fill("ips-review", [
    ...s.items.map((i) => `${i.cadence}: ${i.focus}`),
    ...s.pre_goal_reviews,
    `Life events: ${s.life_event_triggers.join(", ")}`,
  ]);
  $("ips-disclosure").textContent = `${ips.distributor_disclosure} Sources: ${ips.doc_ids.join(", ")}.`;
}

export function renderWealthRecap(wealth, key) {
  if (!wealth) return;
  const el = $("wealth-recap");
  el.textContent = wealth.recap.local[key] || "—";
  el.lang = key.startsWith("pa") ? "pa" : "hi";
}

export function renderWealth(wealth, key) {
  for (const id of ["bench-card", "ips-card", "wealth-recap-card"]) $(id).hidden = !wealth;
  if (!wealth) return;
  renderBenchmark(wealth.portfolio_benchmark);
  renderIps(wealth.ips_review);
  renderWealthRecap(wealth, key);
  fill("wealth-flags", wealth.flags.map((f) => `${f.fix} (${f.doc_id})`), "flag");
}
