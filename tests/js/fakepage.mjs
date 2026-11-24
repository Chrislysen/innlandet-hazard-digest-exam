// A small stand-in for the page (elements, attributes, events) so the panel code can run under node with the real bundled
// data: used by the panel tests and for timing the panel. It knows only what the panel uses.
import { readFileSync } from "node:fs";

export const APP = new URL("../../app/", import.meta.url);
export const json = rel => JSON.parse(readFileSync(new URL(rel, APP), "utf8"));
export const ids = new Map();

export class El {
  constructor(tag) {
    this.tagName = String(tag).toUpperCase(); this.kids = []; this.attrs = {}; this.on = {}; this.parent = null;
    this.hidden = false; this.className = ""; this.value = ""; this.style = {};
    const names = () => this.className.split(/\s+/).filter(Boolean);
    this.classList = { add: (...c) => { this.className = [...new Set([...names(), ...c])].join(" "); },
      remove: (...c) => { this.className = names().filter(x => !c.includes(x)).join(" "); },
      contains: c => names().includes(c),
      toggle: (c, on) => { const want = on === undefined ? !names().includes(c) : !!on; this.classList[want ? "add" : "remove"](c); return want; } };
  }
  get dataset() { return Object.fromEntries(Object.entries(this.attrs).filter(([k]) => k.startsWith("data-")).map(([k, v]) => [k.slice(5), v])); }
  setAttribute(k, v) { this.attrs[k] = String(v); if (k === "id") ids.set(String(v), this); if (k === "hidden") this.hidden = true; }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  addEventListener(ev, fn) { (this.on[ev] ||= []).push(fn); }
  removeEventListener() {}
  fire(ev, extra = {}) { for (const fn of this.on[ev] || []) fn({ target: this, preventDefault() {}, stopPropagation() {}, ...extra }); }
  click() { this.fire("click"); }
  focus() { document.activeElement = this; }
  append(...xs) { for (const x of xs) { if (x instanceof El) x.parent = this; this.kids.push(x); } }
  replaceChildren(...xs) { this.kids = []; this.append(...xs); }
  replaceWith(x) { const i = this.parent.kids.indexOf(this); x.parent = this.parent; this.parent.kids[i] = x; }
  after(x) { const i = this.parent.kids.indexOf(this); x.parent = this.parent; this.parent.kids.splice(i + 1, 0, x); }
  remove() { this.parent.kids = this.parent.kids.filter(k => k !== this); }
  get textContent() { return this.kids.map(k => (k instanceof El ? k.textContent : k)).join(""); }
  set textContent(v) { this.kids = [String(v)]; }
  get firstChild() { return this.kids[0]; }
  get lastChild() { return this.kids[this.kids.length - 1]; }
  get clientWidth() { return 1280; }
  get clientHeight() { return 800; }
  get offsetHeight() { return 320; }
  getBoundingClientRect() { return { left: 0, top: 0, right: 1280, bottom: 800, width: 1280, height: 800 }; }
  closest() { return null; }
  *all() { for (const k of this.kids) if (k instanceof El) { yield k; yield* k.all(); } }
  matches(sel) {
    const key = sel.match(/^\[data-key="(.*)"\]$/);
    if (key) return this.attrs["data-key"] === key[1];
    if (sel.startsWith(".")) return this.classList.contains(sel.slice(1));
    return this.tagName === sel.toUpperCase();
  }
  querySelector(sel) { for (const e of this.all()) if (e.matches(sel)) return e; return null; }
  querySelectorAll(sel) { return [...this.all()].filter(e => e.matches(sel)); }
}

const page = new El("body");
for (const id of ["shell", "map-host", "stand"]) { const e = new El("div"); e.setAttribute("id", id); page.append(e); }
for (const id of ["st-controls", "st-hud", "st-a", "st-b", "st-dial"]) { const e = new El("div"); e.setAttribute("id", id); ids.get("stand").append(e); }
globalThis.Node = El;
globalThis.document = { body: page, activeElement: page, getElementById: id => ids.get(id) || null,
  createElement: tag => new El(tag), createElementNS: (ns, tag) => new El(tag) };
globalThis.window = { matchMedia: () => ({ matches: false }), isSecureContext: false, innerHeight: 800 };
globalThis.CSS = { escape: s => s };
if (!globalThis.navigator) Object.defineProperty(globalThis, "navigator", { value: {}, configurable: true });
globalThis.fetch = async url => ({ ok: true, status: 200, json: async () => json(String(url)) });   // the page's own data files
