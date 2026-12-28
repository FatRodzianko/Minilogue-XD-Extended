// The page: choose Korg's file, patch it, download the result. patcher.js does the patching.
import { WrongFile, identify, load, patch } from "./patcher.js";

const DATA = "extended-2.16.json";
const MOST = 16 << 20;                                  // enough to recognize any file
const $ = (id) => document.getElementById(id);
const state = { data: null, input: null, url: null, turn: 0 };

function show(el, kind, text, title) {
  el.className = `msg ${kind}`;
  el.textContent = text;
  if (title) {
    const b = document.createElement("strong");
    b.textContent = title;
    el.prepend(b, document.createElement("br"));
  }
  el.hidden = false;
}

const fault = (e) => "Something went wrong, so there's no file to download. This is a fault in the patcher. " +
  `Please report it on GitHub with this text: ${e.message}`;

function clearResult() {
  if (state.url) URL.revokeObjectURL(state.url);
  state.url = null;
  for (const id of ["result-status", "facts", "download"]) $(id).hidden = true;
  $("download").removeAttribute("href");
}

function ready() {
  const on = state.input !== null;
  $("patch").hidden = false;
  $("patch").disabled = !on;
  $("patch-hint").hidden = false;
  $("patch-hint").textContent = on ? "Takes a moment." : "Choose your Korg firmware first.";
}

async function choose(file) {
  const turn = ++state.turn, status = $("file-status");  // a later choice wins over a slower earlier one
  state.input = null;
  clearResult();
  ready();
  show(status, "info", "Checking...", file.name);
  let kind = "ok", text = "This is Korg's unmodified minilogue xd 2.10 file. Ready to patch.", bytes = null;
  try {
    const part = file.size <= MOST ? file : new Blob([file.slice(0, MOST - 512), file.slice(-512)]);
    try {
      bytes = new Uint8Array(await part.arrayBuffer());
    } catch {
      throw new WrongFile("The browser couldn't read this. Choose the file itself, not a folder.");
    }
    await identify(bytes, state.data);
  } catch (e) {
    kind = "bad";
    text = e instanceof WrongFile ? e.message : fault(e);
  }
  if (turn !== state.turn) return;
  if (kind === "ok") state.input = bytes;
  show(status, kind, text, file.name);
  ready();
}

async function run() {
  const turn = state.turn, status = $("result-status"), { data } = state;
  clearResult();
  $("patch").disabled = true;
  show(status, "info", "Patching...");
  await new Promise((r) => setTimeout(r, 50));          // let the page draw that first
  let out;
  try {
    out = await patch(state.input, data);               // only ever the tested file, byte for byte
  } catch (e) {
    if (turn !== state.turn) return;
    show(status, "bad", fault(e));
    ready();
    return;
  }
  if (turn !== state.turn) return;
  show(status, "ok", "Done. This is byte for byte the file that was tested on a module.");
  $("patch").hidden = $("patch-hint").hidden = true;
  $("facts").replaceChildren(...[
    ["File", data.output.file],
    ["Unit will show", `SYSTEM ${data.version}, VOICE ${data.voice_version}`],
    ["Size", `${out.length.toLocaleString("en-US")} bytes`],
    ["SHA-256", data.output.sha256],
  ].flatMap(([k, v]) => {
    const dt = document.createElement("dt"), dd = document.createElement("dd");
    dt.textContent = k;
    dd.textContent = v;
    return [dt, dd];
  }));
  $("facts").hidden = false;
  state.url = URL.createObjectURL(new Blob([out], { type: "application/octet-stream" }));
  const a = $("download");
  a.href = state.url;
  a.download = data.output.file;
  a.hidden = false;
  a.focus({ preventScroll: true });
}

function setupTheme() {
  const root = document.documentElement, button = $("theme");
  const set = (dark) => {
    root.dataset.theme = dark ? "dark" : "light";
    button.textContent = dark ? "Light theme" : "Dark theme";
  };
  let saved = null;
  try { saved = localStorage.getItem("xd-theme"); } catch { /* storage is blocked: light */ }
  set(saved === "dark");
  button.addEventListener("click", () => {
    set(root.dataset.theme !== "dark");
    try { localStorage.setItem("xd-theme", root.dataset.theme); } catch { /* not remembered */ }
  });
}

function setupDrop() {
  const drop = $("drop"), input = $("file");
  input.addEventListener("change", () => {
    const file = input.files[0];
    if (file) choose(file);
    input.value = "";                                   // so the same file can be chosen again
  });
  // A file dropped beside the box must not replace the page.
  for (const type of ["dragover", "drop"]) addEventListener(type, (e) => e.preventDefault());
  for (const type of ["dragenter", "dragover"]) drop.addEventListener(type, () => drop.classList.add("over"));
  for (const type of ["dragleave", "drop"]) drop.addEventListener(type, () => drop.classList.remove("over"));
  drop.addEventListener("drop", (e) => { if (e.dataTransfer.files[0]) choose(e.dataTransfer.files[0]); });
}

async function main() {
  setupTheme();
  $("file").disabled = true;
  try {
    if (!globalThis.crypto?.subtle) throw new Error("this browser can't check files here. Open the page over https");
    const r = await fetch(DATA, { cache: "no-cache" });
    if (!r.ok) throw new Error(`the patch data didn't load (${r.status})`);
    state.data = load(await r.text());
  } catch (e) {
    $("load-error").textContent = `The patcher couldn't start: ${e.message}. Reload the page to try again.`;
    $("load-error").hidden = false;
    return;
  }
  setupDrop();
  $("patch").addEventListener("click", run);
  $("file").disabled = false;
}

main();
