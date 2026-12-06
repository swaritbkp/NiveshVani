// Tab 3: branch-head insights via the ADK agent (offline router fallback), SVG bar chart.
// All DOM writes use createElement/createElementNS + textContent (zero HTML sinks).
const $ = (id) => document.getElementById(id);
const SVG = "http://www.w3.org/2000/svg";
const TUPLE_RE = /[\[(]\s*['"]([^'"]+)['"]\s*,\s*(\d+)\s*[\])]/g;
const BULLET_RE = /^(?:\d+[.)]\s*|[-*•]\s+)/;

function svgEl(name, attrs) {
  const el = document.createElementNS(SVG, name);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
  return el;
}

function cleanText(raw) {
  return String(raw || "")
    .replace(TUPLE_RE, (_, label, count) => `${label} — ${count} meetings`)
    .replace(/\*\*/g, "")
    .replace(/__/g, "")
    .replace(/`/g, "");
}

function renderBulletItem(line) {
  const li = document.createElement("li");
  const stripped = line.replace(BULLET_RE, "").trim();
  const splitIdx = stripped.search(/\s*[—:\-]\s+/);
  if (splitIdx > 0 && splitIdx < 48) {
    const head = document.createElement("strong");
    head.textContent = stripped.slice(0, splitIdx).trim();
    const rest = stripped.slice(splitIdx).replace(/^\s*[—:\-]\s+/, "");
    li.append(head, document.createTextNode(` — ${rest}`));
  } else {
    li.textContent = stripped;
  }
  return li;
}

function renderAnswer(raw) {
  const host = $("insights-answer");
  host.replaceChildren();
  const cleaned = cleanText(raw).trim();
  if (!cleaned) {
    host.textContent = "Ask a question to see branch insights.";
    return;
  }
  const lines = cleaned.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
  let ul = null;
  for (const line of lines) {
    if (BULLET_RE.test(line)) {
      if (!ul) {
        ul = document.createElement("ul");
        ul.className = "insight-bullets";
        host.append(ul);
      }
      ul.append(renderBulletItem(line));
    } else {
      ul = null;
      const p = document.createElement("p");
      p.className = "insight-para";
      p.textContent = line;
      host.append(p);
    }
  }
}

function renderChart(rows) {
  const host = $("chart");
  host.replaceChildren();
  if (!rows || !rows.length) return;
  const max = Math.max(...rows.map((r) => r.count), 1);
  const rowH = 34;
  const svg = svgEl("svg", { viewBox: `0 0 540 ${rows.length * rowH + 8}`, role: "presentation" });
  rows.forEach((r, i) => {
    const y = i * rowH + 4;
    const w = Math.max(6, (r.count / max) * 290);
    const label = svgEl("text", { x: 0, y: y + 19, class: "chart-label" });
    label.textContent = r.label.replace(/_/g, " ");
    const track = svgEl("rect", { x: 184, y: y + 6, width: 290, height: 16, rx: 4, class: "bar-bg" });
    const bar = svgEl("rect", { x: 184, y: y + 6, width: w, height: 16, rx: 4, class: "bar" });
    const count = svgEl("text", { x: 536, y: y + 19, "text-anchor": "end", class: "chart-count" });
    count.textContent = String(r.count);
    svg.append(label, track, bar, count);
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
    item.textContent = cleanText(tip);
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
    renderAnswer(data.answer);
    $("insights-engine").textContent =
      `${data.meetings_analysed} meetings · answered by ${data.engine.replace(/_/g, " ")}`;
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
