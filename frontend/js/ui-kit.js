// Small DOM helpers shared by the tabs. All writes use textContent (no HTML string sinks).
export const $ = (id) => document.getElementById(id);

export function li(text, cls) {
  const el = document.createElement("li");
  if (cls) el.className = cls;
  el.textContent = text;
  return el;
}

export function prepend(list, node, max = 60) {
  list.prepend(node);
  while (list.children.length > max) list.lastElementChild.remove();
}

let toastTimer = null;
export function toast(message, tone = "ok") {
  const el = $("toast");
  el.textContent = message;
  el.className = `toast ${tone}`;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 3500);
}

// WAI-ARIA tabs pattern with roving tabindex.
export function initTabs(onBeforeSwitch) {
  const tabs = [...document.querySelectorAll('[role="tab"]')];
  const select = (tab, focus = true) => {
    if (onBeforeSwitch) onBeforeSwitch();
    for (const t of tabs) {
      const on = t === tab;
      t.setAttribute("aria-selected", String(on));
      t.tabIndex = on ? 0 : -1;
      $(t.getAttribute("aria-controls")).hidden = !on;
    }
    if (focus) tab.focus();
  };
  tabs.forEach((tab, i) => {
    tab.addEventListener("click", (e) => select(tab, Boolean(e && e.isTrusted)));
    tab.addEventListener("keydown", (e) => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (step) { e.preventDefault(); select(tabs[(i + step + tabs.length) % tabs.length]); }
      if (e.key === "Home") { e.preventDefault(); select(tabs[0]); }
      if (e.key === "End") { e.preventDefault(); select(tabs[tabs.length - 1]); }
    });
  });
}
