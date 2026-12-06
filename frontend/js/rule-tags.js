// Tough-case rule IDs → short human pill labels for the private Moment Card (C006 and friends).
// Backend rule IDs never change; only their on-screen label does. Unmapped IDs fall back to
// Title Case, so a new rule still reads cleanly without a frontend release.
export const RULE_LABELS = {
  "sme-ringfence": "Ring-fence SME Cash",
  "sme-stp": "₹12L Staggered STP",
  "mwp-awareness": "MWP Act Cover",
  "sme-mwp-awareness": "MWP Act Cover",
  "thematic-satellite": "Cap Thematic ≤10%",
  "thematic-satellite-cap": "Cap Thematic ≤10%",
  "cap-nfo-nav": "NFO ≠ Cheap",
  "nfo-nav-myth": "NFO ≠ Cheap",
  "myth-equity-horizon": "Horizon Guard",
  "equity-horizon-mismatch": "Horizon Guard",
  "mismatch-100pct-equity": "Balanced Allocation",
};
const RULE_ID = /^[a-z0-9]+(?:[-_][a-z0-9]+)+$/;

export const isRuleId = (s) => RULE_ID.test(String(s).trim());

export function ruleLabel(id) {
  const key = String(id).trim().toLowerCase().replace(/_/g, "-");
  if (RULE_LABELS[key]) return RULE_LABELS[key];
  return key.split("-").filter(Boolean).map((w) => w[0].toUpperCase() + w.slice(1)).join(" ");
}

// "sme_ringfence · sme_stp" → ["sme_ringfence", "sme_stp"] when every token is a rule ID, else null.
export function ruleTokens(text) {
  const parts = String(text || "").split("·").map((s) => s.trim()).filter(Boolean);
  return parts.length && parts.every(isRuleId) ? parts : null;
}
