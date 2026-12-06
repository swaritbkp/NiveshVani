// Client View FD-vs-inflation card: the client picks their tax slab (0/10/20/30%) and the bars,
// the readout and "Check the math" all repaint from one calculation. The maths mirrors
// backend/wealth_math.py calc_post_tax_real_return and fairness_views.fd_real_line exactly:
//   post = round(rate × (1 − slab), 2);  real = round(((1 + post_raw) / (1 + infl) − 1) × 100, 2)
// so 30% → −2.87%, 20% → −2.22%, 10% → −1.57%, 0% → −0.93% at 7% FD and 8% inflation.
export const FD_CARD_ID = "empathy_fd";
export const FD_RATE_PCT = 7;
export const FD_INFLATION_PCT = 8; // wealth_math.DEFAULT_EDUCATION_INFLATION_PCT
export const SLABS = [0, 10, 20, 30];

const r2 = (x) => Math.round((x + Number.EPSILON) * 100) / 100;
const g = (x) => String(r2(x)); // Python's :g for these 2-dp values

export function fdReal(slabPct, ratePct = FD_RATE_PCT, inflPct = FD_INFLATION_PCT) {
  const postRaw = (ratePct / 100) * (1 - slabPct / 100);
  return { post: r2(ratePct * (1 - slabPct / 100)), real: r2(((1 + postRaw) / (1 + inflPct / 100) - 1) * 100) };
}

// The slab the server traced (session tax facts), else the card's 30% default.
export function slabOf(card) {
  const inputs = card?.client_safe_view?.evaluation_trace?.inputs || [];
  const hit = inputs.map((s) => /^Tax slab (\d+)%$/.exec(s)).find(Boolean);
  const slab = hit ? Number(hit[1]) : 30;
  return SLABS.includes(slab) ? slab : 30;
}

export function fdBars(slab) {
  const { post, real } = fdReal(slab);
  return [
    { label: `FD after tax (${FD_RATE_PCT}% at ${slab}% slab)`, value_text: `${g(post)}%`, pct: post * 10, tone: "neutral" },
    { label: "Education inflation", value_text: `${FD_INFLATION_PCT}%`, pct: FD_INFLATION_PCT * 10, tone: "warn" },
    { label: "Real return after inflation", value_text: `${g(real)}%`, tone: "warn" },
  ];
}

export function fdTrace(trace, slab) {
  const { post, real } = fdReal(slab);
  const sign = real < 0 ? "−" : "+";
  return {
    ...trace,
    inputs: [`FD rate ${FD_RATE_PCT}%`, `Tax slab ${slab}%`, `Inflation ${FD_INFLATION_PCT}%`],
    formula: `FD ${FD_RATE_PCT}% × (1 − ${slab}% tax) = ${g(post)}% → ${sign}${g(Math.abs(real))}% real after ${FD_INFLATION_PCT}% inflation`,
    result: `Post-tax ${g(post)}%, real ${g(real)}% a year`,
  };
}

// The FD card with its bars and trace recomputed for `slab`; any other card unchanged.
export function withSlab(card, slab) {
  if (!card || card.card_id !== FD_CARD_ID || !card.client_safe_view) return card;
  const v = card.client_safe_view;
  const view = { ...v, bars_or_points: fdBars(slab) };
  if (v.evaluation_trace) view.evaluation_trace = fdTrace(v.evaluation_trace, slab);
  return { ...card, client_safe_view: view };
}
