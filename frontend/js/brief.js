// Pre-warm: when the distributor picks a client, warm the server cache so the call
// starts with the ribbon painted and the fast path ready. PII-free: client_id only.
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
