// The "Stand here" panel run without a browser: a small stand-in for the page (elements, attributes, events), the real
// panel code, and the real bundled data. It checks that the panel renders through every state without an error and that
// the sentences it shows are the right ones. Layout and the map are not covered here.
import test from "node:test";
import assert from "node:assert/strict";
import { ids, json } from "./fakepage.mjs";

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

// the synthetic test situation: one warning for Hamar that starts on the second day and rises on the third
const SYNTH = { status: "approved", label: "SYNTHETIC TEST DATA", covered_days: ["2026-10-28", "2026-10-29", "2026-10-30"],
  warnings: [warning("3403", "Hamar", "flood", [day("2026-10-29", 2), day("2026-10-30", 3)])] };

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
    scenario: () => (state.feed === SYNTH ? { title: "Syntetisk nivåendring", kind: "synthetic" } : { title: "Etter Hans, 10.–12. aug. 2023", kind: "archived" }),
    openScenarios: () => { seen.scenarios++; }, hasSynthetic: () => true, synthetic: async () => { state.feed = SYNTH; return true; },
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
  assert.match(r[2], /^SkredInnen 1 km: (1 registrert skred, i \d{4}|\d+ registrerte skred, det siste i \d{4}|ingen registrerte skred)\.$/);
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

test("one press shows a synthetic test warning: the situation, a place it applies to, and the phone alert, all marked synthetic", async () => {
  const { stand, seen } = make(FEED);
  await stand.open({ blank: true });
  A().querySelector('[data-key="synth"]').click();                         // from the first screen, before any place is chosen
  await until(() => seen.demo.length === 1, "the phone alert");
  assert.deepEqual(seen.demo, ["3403"]);
  assert.match(answer().textContent, /Hamar, ved Mjøsa.*Hamar kommune/);    // the pin went to where the warning applies
  assert.match(rows()[0], /^VarselIngen varsel onsdag 28\. oktober 2026\. Gult flomvarsel torsdag 29\. oktober 2026\. Høyeste nivå er oransje, fredag 30\. oktober 2026\.$/);
  assert.match(A().textContent, /Viser: Syntetisk nivåendring \(syntetiske testdata, ikke et ekte varsel\)\./);
  assert.equal(A().querySelector('[data-key="synth"]'), null);              // already in the synthetic situation: no button
  stand.close();

  // from a place elsewhere: the pin moves to the municipality the synthetic warning is for
  const far = make(FEED);
  await far.stand.open({ preset: "lom" });
  assert.match(answer().textContent, /Lom kommune/);
  A().querySelector('[data-key="synth"]').click();
  await until(() => far.seen.demo.length === 1, "the phone alert");
  assert.match(answer().textContent, /Hamar kommune/);
  far.stand.close();
  assert.deepEqual([...seen.notices, ...far.seen.notices], []);
});

test("outside the chosen flood's area but inside a bigger flood's: the sentence names the bigger flood, and each size says where the spot stands", async () => {
  const { stand, seen } = make(FEED);
  const sizes = () => [20, 200, 1000].map(y => B().querySelector(`[data-key="step:${y}"]`).textContent);
  // a spot in Hamar that NVE's 20-year area misses by a few metres and the 200-year area covers
  await stand.open({ lat: 60.7912, lon: 11.0731, raw: "60.7912,11.0731" });
  assert.match(sizes()[0], /20-årsflom5 % sjanse hvert årdu står utenfor, \d+ m fra kanten/);
  assert.match(sizes()[1], /200-årsflom0,5 % sjanse hvert årdu står innenfor/);
  assert.match(sizes()[2], /1000-årsflom0,1 % sjanse hvert årdu står innenfor/);
  assert.match(rows()[1], /^FlomHer du står er utenfor området NVE har beregnet for en 20-årsflom\. Nærmeste kant av området er \d+ m mot \S+\. Området for en 200-årsflom dekker stedet\.$/);
  B().querySelector('[data-key="step:200"]').click();
  assert.match(rows()[1], /^FlomHer du står er innenfor området NVE har beregnet står under vann ved en 200-årsflom\.$/);
  stand.close();
  // a spot that only the 1000-year area covers
  await stand.open({ lat: 60.7930, lon: 11.0737, raw: "60.7930,11.0737" });
  assert.match(sizes()[1], /du står utenfor/);
  assert.match(rows()[1], /utenfor området NVE har beregnet for en 20-årsflom\..* Området for en 1000-årsflom dekker stedet\.$/);
  B().querySelector('[data-key="step:200"]').click();
  assert.match(rows()[1], /utenfor området NVE har beregnet for en 200-årsflom\..* Området for en 1000-årsflom dekker stedet\.$/);
  B().querySelector('[data-key="step:1000"]').click();
  assert.match(rows()[1], /innenfor området NVE har beregnet står under vann ved en 1000-årsflom\.$/);
  stand.close();
  assert.deepEqual(seen.notices, []);
});
