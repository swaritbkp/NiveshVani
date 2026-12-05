// Judge tour strip: five steps across the top of the console. Dismissible for this tab, and
// always hidden while the Client View is open (it is distributor chrome, never client-facing).
import { $ } from "./ui-kit.js";

const KEY = "nv-tour-hidden";
let dismissed = false;

function readDismissed() {
  try { return sessionStorage.getItem(KEY) === "1"; } catch { return false; }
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
