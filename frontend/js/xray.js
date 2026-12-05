// Session X-Ray in the Agent Loop drawer: counts the coach produced this session (turn
// generation, pre-warm hit, fast-path cards, knowledge engine, outbound checks and leaks,
// co-pilot mode, estimated cost). GET /api/session/{id}/xray returns numbers and labels only.
import { $ } from "./ui-kit.js";

const REFRESH_MS = 2500;
const ROWS = [
  ["turn_generation_id", "Turn generation"],
  ["prewarm_hit", "Pre-warm hit"],
  ["fastpath_hits", "Fast-path cards"],
  ["knowledge_engine", "Knowledge engine"],
  ["outbound_api_calls_checked", "Outbound calls checked"],
  ["outbound_pii_leaks_detected", "Outbound PII leaks"],
  ["copilot_mode", "Co-pilot mode"],
  ["estimated_cost_inr", "Estimated cost"],
];
let getSession = () => "";

function show(value, key) {
  if (value === null || value === undefined) return "ended";
  if (typeof value === "boolean") return value ? "yes" : "no";
  if (key === "estimated_cost_inr") return `₹${Number(value).toFixed(2)}`;
  return String(value).replace(/_/g, " ");
}

export function paintXray(data) {
  const list = $("loop-xray");
  if (!data) {
    const dt = document.createElement("dt");
    dt.textContent = "Status";
    const dd = document.createElement("dd");
    dd.textContent = "Start a meeting to see the X-Ray.";
    list.replaceChildren(dt, dd);
    return;
  }
  list.replaceChildren(...ROWS.flatMap(([key, label]) => {
    const dt = document.createElement("dt");
    dt.textContent = label;
    const dd = document.createElement("dd");
    dd.className = "num";
    dd.dataset.field = key;
    dd.textContent = show(data[key], key);
    if (key === "outbound_pii_leaks_detected") dd.dataset.tone = data[key] ? "warn" : "good";
    return [dt, dd];
  }));
}

async function refresh() {
  if ($("agent-loop").hidden) return;
  const id = getSession();
  if (!id) { paintXray(null); return; }
  try {
    const resp = await fetch(`/api/session/${encodeURIComponent(id)}/xray`);
    paintXray(resp.ok ? await resp.json() : null);
  } catch {
    paintXray(null);
  }
}

export function initXray(sessionGetter) {
  getSession = sessionGetter;
  $("loop-btn").addEventListener("click", () => setTimeout(refresh, 0));
  setInterval(refresh, REFRESH_MS);
}
