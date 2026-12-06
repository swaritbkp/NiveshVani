// Judge tour strip: five steps across the top of the console. Hidden by default to keep
// the workspace spacious (opt-in via ?tour=1), and always hidden while Client View is open.
import { $ } from "./ui-kit.js";

const KEY = "nv-tour-hidden";
let dismissed = true;

function readDismissed() {
  const params = new URLSearchParams(location.search);
  if (params.get("tour") === "1") return false;
  try {
    const saved = sessionStorage.getItem(KEY);
    return saved === null ? true : saved === "1";
  } catch {
    return true;
  }
}

export function tourForClientView(open) {
  $("judge-tour-strip").hidden = dismissed || open;
}

export function initTour() {
  dismissed = readDismissed();
  tourForClientView(false);
  $("tour-dismiss").addEventListener("click", () => {
    dismissed = true;
    try { sessionStorage.setItem(KEY, "1"); } catch { /* private mode: hide for this page only */ }
    tourForClientView(false);
  });
}
