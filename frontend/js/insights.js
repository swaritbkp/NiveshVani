// Tab 3: branch-head insights via the ADK agent (offline router fallback), SVG bar chart.
const $ = (id) => document.getElementById(id);
const SVG = "http://www.w3.org/2000/svg";

function svgEl(name, attrs) {
  const el = document.createElementNS(SVG, name);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
  return el;
}

function renderChart(rows) {
  const host = $("chart");
  host.replaceChildren();
  if (!rows || !rows.length) return;
  const max = Math.max(...rows.map((r) => r.count));
  const rowH = 30;
  const svg = svgEl("svg", { viewBox: `0 0 520 ${rows.length * rowH + 8}`, role: "presentation" });
  rows.forEach((r, i) => {
    const y = i * rowH + 4;
    const w = Math.max(4, (r.count / max) * 300);
    const label = svgEl("text", { x: 0, y: y + 18 });
    label.textContent = r.label.replace(/_/g, " ");
    const bar = svgEl("rect", { x: 180, y: y + 4, width: w, height: 18, class: "bar" });
    const count = svgEl("text", { x: 186 + w, y: y + 18 });
    count.textContent = String(r.count);
    svg.append(label, bar, count);
  });
  host.append(svg);
  host.setAttribute(
    "aria-label",
    `Top objections: ${rows.map((r) => `${r.label.replace(/_/g, " ")} ${r.count}`).join(", ")}`,
  );
}

function renderFollowups(rows) {
  const list = $("followups");
  list.replaceChildren();
  for (const r of rows || []) {
    const item = document.createElement("li");
    item.textContent = `${r.due} · ${r.client_id} · ${r.city} · ${r.meeting_id}`;
    list.append(item);
  }
  if (!list.children.length) {
    const item = document.createElement("li");
    item.textContent = "No overdue follow-ups.";
    list.append(item);
  }
}

// Executive overview: anonymized rates and counts from the coaching synthesizer.
function renderOverview(c) {
  if (!c) return;
  const pct = (v) => (typeof v === "number" ? `${v}%` : "—");
  $("kpi-closure").textContent = pct(c.closure_rate_pct);
  $("kpi-starter").textContent = pct(c.starter_sip_conversion_pct);
  $("kpi-critic").textContent = pct(c.critic_pass_rate_pct);
  $("kpi-nominee").textContent = String(c.nominee_gaps);
  $("kpi-protection").textContent = String(c.protection_gaps);
  $("coach-tips").replaceChildren(...(c.coaching_tips || []).map((tip) => {
    const item = document.createElement("li");
    item.textContent = tip;
    return item;
  }));
}

async function ask(question) {
  const q = question.trim().slice(0, 400);
  if (q.length < 2) return;
  $("insights-answer").textContent = "Thinking…";
  try {
    const resp = await fetch("/api/branch-insights", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: q }),
    });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const data = await resp.json();
    $("insights-answer").textContent = data.answer;
    $("insights-engine").textContent =
      `${data.meetings_analysed} meetings, answered by ${data.engine.replace(/_/g, " ")}`;
    renderChart(data.chart);
    renderOverview(data.coaching);
    renderFollowups(data.followups);
  } catch (err) {
    $("insights-answer").textContent = `Insights unavailable: ${err.message}`;
  }
}

export function initInsights() {
  document.querySelectorAll(".chip.ask").forEach((chip) => {
    chip.addEventListener("click", () => ask(chip.textContent));
  });
  $("insights-form").addEventListener("submit", (e) => {
    e.preventDefault();
    ask($("insights-input").value);
  });
  $("tab-insights-btn").addEventListener("click", () => {
    if (!$("chart").children.length) ask("What are the top objections this month?");
  }, { once: true });
}
