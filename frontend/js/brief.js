// Pre-warm + Walk-In Brief: when the distributor picks a client, warm the server cache so
// the call starts with the ribbon painted and the fast path ready, and show three lines to
// read before walking in. PII-free: only the client_id is sent; the brief carries no names.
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

function render(data) {
  const list = $("brief-list");
  if (!data) {
    list.replaceChildren(Object.assign(document.createElement("li"), { textContent: "Brief unavailable." }));
    $("brief-ms").textContent = "";
    return;
  }
  list.replaceChildren(...data.walk_in_brief.map((line) => {
    const item = document.createElement("li");
    item.textContent = line;
    return item;
  }));
  $("brief-ms").textContent = data.cached ? "cached" : `warmed in ${Math.round(data.prewarm_ms)} ms`;
}

export async function warmClient(clientId) {
  $("walk-in-brief").open = true;
  render(await prewarm(clientId));
}

// The brief collapses when the call starts (consent either way) and reopens on reset.
export function initBrief() {
  const collapse = () => { $("walk-in-brief").open = false; };
  $("consent-yes").addEventListener("click", collapse);
  $("consent-no").addEventListener("click", collapse);
}
