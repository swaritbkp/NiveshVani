// Pre-warm + Walk-In Brief: when the distributor picks a client, warm the server cache so
// the call starts with the ribbon painted and the fast path ready, and show three lines to
// read before walking in, plus three agenda chips to tick off during the meeting.
// PII-free: only the client_id is sent; the brief carries no names.
import { $ } from "./ui-kit.js";

export async function prewarm(clientId) {
  try {
    const resp = await fetch("/api/session/prewarm", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ client_id: clientId }),
    });
    return resp.ok ? await resp.json() : null;
  } catch {
    return null;
  }
}

// Three agenda items from the brief: the goal to size, the first readiness gap, the close.
export function agendaFrom(lines) {
  const goal = (lines[2] || "").split(":")[0].trim();
  const gap = (lines[1] || "").split(" · ").find((p) => /gap|missing/i.test(p));
  return [
    goal ? `Size the goal: ${goal}` : "Size the main goal",
    gap ? `Close the gap: ${gap.toLowerCase()}` : "Confirm the risk profile",
    "Lock a starter SIP and step-up",
  ];
}

function chip(text) {
  const item = document.createElement("li");
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "agenda-chip";
  btn.setAttribute("aria-pressed", "false");
  btn.textContent = text;
  btn.addEventListener("click", () => {
    btn.setAttribute("aria-pressed", String(btn.getAttribute("aria-pressed") !== "true"));
  });
  item.append(btn);
  return item;
}

export function renderBrief(data) {
  const list = $("brief-list");
  $("tough-btn").disabled = !(data && data.tough_case);
  $("tough-btn").title = data && data.tough_case ? data.tough_case : "Pick a tough case (C002 to C006) in the client list";
  if (!data) {
    list.replaceChildren(Object.assign(document.createElement("li"), { textContent: "Brief unavailable." }));
    $("agenda-chips").replaceChildren();
    $("brief-ms").textContent = "";
    return;
  }
  list.replaceChildren(...data.walk_in_brief.map((line) => {
    const item = document.createElement("li");
    item.textContent = line;
    return item;
  }));
  $("agenda-chips").replaceChildren(...(data.agenda_chips || agendaFrom(data.walk_in_brief)).map(chip));
  $("brief-ms").textContent = data.cached ? "cached" : `warmed in ${Math.round(data.prewarm_ms)} ms`;
}

export async function warmClient(clientId) {
  $("walk-in-brief").open = true;
  renderBrief(await prewarm(clientId));
}

// The brief collapses when the call starts (consent either way) and reopens on reset.
export function initBrief() {
  const collapse = () => { $("walk-in-brief").open = false; };
  $("consent-yes").addEventListener("click", collapse);
  $("consent-no").addEventListener("click", collapse);
}
