// "+ New Walk-In": a 15-second intake for a prospect who is not in the CRM yet.
// Zero PII by design: a first-name alias (or a label) and financial figures only. The server
// rejects PAN, phone, email, Aadhaar and address with a 422 and keeps the record in memory only
// (Reset Demo drops it). On success the walk-in is selected and its brief and ribbon painted.
import { $, toast } from "./ui-kit.js";
import { renderBrief } from "./brief.js";
import { renderRibbon } from "./canvas.js";

const WALKIN_ID = /^C9\d\d$/;
let lastFocus = null;

function fields() {
  return [...$("walkin-form").querySelectorAll("[name]")];
}

export function formPayload() {
  const body = {};
  for (const f of fields()) {
    if (f.type === "checkbox") body[f.name] = f.checked;
    else if ("num" in f.dataset) body[f.name] = Number(f.value || 0);
    else body[f.name] = f.value.trim();
  }
  return body;
}

function fill(sample) {
  for (const f of fields()) {
    if (!(f.name in sample)) continue;
    if (f.type === "checkbox") f.checked = Boolean(sample[f.name]);
    else f.value = String(sample[f.name]);
  }
}

function open() {
  lastFocus = document.activeElement;
  $("walkin-error").textContent = "";
  $("walkin-dialog").hidden = false;
  $("walkin-btn").setAttribute("aria-expanded", "true");
  $("wk-alias").focus();
}

function close() {
  if ($("walkin-dialog").hidden) return;
  $("walkin-dialog").hidden = true;
  $("walkin-btn").setAttribute("aria-expanded", "false");
  (lastFocus || $("walkin-btn")).focus();
}

function trap(e) {
  const nodes = [...$("walkin-form").querySelectorAll("button, input, select")];
  const [first, last] = [nodes[0], nodes[nodes.length - 1]];
  if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
}

function problem(detail) {
  const first = Array.isArray(detail) ? detail[0] : null;
  const field = first && first.loc ? String(first.loc[first.loc.length - 1]) : "";
  if (["pan", "phone", "email", "aadhaar", "address"].includes(field)) {
    return "Identity details are not accepted. Use a first name and figures only.";
  }
  const input = fields().find((f) => f.name === field);
  const label = input ? input.closest("label").firstChild.textContent.trim() : "a field";
  return `Check ${label}: ${first ? first.msg.replace(/^Value error, /, "") : "the form"}.`;
}

function addOption(data) {
  const sel = $("client-select");
  const opt = document.createElement("option");
  opt.value = data.client_id;
  opt.textContent = `${data.display_alias} · ${$("wk-geo").selectedOptions[0].textContent} · walk-in`;
  sel.append(opt);
  sel.value = data.client_id;
}

async function submit(e) {
  e.preventDefault();
  $("walkin-error").textContent = "";
  let resp;
  try {
    resp = await fetch("/api/clients/walkin", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(formPayload()),
    });
  } catch {
    $("walkin-error").textContent = "Could not reach the server. Try again.";
    return;
  }
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    $("walkin-error").textContent = resp.status === 422 ? problem(data.detail) : String(data.detail || "Walk-in not added.");
    return;
  }
  addOption(data);
  renderBrief({ ...data, cached: false });
  if (data.readiness_ribbon) renderRibbon(data.readiness_ribbon);
  $("walk-in-brief").open = true;
  close();
  toast(`Walk-in ${data.display_alias} added. Brief and readiness ready.`);
}

async function sample() {
  try {
    fill(await (await fetch("/api/clients/walkin/sample")).json());
  } catch {
    $("walkin-error").textContent = "Sample unavailable.";
  }
}

// Reset Demo clears walk-ins on the server, so drop them from the picker too.
export function dropWalkins() {
  const sel = $("client-select");
  const wasWalkin = WALKIN_ID.test(sel.value);
  for (const opt of [...sel.options]) if (WALKIN_ID.test(opt.value)) opt.remove();
  if (wasWalkin || !sel.value) sel.value = "C001";
}

export function initWalkin() {
  $("walkin-btn").addEventListener("click", open);
  $("walkin-cancel").addEventListener("click", close);
  $("walkin-sample").addEventListener("click", sample);
  $("walkin-form").addEventListener("submit", submit);
  $("walkin-dialog").addEventListener("keydown", (e) => {
    if (e.key === "Escape") { e.preventDefault(); close(); }
    if (e.key === "Tab") trap(e);
  });
}
