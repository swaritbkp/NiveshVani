// Client View fairness surfaces: trust banner (English, own script, roman), the "Check the
// math" drawer built from each card's evaluation_trace, the fairness footer, and the
// Ready-to-Close strip. Only client-safe fields are read; every write is textContent.
import { $ } from "./ui-kit.js";
import { radioGroup } from "./controls.js";

let banner = null;
let fairNote = "";
let readyPlan = null;
let script = "en_roman";
const inr = (n) => `₹${Math.round(Number(n) || 0).toLocaleString("en-IN")}`;

export function setFairness(cfg) {
  banner = cfg && cfg.fairness ? cfg.fairness.trust_banner : null;
  fairNote = cfg && cfg.fairness ? cfg.fairness.fairness_note : "";
}

// Script switcher: EN + Roman, Gurmukhi or Devanagari. The card's own native line shows only
// when it is in the chosen script (cards carry the meeting language's script).
export function paintTrust(lang) {
  const local = script === "en_roman" ? "" : script;
  $("cv-trust-en").textContent = banner ? banner.en : "";
  $("cv-trust-local").textContent = banner && local ? banner[local] || "" : "";
  $("cv-trust-local").lang = local || "en";
  $("cv-trust-roman").textContent = banner && !local ? banner.roman : "";
  const cardScript = lang === "pa" ? "pa" : "hi";
  $("cv-local").hidden = script !== cardScript;
  $("cv-roman").hidden = script !== "en_roman";
  $("client-view-overlay").dataset.script = script;
}

export function initScript(onChange) {
  const show = radioGroup($("cv-script"), "script", (value) => {
    script = value;
    paintTrust($("lang-select").value);
    onChange(value);
  });
  show(script);
}

function line(id, text) { $(id).textContent = text || "—"; }

export function paintTrace(card) {
  const trace = card && card.client_safe_view ? card.client_safe_view.evaluation_trace : null;
  const drawer = $("cv-math");
  drawer.hidden = !trace;
  if (!trace) drawer.open = false;
  if (trace) {
    line("cv-math-inputs", (trace.inputs || []).join("; "));
    line("cv-math-formula", trace.formula);
    line("cv-math-result", trace.result);
    line("cv-math-risk", trace.binding_risk);
    line("cv-math-ruled", trace.ruled_out);
    line("cv-math-doc", trace.doc_id);
  }
  $("cv-fair").textContent = (trace && trace.fairness_note) || fairNote;
}

function row(term, value) {
  const wrap = document.createElement("div");
  const dt = document.createElement("dt");
  const dd = document.createElement("dd");
  dt.textContent = term;
  dd.textContent = value;
  wrap.append(dt, dd);
  return wrap;
}

export function paintReady() {
  const plan = readyPlan;
  $("cv-ready").hidden = !plan;
  if (!plan) { $("cv-ready-list").replaceChildren(); return; }
  const rows = [
    row("Starter SIP", `${inr(plan.starter_sip_inr)} a month, rising ${plan.step_up_pct}% each year`),
    row("First step today", plan.first_action_today),
    row("Next review", plan.next_review_date),
  ];
  if (plan.agreed_goal) rows.unshift(row("Goal", plan.agreed_goal));
  $("cv-ready-list").replaceChildren(...rows);
}

export function setReadyPlan(plan) {
  readyPlan = plan && plan.starter_sip_inr ? plan : null;
  if (!$("client-view-overlay").hidden) paintReady();
}

export function clearReadyPlan() { readyPlan = null; paintReady(); }
