// Round 41: counter hardware - thermal printer width, keyboard-wedge barcode scanner, cash drawer kick over serial (no fake connections).
import { useEffect, useRef } from "react";

const KEY = "eb_hardware";
export const DEFAULTS = { width: "80", autoPrint: true, drawer: "none", scanner: true, kickAfterCash: true, kot: "off", kotCats: "", billPrint: true };
export const getHw = () => { try { return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(KEY) || "{}") }; } catch { return DEFAULTS; } };
export const setHw = (v) => localStorage.setItem(KEY, JSON.stringify({ ...getHw(), ...v }));

export const isDesktopApp = () => /Electron/i.test(navigator.userAgent);
export const serialSupported = () => typeof navigator !== "undefined" && "serial" in navigator;

let drawerPort = null;
export const drawerConnected = () => !!drawerPort;

export const NO_DEVICE = "No device was chosen or found. Plug in the device (USB-serial driver installed), then click Connect and pick it from the list.";

async function pickPort() {
  if (!serialSupported()) throw new Error("This browser cannot talk to serial devices. Use Chrome or Edge on a desktop, or the offline Windows app.");
  try { return await navigator.serial.requestPort(); } catch (e) { throw new Error(e.name === "NotFoundError" ? NO_DEVICE : e.message); }
}

export async function connectDrawerPort(baudRate = 9600) {
  const port = await pickPort();
  await port.open({ baudRate });
  drawerPort = port;
  return port.getInfo ? port.getInfo() : {};
}

export async function forgetDrawerPort() {
  try { await drawerPort?.close(); } catch { /* already closed */ }
  drawerPort = null;
}

// ESC p m t1 t2 - standard ESC/POS drawer-kick pulse on pin 2
const KICK = new Uint8Array([0x1b, 0x70, 0x00, 0x19, 0xfa]);
export async function kickDrawer() {
  if (!drawerPort?.writable) throw new Error("The printer is not connected on this computer. Connect it in Hardware setup.");
  const w = drawerPort.writable.getWriter();
  try { await w.write(KICK); } finally { w.releaseLock(); }
}

// Opens the drawer after a cash sale when set up; returns a message for the cashier, never pretends.
export async function afterCashSale(isCash) {
  const hw = getHw();
  if (hw.drawer !== "serial" || (hw.kickAfterCash && !isCash)) return "";
  try { await kickDrawer(); return ""; } catch (e) { return e.message; }
}

// Weighing scale on serial / USB-serial: most Indian counter scales stream lines like "  1.235kg" or "ST,GS,+  0.500kg".
let scale = null;
export const scaleConnected = () => !!scale;

export function parseWeight(text) {
  const m = [...String(text).matchAll(/([-+]?\d+(?:\.\d+)?)\s*(kg|g)?/gi)].pop();
  if (!m) return null;
  const v = parseFloat(m[1]);
  return (m[2] || "kg").toLowerCase() === "g" ? v / 1000 : v;
}

export async function connectScale(onWeight, baudRate = 9600) {
  const port = await pickPort();
  await port.open({ baudRate });
  const reader = port.readable.getReader();
  scale = { port, reader, last: null };
  const dec = new TextDecoder();
  let buf = "";
  (async () => {
    try {
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value);
        const lines = buf.split(/[\r\n]+/);
        buf = lines.pop();
        for (const l of lines) { const w = parseWeight(l); if (w !== null && w >= 0) { scale.last = w; onWeight(w); } }
      }
    } catch { /* port closed */ }
  })();
}

export async function disconnectScale() {
  try { await scale?.reader.cancel(); scale?.reader.releaseLock(); await scale?.port.close(); } catch { /* already closed */ }
  scale = null;
}
export const lastWeight = () => scale?.last ?? null;

// Keyboard-wedge scanners type fast and end with Enter. Fires onScan(code) for bursts of >= 4 chars typed < 40 ms apart.
export function useBarcodeScanner(onScan, enabled = true) {
  const buf = useRef({ s: "", t: 0, held: "", el: null, timer: 0 });
  const cb = useRef(onScan);
  cb.current = onScan;
  useEffect(() => {
    if (!enabled) return undefined;
    // Keys held back during a possible scan are typed back if no Enter follows (fast human typing).
    const flush = () => {
      const b = buf.current;
      clearTimeout(b.timer);
      const el = b.el, text = b.held;
      b.held = ""; b.el = null;
      if (!text || !el || !["INPUT", "TEXTAREA"].includes(el.tagName) || !document.contains(el)) return;
      try { el.setRangeText(text, el.selectionStart ?? el.value.length, el.selectionEnd ?? el.value.length, "end"); }
      catch { const set = Object.getOwnPropertyDescriptor(el.tagName === "INPUT" ? HTMLInputElement.prototype : HTMLTextAreaElement.prototype, "value").set; set.call(el, el.value + text); }
      const v = el.value;
      const set = Object.getOwnPropertyDescriptor(el.tagName === "INPUT" ? HTMLInputElement.prototype : HTMLTextAreaElement.prototype, "value").set;
      set.call(el, ""); set.call(el, v);
      el.dispatchEvent(new Event("input", { bubbles: true }));
    };
    const h = (e) => {
      const b = buf.current;
      if (e.ctrlKey || e.metaKey || e.altKey) { flush(); b.s = ""; b.t = 0; return; }  // shortcuts are never scanner input
      const now = performance.now();
      const fast = now - b.t <= 40;
      if (!fast) { flush(); b.s = ""; }
      b.t = now;
      const own = e.target?.dataset?.scanOwner === "1";
      if (e.key === "Enter") {
        if (b.s.length >= 4) {
          const tag = e.target?.tagName;
          const code = b.s;
          b.s = ""; clearTimeout(b.timer); b.held = ""; b.el = null;
          if (tag === "INPUT" && own) return;
          e.preventDefault();
          const el = e.target;
          if ((tag === "INPUT" || tag === "TEXTAREA") && el.value?.endsWith(code[0])) {
            const set = Object.getOwnPropertyDescriptor(tag === "INPUT" ? HTMLInputElement.prototype : HTMLTextAreaElement.prototype, "value").set;
            set.call(el, el.value.slice(0, -1));
            el.dispatchEvent(new Event("input", { bubbles: true }));
          }
          cb.current(code);
        } else flush();
        b.s = "";
      } else if (e.key.length === 1) {
        if (fast && !e.repeat && b.s.length >= 1 && !own) {
          e.preventDefault();
          b.held += e.key; b.el = e.target;
          clearTimeout(b.timer); b.timer = setTimeout(flush, 80);
        }
        b.s += e.key;
      }
    };
    window.addEventListener("keydown", h, true);
    return () => { window.removeEventListener("keydown", h, true); flush(); };
  }, [enabled]);
}
