// Tab 2: read-back draft, inline/voice corrections with diff highlight, escalate, approve & sync.
import { markAct } from "./demo-ui.js";
import { $ } from "./ui-kit.js";
import { renderWealth, renderWealthRecap } from "./wealth-cards.js";
import { chosenScript, initRecapShare, setVariants, showReceipt } from "./recap-share.js";

// The server bounds the draft at ~6 s (backend/draft_pipeline.py); 15 s here means a dead
// network or a stuck instance can never leave Tab 2 frozen on "Drafting…".
export const DRAFT_TIMEOUT_MS = 15000;

async function postJson(url, body, timeoutMs = 0) {
  const ctl = timeoutMs ? new AbortController() : null;
  const timer = ctl ? setTimeout(() => ctl.abort(), timeoutMs) : 0;
  try {
    const resp = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: ctl ? ctl.signal : undefined,
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(data.detail ? JSON.stringify(data.detail) : `HTTP ${resp.status}`);
    return data;
  } catch (err) {
    if (err && err.name === "AbortError") throw new Error(`no reply in ${timeoutMs / 1000} s`);
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

// Specialist audit badge: math, fairness, concision and how many critic revisions ran.
const BADGES = [
  ["math_verified", "Math verified", "Math needs review"],
  ["fairness_passed", "Fair & SEBI-clean", "Fairness needs review"],
  ["concise_ok", "Concise", "Too long"],
];

function renderSpecialists(audit) {
  const box = $("specialist-badge");
  box.replaceChildren();
  box.hidden = !audit;
  if (!audit) return;
  for (const [key, ok, bad] of BADGES) {
    const pill = document.createElement("span");
    pill.className = `spec-pill ${audit[key] ? "ok" : "warn"}`;
    pill.dataset.check = key;
    pill.textContent = `${audit[key] ? "✓" : "!"} ${audit[key] ? ok : bad}`;
    box.append(pill);
  }
  const rev = document.createElement("span");
  rev.className = "spec-pill";
  rev.dataset.check = "revisions_made";
  rev.textContent = `${audit.revisions_made} critic revision${audit.revisions_made === 1 ? "" : "s"}`;
  box.append(rev);
}

// Next-Action Close-Out: the agreed plan the client will receive on the Take-Home Sheet.
function renderCloseout(plan) {
  $("closeout-card").hidden = !plan;
  if (!plan) return;
  const inr = `₹${Number(plan.starter_sip_inr).toLocaleString("en-IN")}`;
  const rows = [
    ["Agreed goal", plan.agreed_goal],
    ["Starter SIP", `${inr} a month on day ${plan.sip_date || 5}, +${plan.step_up_pct}% each year`],
    ["First action today", plan.first_action_today],
    ["Next review", plan.next_review_date],
  ];
  $("closeout-list").replaceChildren(...rows.map(([term, value]) => {
    const wrap = document.createElement("div");
    const dt = document.createElement("dt");
    const dd = document.createElement("dd");
    dt.textContent = term;
    dd.textContent = value;
    wrap.append(dt, dd);
    return wrap;
  }));
}

export function initReadback(meeting) {
  let draft = null;
  let voiceText = "";
  let auditRecord = "";

  const renderRecap = () => {
    if (!draft) return;
    const key = `${$("recap-lang").value}_${$("recap-script").value}`;
    const recap = $("recap");
    recap.textContent = draft.whatsapp_recap[key] || "—";
    recap.lang = key.startsWith("pa") ? "pa" : "hi";
    renderWealthRecap(draft.wealth, key);
  };

  const renderDiffs = (diffs) => {
    const list = $("diffs");
    list.replaceChildren();
    for (const d of diffs) {
      const item = document.createElement("li");
      const del = document.createElement("del");
      const ins = document.createElement("ins");
      del.textContent = d.old;
      ins.textContent = d.new;
      item.append(`${d.field.replace(/_/g, " ")} (${d.source}): `, del, " → ", ins);
      list.append(item);
    }
  };

  const requestDraft = async () => {
    $("ack").textContent = "Drafting…";
    $("draft-btn").disabled = true;
    auditRecord = "";
    $("audit-btn").disabled = true;
    $("takehome-btn").disabled = true;
    $("approve-btn").disabled = true;
    showReceipt("");
    setVariants(null);
    try {
      draft = await postJson("/api/post-meeting", {
        client_id: meeting.clientId,
        session_id: meeting.sessionId.slice(0, 64),
        language: $("recap-lang").value,
        transcript: meeting.transcript.slice(-200),
        goal_amount_inr: meeting.goalAmount,
        years: meeting.years,
        sip_amount_inr: meeting.sipAmount,
        corrections: meeting.corrections.slice(0, 10),
        voice_correction_text: voiceText,
      }, DRAFT_TIMEOUT_MS);
      $("summary").textContent = draft.summary_en;
      renderSpecialists(draft.specialist_audit);
      setVariants(draft.whatsapp_variants);
      renderCloseout(draft.closure_plan);
      renderWealth(draft.wealth, `${$("recap-lang").value}_${$("recap-script").value}`);
      renderRecap();
      renderDiffs(draft.corrections);
      $("sip-input").value = draft.fields.sip_amount_inr;
      const flags = draft.compliance.rules || [];
      $("ack").textContent = flags.length
        ? `Review needed: ${flags.join(", ")}. Nothing is sent until you approve.`
        : "Draft ready. Nothing is sent until you approve.";
      $("approve-btn").disabled = false;
      if (draft.escalate) $("escalate-btn").classList.add("primary");
    } catch (err) {
      $("ack").textContent = `Draft failed: ${err.message}. Press "Draft read-back" to retry.`;
    } finally {
      $("draft-btn").disabled = false;
    }
  };

  initRecapShare();
  $("draft-btn").addEventListener("click", requestDraft);
  $("recap-lang").addEventListener("change", () => (draft ? requestDraft() : null));
  $("recap-script").addEventListener("change", renderRecap);

  $("correction-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const typed = Number($("sip-input").value);
    const current = draft ? draft.fields.sip_amount_inr : meeting.sipAmount;
    if (Number.isFinite(typed) && typed >= 100 && typed !== current) {
      meeting.corrections = meeting.corrections.filter((c) => c.field !== "sip_amount_inr");
      meeting.corrections.push({ field: "sip_amount_inr", old: String(meeting.sipAmount), new: String(typed) });
    }
    voiceText = $("voice-input").value.trim().slice(0, 300);
    requestDraft();
  });

  $("escalate-btn").addEventListener("click", async () => {
    try {
      const res = await postJson("/api/escalate", {
        client_id: meeting.clientId,
        reason: "Client asked about PMS / advisory beyond MFD scope",
        product_requested: "PMS",
      });
      $("ack").textContent = `Escalated to Branch Head · task ${res.task_id}`;
    } catch (err) {
      $("ack").textContent = `Escalation failed: ${err.message}`;
    }
  });

  $("approve-btn").addEventListener("click", async () => {
    if (!draft) return;
    $("approve-btn").disabled = true;
    $("ack").textContent = "Syncing to CRM…";
    try {
      const ack = await postJson("/api/post-meeting/approve", { draft_id: draft.draft_id });
      markAct("crm sync approved");
      auditRecord = ack.record_id || "";
      showReceipt(ack.commitment_receipt_id);
      $("audit-btn").disabled = !auditRecord;
      $("takehome-btn").disabled = !auditRecord;
      const replay = ack.idempotent_replay ? " (idempotent replay)" : "";
      $("ack").textContent =
        `CRM ${ack.status}, record ${ack.record_id}, HMAC ${ack.signature_verified ? "verified" : "unverified"}` +
        `, ${ack.webhook_latency_ms} ms${replay}. Send the WhatsApp recap yourself; it is never auto-sent.`;
      navigator.clipboard?.writeText($("recap").textContent).catch(() => {});
    } catch (err) {
      $("ack").textContent = `Sync failed: ${err.message}`;
      $("approve-btn").disabled = false;
    }
  });

  // Client Take-Home Sheet: the agreed plan in plain words (static, escaped, CSP-locked page).
  $("takehome-btn").addEventListener("click", () => {
    if (auditRecord) {
      const lang = encodeURIComponent(chosenScript());
      window.open(`/api/meetings/${encodeURIComponent(auditRecord)}/client-summary?lang=${lang}`, "_blank", "noopener");
    }
  });

  // Static, escaped HTML packet (consent, risk trace, diff, citations, Zero-PII counters).
  $("audit-btn").addEventListener("click", () => {
    if (auditRecord) window.open(`/api/meetings/${encodeURIComponent(auditRecord)}/audit-packet`, "_blank", "noopener");
  });
}
