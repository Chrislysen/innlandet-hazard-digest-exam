// The "Stand here" panel run without a browser: a small stand-in for the page (elements, attributes, events), the real
// panel code, and the real bundled data. It checks that the panel renders through every state without an error and that
// the sentences it shows are the right ones. Layout and the map are not covered here.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const APP = new URL("../../app/", import.meta.url);
const json = rel => JSON.parse(readFileSync(new URL(rel, APP), "utf8"));
const ids = new Map();

class El {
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

const { T } = await import("../../app/js/i18n.js");
const { h, fmtDay, fmtDayLong } = await import("../../app/js/util.js");
const { prepare: preparePlaces } = await import("../../app/js/places.js");
const { prepare: prepareSlides } = await import("../../app/js/landslide.js");
const { createStand } = await import("../../app/js/standui.js");

const day = (date, level) => ({ date, level });
const warning = (id, name, hazard, days) => ({ id: `${id}-${hazard}`, municipality_id: id, municipality: name, hazard, days, max_level: Math.max(...days.map(d => d.level)),
  text_nb: `${name}: NVE varsler fare.`, text_en: `${name}: NVE has issued a warning.`, unofficial_en: "(Unofficial English summary.)",
  // NVE's own text, here in two groups: one for the first day and one for the rest
  official: [{ dates: [days[0].date], main: "Varsel", warning: "NVE-SITUASJON dag 1.", advice: "NVE-RÅD dag 1: hold deg unna elver.",
    consequence: "NVE-KONSEKVENS dag 1.", level_meaning: "NVE-NIVÅ dag 1." },
  { dates: days.slice(1).map(d => d.date), main: "Varsel", warning: "NVE-SITUASJON senere.", advice: "NVE-RÅD senere.", consequence: "NVE-KONSEKVENS senere.", level_meaning: "NVE-NIVÅ senere." }] });
const FEED = { status: "approved", covered_days: ["2023-08-10", "2023-08-11", "2023-08-12"], warnings: [
  warning("3403", "Hamar", "flood", [day("2023-08-10", 3), day("2023-08-11", 4), day("2023-08-12", 3)]),
  warning("3437", "Sel", "flood", [day("2023-08-10", 1), day("2023-08-11", 2), day("2023-08-12", 2)]),
  warning("3437", "Sel", "landslide", [day("2023-08-11", 2)]) ] };

function make(feed, lang = "nb") {
  const seen = { notices: [], opened: [], demo: [], scenarios: 0, exits: 0 };
  const state = { feed, lang };
  const stand = createStand({
    view: { ok: false }, t: k => T[state.lang][k], lang: () => state.lang, feed: () => state.feed, hz: k => T[state.lang][k],
    zonesIndex: () => json("data/floodzones/index.json"), mjosa: () => json("data/mjosa.json"),
    loadZones: async id => json(`data/floodzones/${id}.geojson`), loadClimateZones: async id => json(`data/floodzones/climate/${id}.geojson`),
    levelChip: (d, o) => h("button", { type: "button", class: `day l${d.level}`, "data-key": o.key, onclick: o.onclick }, `${d.date} (${d.level})`),
    dayFactText: (w, d) => `${d}: ${w.hazard}`, fmtDay, fmtDayLong,
    announce: () => {}, changed: () => {}, notify: m => seen.notices.push(m),
    slide: () => ({ akt: false, events: false }), setSlide: () => {}, slides: async () => prepareSlides(json("data/landslide/events.json")),
    places: async () => preparePlaces(json("data/places.json")), openWarning: id => seen.opened.push(id),
    scenario: () => ({ title: "Etter Hans, 10.–12. aug. 2023", kind: "archived" }), openScenarios: () => { seen.scenarios++; },
    demo: id => seen.demo.push(id), onExit: () => { seen.exits++; } });
  return { stand, seen, state };
}
const A = () => ids.get("st-a"), B = () => ids.get("st-b");
const until = async (ok, what) => {
  for (let i = 0; i < 400; i++) { if (ok()) return; await new Promise(r => setTimeout(r, 10)); }
  assert.fail(`timed out waiting for ${what}`);
};
const answer = () => A().querySelector(".st-answer");
const rows = () => answer().querySelectorAll(".st-ans").map(r => r.textContent);

test("the first screen asks where you are and says which situation the warnings come from", async () => {
  const { stand, seen } = make(FEED);
  await stand.open({ blank: true });
  assert.equal(stand.active, true);
  assert.match(A().textContent, /Hvor er du\?/);
  assert.match(A().textContent, /Viser: Etter Hans, 10\.–12\. aug\. 2023 \(ekte arkiverte varsler, ikke gjeldende\)/);
  assert.equal(answer(), null);                                           // no place yet, so no answer
  assert.ok(A().querySelector('[data-key="find"]'), "the search field is there");
  A().querySelector('[data-key="scen"]').click();
  assert.equal(seen.scenarios, 1);
  A().querySelector('[data-key="all"]').click();                          // "see all warnings" leaves the mode
  assert.equal(stand.active, false);
  assert.equal(seen.exits, 1);
  assert.deepEqual(seen.notices, []);
});

test("Hamar by the lake: the warning, with the higher level that comes the day after, the flood sentence and the slides", async () => {
  const { stand, seen } = make(FEED);
  await stand.open({ preset: "hamar" });
  const r = rows();
  assert.equal(r.length, 3);
  assert.match(r[0], /^VarselOransje flomvarsel torsdag 10\. august 2023\. Høyeste nivå er rødt, fredag 11\. august 2023\.$/);
  assert.match(r[1], /^FlomHer du står er innenfor området NVE har beregnet står under vann ved en 20-årsflom\.$/);
  assert.match(r[2], /^SkredInnen 1 km: \d+ registrerte skred|^SkredInnen 1 km: ingen registrerte skred\./);
  assert.match(answer().textContent, /Hamar, ved Mjøsa.*Hamar kommune/);
  assert.match(A().textContent, /Hamar: NVE varsler fare\./);            // the approved summary is shown under the facts
  A().querySelector('[data-key="phone"]').click();
  assert.deepEqual(seen.demo, ["3403"]);
  A().querySelector('[data-key="open:3403-flood"]').click();
  assert.deepEqual(seen.opened, ["3403-flood"]);
  // a larger flood: the sentence in the card follows the choice
  B().querySelector('[data-key="step:200"]').click();
  assert.match(rows()[1], /ved en 200-årsflom\.$/);
  B().querySelector('[data-key="hide"]').click();
  assert.match(rows()[1], /Velg en flomstørrelse/);
  assert.equal(stand.flood(), null);
  stand.close();
  assert.deepEqual(seen.notices, []);
});

test("searching for Otta: found in the bundled list, a warning that comes a day later, and NVE's climate calculation chosen by itself", async () => {
  const { stand, seen } = make(FEED);
  await stand.open({ blank: true });
  const find = A().querySelector('[data-key="find"]');
  find.value = "otta";
  find.fire("input");
  const hit = A().querySelector(".st-result");
  assert.match(hit.textContent, /^OttaBy · Sel$/);
  hit.click();
  await until(() => answer(), "the answer for Otta");
  const r = rows();
  assert.match(r[0], /^VarselIngen varsel torsdag 10\. august 2023\. Gult flom- og jordskredvarsel fredag 11\. august 2023\.$/);
  assert.match(r[1], /^FlomHer du står er utenfor området NVE har beregnet for en 20-årsflom med klimapåslag\. Nærmeste kant av området er \d+ m mot /);
  assert.equal(stand.climate(), "1");
  assert.match(answer().textContent, /Otta.*Sel kommune/);
  B().querySelector('[data-key="step:1000"]').click();
  assert.match(rows()[1], /innenfor området NVE har beregnet står under vann ved en 1000-årsflom med klimapåslag\.$/);
  // nonsense in the search field gives a plain message, coordinates give a place to go to
  const again = A().querySelector('[data-key="find"]');
  again.value = "xqzzy"; again.fire("input");
  assert.match(A().querySelector(".st-results").textContent, /Fant ingen steder/);
  again.value = "61.1153, 10.4662"; again.fire("input");
  assert.match(A().querySelector(".st-result").textContent, /^61\.1153, 10\.4662/);
  stand.close();
  assert.deepEqual(seen.notices, []);
});

test("a feed that says nothing is never shown as no warning, and a place outside the county is said to be outside", async () => {
  for (const [feed, want] of [[{ status: "unable", text_nb: "Kan ikke avgjøre.", text_en: "Unable." }, /Kan ikke avgjøre om det er varsel her\. Det er ikke det samme som at alt er normalt\./],
    [{ status: "pending" }, /Ingen godkjent oppsummering ennå/], [null, /Varseldata er ikke lastet/],
    [{ status: "approved", covered_days: ["2023-08-10", "2023-08-12"], warnings: [] }, /Ingen varsel på gult nivå eller høyere .*10\. aug\..*12\. aug\..* \(godkjent oppsummering\)\./]]) {
    const { stand, seen } = make(feed);
    await stand.open({ preset: "hamar" });
    assert.match(rows()[0], want);
    assert.equal(A().querySelector('[data-key="phone"]'), null);          // no alert to show where there is no warning
    stand.close();
    assert.deepEqual(seen.notices, []);
  }
  // and on the first screen, before any place is chosen
  const first = make({ status: "unable", text_nb: "Kan ikke avgjøre farevarsler.", text_en: "Unable." });
  await first.stand.open({ blank: true });
  assert.match(A().querySelector(".st-unable").textContent, /Kan ikke avgjøres.*Kan ikke avgjøre farevarsler\..*ikke det samme som at alt er normalt/);
  first.stand.close();
  const fine = make(FEED);
  await fine.stand.open({ blank: true });
  assert.equal(A().querySelector(".st-unable"), null);
  fine.stand.close();
  const { stand, seen } = make(FEED, "en");
  await stand.open({ lat: 59.91, lon: 10.75, raw: "59.91,10.75" });          // Oslo
  assert.deepEqual(rows().map(x => x.replace(/^(Warning|Flood|Landslides)/, "")).slice(0, 1), ["This place is outside Innlandet. The app covers Innlandet only."]);
  assert.match(answer().textContent, /Outside Innlandet/);
  stand.close();
  assert.deepEqual(seen.notices, []);
});

test("a place where NVE has calculated nothing nearby says so, and never says safe", async () => {
  const { stand, seen } = make(FEED, "en");
  await stand.open({ lat: 62.05, lon: 9.1, raw: "62.05,9.1" });               // high ground in Lesja, far from any zone
  const flood = rows().find(x => x.startsWith("Flood"));
  assert.match(flood, /No calculated flood zone from NVE at this place\. That does not mean the place is safe\./);
  assert.doesNotMatch(ids.get("stand").textContent, /is safe\b(?!\.)|you are safe/i);
  stand.close();
  assert.deepEqual(seen.notices, []);
});

test("'What does this mean?' shows NVE's own text for the chosen day under plain headings, and nothing of the app's own", async () => {
  const { stand, seen } = make({ ...FEED, source_url: "https://www.varsom.no/flom-og-jordskred/", withheld_text: "Official text withheld." });
  await stand.open({ preset: "hamar" });
  assert.equal(A().querySelector(".st-explain"), null);                    // closed until asked for
  assert.equal(A().querySelector('[data-key="area:3403-flood"]'), null);    // no map in this test, so no map button
  A().querySelector('[data-key="why:3403-flood"]').click();
  const ex = () => A().querySelector(".st-explain");
  assert.deepEqual(ex().querySelectorAll("dt").map(e => e.textContent), ["Hva nivået betyr", "Hva kan skje", "Hva bør du gjøre", "Situasjonen"]);
  assert.deepEqual(ex().querySelectorAll("dd").map(e => e.textContent), ["NVE-NIVÅ dag 1.", "NVE-KONSEKVENS dag 1.", "NVE-RÅD dag 1: hold deg unna elver.", "NVE-SITUASJON dag 1."]);
  assert.ok(ex().querySelectorAll("dd").every(e => e.attrs.lang === "nb"));
  assert.match(ex().textContent, /Varselet gjelder hele Hamar kommune, ikke bare stedet du har valgt\./);
  assert.match(ex().textContent, /Dette er NVEs egen tekst for varselet \(.*10\. aug\..*\), uendret\./);
  assert.equal(ex().querySelector("a").attrs.href, "https://www.varsom.no/flom-og-jordskred/");
  // another day: the text NVE wrote for that day
  A().querySelector('[data-key="sd:2023-08-11"]').click();
  assert.deepEqual(ex().querySelectorAll("dd").map(e => e.textContent), ["NVE-NIVÅ senere.", "NVE-KONSEKVENS senere.", "NVE-RÅD senere.", "NVE-SITUASJON senere."]);
  A().querySelector('[data-key="why:3403-flood"]').click();
  assert.equal(ex(), null);                                                 // pressed again: closed
  stand.close();

  // official text that the pipeline withheld is not shown; the explanation says so instead
  const held = { ...FEED, withheld_text: "Official text withheld.", warnings: FEED.warnings.map(w => ({ ...w, withheld: true, official: [] })) };
  const second = make(held);
  await second.stand.open({ preset: "hamar" });
  A().querySelector('[data-key="why:3403-flood"]').click();
  assert.equal(A().querySelector(".st-explain").textContent, "Official text withheld.");
  assert.doesNotMatch(A().textContent, /NVE-RÅD|NVE varsler fare/);        // neither NVE's withheld text nor a summary of it
  second.stand.close();
  assert.deepEqual([...seen.notices, ...second.seen.notices], []);
});
