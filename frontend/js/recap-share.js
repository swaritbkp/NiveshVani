// Tab 2 hand-off: the Commitment Receipt pill (same NV code as the take-home and the audit
// packet) and "Copy WhatsApp Recap" in the chosen script. Nothing is ever sent from here: the
// distributor pastes the recap into WhatsApp themselves. textContent only.
import { $, toast } from "./ui-kit.js";

const VARIANT = { en_roman: "en_roman", pa: "pa_native", hi: "hi_native" };
let variants = null;

export function chosenScript() {
  return $("takehome-lang").value;
}

export function setVariants(v) {
  variants = v || null;
  $("copy-recap-btn").disabled = !variants;
}

export function showReceipt(code) {
  const pill = $("receipt-pill");
  pill.textContent = code ? `Commitment Receipt: ${code}` : "";
  pill.hidden = !code;
}

function selectRecap() {
  const range = document.createRange();
  range.selectNodeContents($("recap"));
  const sel = window.getSelection();
  sel.removeAllRanges();
  sel.addRange(range);
}

async function copy() {
  const text = variants ? variants[VARIANT[chosenScript()]] || "" : "";
  if (!text) return;
  $("recap").textContent = text;
  try {
    if (!navigator.clipboard) throw new Error("no clipboard");
    await navigator.clipboard.writeText(text);
    toast("Copied. Paste it into WhatsApp yourself.");
  } catch {
    selectRecap();
    toast("Copy is blocked here. The recap is selected: press Ctrl+C or long-press to copy.", "warn");
  }
}

export function initRecapShare() {
  $("copy-recap-btn").addEventListener("click", copy);
}
