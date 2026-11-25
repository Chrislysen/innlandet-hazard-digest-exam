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
const { parseAlerts } = await import("../../app/js/weather.js");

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

function make(feed, lang = "nb", stored = null, weather = undefined, snow = undefined, river = undefined, avalanche = undefined) {
  // stored: what the browser holds of saved places; alerts: the system notifications the panel asked for
  const seen = { notices: [], opened: [], demo: [], scenarios: 0, exits: 0, stored, refuseStore: false, alerts: [], alertState: "default", said: [], asked: 0, squares: [], snowOn: false, shared: [], shareResult: "copied", stations: [], lacks: [], regions: [] };
  const state = { feed, lang, weather };
  const stand = createStand({
    view: { ok: false }, t: k => T[state.lang][k], lang: () => state.lang, feed: () => state.feed, hz: k => T[state.lang][k],
    zonesIndex: () => json("data/floodzones/index.json"), mjosa: () => json("data/mjosa.json"),
    loadZones: async id => json(`data/floodzones/${id}.geojson`), loadClimateZones: async id => json(`data/floodzones/climate/${id}.geojson`),
    levelChip: (d, o) => h("button", { type: "button", class: `day l${d.level}`, "data-key": o.key, onclick: o.onclick }, `${d.date} (${d.level})`),
    dayFactText: (w, d) => `${d}: ${w.hazard}`, fmtDay, fmtDayLong,
    announce: m => seen.said.push(m), changed: () => {}, notify: m => seen.notices.push(m),
    ...(weather === undefined ? {} : { weather: async () => { seen.asked++; return state.weather; } }),  // MET's warnings, as main.js hands them over
    // NVE's snow model behind the app's own server: `snow` answers for a square, or throws; every square asked for is noted
    ...(snow === undefined ? {} : { snow: async (x, y) => { seen.squares.push(`${x},${y}`); return snow(x, y); } }),
    snowChoice: { read: () => seen.snowOn, write: on => { seen.snowOn = on; } },
    share: async place => { seen.shared.push(place); return seen.shareResult; },
    ...(avalanche === undefined ? {} : { avalanche: async (x, y) => { seen.regions.push(`${x},${y}`); return avalanche(x, y); } }),
    can: name => !seen.lacks.includes(name),                           // what the app's own server can look up
    // the bundled station list and the server's answer for one station; every station asked for is noted
    ...(river === undefined ? {} : { riverStations: async () => river.stations, riverFlow: async id => { seen.stations.push(id); return river.flow(id); } }),
    placeStore: { read: () => seen.stored, write: text => { if (seen.refuseStore) return false; seen.stored = text; return true; } },
    alertState: () => seen.alertState, askAlerts: async () => { seen.alertState = "granted"; return "granted"; },
    sendAlert: n => { seen.alerts.push(n); return seen.alertState === "granted"; },
    slide: () => ({ akt: false, events: false }), setSlide: () => {}, slides: async () => prepareSlides(json("data/landslide/events.json")),
    places: async () => preparePlaces(json("data/places.json")), openWarning: id => seen.opened.push(id),
    scenario: () => (state.feed === SYNTH ? { title: "Syntetisk nivåendring", kind: "synthetic", slug: "synth" }
      : state.feed && state.feed.status === "live" ? { title: "I dag, direkte fra NVE", kind: null, slug: "live" } : { title: "Etter Hans, 10.–12. aug. 2023", kind: "archived", slug: "hans" }),
    openScenarios: () => { seen.scenarios++; }, hasSynthetic: () => true, synthetic: async () => { state.feed = SYNTH; return true; },
    demo: (id, name) => seen.demo.push(name ? `${id}:${name}` : id), onExit: () => { seen.exits++; } });
  return { stand, seen, state };
}
const A = () => ids.get("st-a"), B = () => ids.get("st-b");
const until = async (ok, what) => {
  for (let i = 0; i < 400; i++) { if (ok()) return; await new Promise(r => setTimeout(r, 10)); }
  assert.fail(`timed out waiting for ${what}`);
};
const answer = () => A().querySelector(".st-answer");
const rows0 = () => answer().querySelectorAll(".st-ans")[0].textContent;
const rows = () => answer().querySelectorAll(".st-ans").map(r => r.textContent);

test("the first screen asks where you are; a place's warning names the situation it comes from, with the way to change it", async () => {
  const { stand, seen } = make(FEED);
  await stand.open({ blank: true });
  assert.equal(stand.active, true);
  assert.equal(stand.tab(), "place");                                     // nothing saved: the front door is the search for a place
  assert.match(A().textContent, /^Hvor er du\?/);
  assert.equal(answer(), null);                                           // no place yet, so no answer
  assert.ok(A().querySelector('[data-key="find"]'), "the search field is there");
  assert.equal(key("exit"), null);                                        // the tabs in the top bar lead out, not a button in the panel
  key("pre:hamar").click();
  await until(() => answer(), "the place");
  assert.equal(answer().querySelectorAll(".st-grp-head")[0].textContent, "VarselARKIVERT Etter Hans, 10.–12. aug. 2023Bytt");
  key("scen").click();
  assert.equal(seen.scenarios, 1);
  stand.close();
  assert.equal(stand.active, false);
  assert.equal(seen.exits, 1);
  assert.deepEqual(seen.notices, []);
});

test("Hamar by the lake: the warning, with the higher level that comes the day after, the flood sentence and the slides", async () => {
  const { stand, seen } = make(FEED);
  await stand.open({ preset: "hamar" });
  const r = rows();
  assert.equal(r.length, 3);
  assert.match(r[0], /^Flom- og skredvarselOransje flomvarsel torsdag 10\. august 2023\. Høyeste nivå er rødt, fredag 11\. august 2023\.$/);
  assert.match(r[1], /^FlomsoneHer du står er innenfor området NVE har beregnet står under vann ved en 20-årsflom\.$/);
  assert.match(r[2], /^Tidligere skredInnen 1 km: (1 registrert skred, i \d{4}|\d+ registrerte skred, det siste i \d{4}|ingen registrerte skred)\.$/);
  assert.match(answer().textContent, /Hamar, ved Mjøsa.*Hamar kommune/);
  assert.match(A().textContent, /Hamar: NVE varsler fare\./);            // the approved summary is shown under the facts
  assert.deepEqual(stand.demoTarget(), { id: "3403", name: null });      // the phone alert the settings show is this place's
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
  assert.match(r[0], /^Flom- og skredvarselIngen varsel torsdag 10\. august 2023\. Gult flom- og jordskredvarsel fredag 11\. august 2023\.$/);
  assert.match(r[1], /^FlomsoneHer du står er utenfor området NVE har beregnet for en 20-årsflom med klimapåslag\. Nærmeste kant av området er \d+ m mot /);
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
  assert.deepEqual(rows().map(x => x.replace(/^(Flood and landslide warning|Flood zone|Earlier landslides)/, "")).slice(0, 1), ["This place is outside Innlandet. The app covers Innlandet only."]);
  assert.match(answer().textContent, /Outside Innlandet/);
  stand.close();
  assert.deepEqual(seen.notices, []);
});

test("a place where NVE has calculated nothing nearby says so, and never says safe", async () => {
  const { stand, seen } = make(FEED, "en");
  await stand.open({ lat: 62.05, lon: 9.1, raw: "62.05,9.1" });               // high ground in Lesja, far from any zone
  const flood = rows().find(x => x.startsWith("Flood zone"));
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
  await stand.showSynthetic();                                            // from the first screen, before any place is chosen
  await until(() => seen.demo.length === 1, "the phone alert");
  assert.deepEqual(seen.demo, ["3403"]);
  assert.match(answer().textContent, /Hamar, ved Mjøsa.*Hamar kommune/);    // the pin went to where the warning applies
  assert.match(rows()[0], /^Flom- og skredvarselIngen varsel onsdag 28\. oktober 2026\. Gult flomvarsel torsdag 29\. oktober 2026\. Høyeste nivå er oransje, fredag 30\. oktober 2026\.$/);
  assert.equal(answer().querySelectorAll(".st-grp-head")[0].textContent, "VarselSYNTETISK TESTDATA Syntetisk nivåendringBytt");
  stand.close();

  // from a place elsewhere: the pin moves to the municipality the synthetic warning is for
  const far = make(FEED);
  await far.stand.open({ preset: "lom" });
  assert.match(answer().textContent, /Lom kommune/);
  await far.stand.showSynthetic();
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
  assert.match(rows()[1], /^FlomsoneHer du står er utenfor området NVE har beregnet for en 20-årsflom\. Nærmeste kant av området er \d+ m mot \S+\. Området for en 200-årsflom dekker stedet\.$/);
  B().querySelector('[data-key="step:200"]').click();
  assert.match(rows()[1], /^FlomsoneHer du står er innenfor området NVE har beregnet står under vann ved en 200-årsflom\.$/);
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

// ---- my places ---------------------------------------------------------------------------------------------------------
const key = k => ids.get("stand").querySelector(`[data-key="${k}"]`);
const type = (k, text) => { const el = key(k); el.value = text; el.fire("input"); };
const mine = () => A().querySelector(".st-mine");
const news = () => A().querySelector(".st-news");
const saved = seen => JSON.parse(seen.stored);
// the same days as FEED, with nothing at yellow or above for Hamar
const CALM = { status: "approved", covered_days: FEED.covered_days, warnings: [warning("3437", "Sel", "flood", [day("2023-08-11", 2)])] };
async function saveHere(name) {
  key("mine-save").click();
  type("mine-name", name);
  key("mine-ok").click();
}

test("a spot is saved under a name, is kept in the browser's store, and is listed on the first screen with its level", async () => {
  const { stand, seen } = make(FEED);
  await stand.open({ preset: "hamar" });
  assert.equal(seen.stored, null);                                        // nothing is stored before the person asks for it
  key("mine-save").click();
  assert.equal(key("mine-name").value, "Hamar, ved Mjøsa");               // the name of the spot is offered, and can be changed
  type("mine-name", "  Hytta   ved vannet ");
  key("mine-ok").click();
  assert.match(answer().textContent, /Lagret som «Hytta ved vannet»/);
  assert.match(answer().textContent, /^Hytta ved vannet/);                // the card now carries the person's own name for the spot
  const st = saved(seen);
  assert.equal(st.places.length, 1);
  assert.deepEqual([st.places[0].name, st.places[0].muni, st.places[0].muniName], ["Hytta ved vannet", "3403", "Hamar"]);
  assert.equal(news(), null);                                             // the person is looking at it: nothing new to tell
  assert.deepEqual(seen.alerts, []);
  stand.close();
  await stand.open({ blank: true });
  assert.equal(stand.tab(), "mine");                                      // something saved: the front door is the saved places
  assert.match(A().textContent, /^Mine steder \(1\)Hytta ved vannet/);
  const row = mine().querySelector(".st-mine-row");
  assert.match(row.textContent, /^Hytta ved vannetHamarOransje flomvarsel fra \S+ 10\. aug, rødt \S+ 11\. aug$/);  // what starts when, then the highest level with its day
  assert.equal(row.querySelector(".st-scale").getAttribute("aria-label"), "Nivå 4 av 4");
  assert.equal(row.querySelectorAll(".on").length, 4);
  assert.match(mine().textContent, /Stedene lagres bare i denne nettleseren på denne enheten, og sendes ikke til noen\./);
  row.click();                                                            // a press goes to the place
  await until(() => answer() && /Hytta ved vannet/.test(answer().textContent), "the saved place");
  assert.match(answer().textContent, /Lagret som «Hytta ved vannet»/);
  assert.equal(key("mine-save"), null);                                   // a saved spot is not offered for saving again
});

test("what is new for a saved place is told once, marked as an example, and a known situation is not news again", async () => {
  const { stand, seen, state } = make(CALM);
  await stand.open({ preset: "hamar" });
  await saveHere("Hytta");
  assert.equal(news(), null);
  state.feed = SYNTH; stand.refresh();                                    // another situation: yellow from the second day, orange on the third
  assert.match(news().textContent, /Nytt for stedene dine/);
  assert.match(news().textContent, /Hytta SYNTETISK TESTDATA Gult flomvarsel fra \S+ 29\. okt, oransje \S+ 30\. okt\./);
  assert.equal(seen.alerts.length, 1);
  assert.match(seen.alerts[0].title, /^SYNTETISK TESTDATA · Hytta · Hamar$/);
  assert.match(seen.alerts[0].body, /^Gult flomvarsel fra \S+ 29\. okt, oransje \S+ 30\. okt\.$/);
  stand.refresh();                                                        // the same situation again: nothing more is sent
  assert.equal(seen.alerts.length, 1);
  assert.ok(news(), "the news stays on the screen until it is closed");
  assert.deepEqual(stand.demoTarget(), { id: "3403", name: "Hytta" });   // the phone alert carries the place's own name
  key("news-close").click();
  assert.equal(news(), null);
  state.feed = CALM; stand.refresh();                                     // back to the first situation, which was already seen
  assert.equal(news(), null);
  assert.equal(seen.alerts.length, 1);
  state.feed = FEED; stand.refresh();                                     // the same situation now has a warning for the place
  assert.match(news().textContent, /Hytta ARKIVERT Oransje flomvarsel fra \S+ 10\. aug, rødt \S+ 11\. aug\./);
  state.feed = CALM; stand.refresh();
  assert.match(news().textContent, /Hytta ARKIVERT Varselet er over: ingen varsel på gult nivå eller høyere\./);
  assert.equal(seen.alerts.length, 3);
});

test("a feed that says nothing is not news about a place, and never makes a warning look as if it had ended", async () => {
  const { stand, seen, state } = make(FEED);
  await stand.open({ preset: "hamar" });
  await saveHere("Mamma og pappa");
  state.feed = { status: "unable", text_nb: "Kan ikke avgjøre.", text_en: "Unable to determine." }; stand.refresh();
  assert.equal(news(), null);
  assert.deepEqual(seen.alerts, []);
  stand.close();
  await stand.open({ blank: true });
  const row = mine().querySelector(".st-mine-row");
  assert.match(row.textContent, /Mamma og pappaHamarKan ikke avgjøre om det er varsel her$/);
  assert.equal(row.querySelector(".st-scale").getAttribute("aria-label"), "Kan ikke avgjøre om det er varsel her");
  assert.equal(row.querySelectorAll(".on").length, 0);                    // no step of the scale is filled: not even the lowest
  assert.doesNotMatch(mine().textContent, /Ingen varsel/);
  state.feed = FEED; stand.refresh();                                     // the same warning is back: still nothing new
  assert.equal(news(), null);
  assert.deepEqual(seen.alerts, []);
});

test("saving refuses an empty name and a full list, shows a saved spot as saved, and says so when the browser will not store", async () => {
  const { stand, seen } = make(CALM);
  await stand.open({ preset: "hamar" });
  key("mine-save").click();
  type("mine-name", "   ");
  key("mine-ok").click();
  assert.match(answer().textContent, /Skriv et navn på stedet\./);
  assert.equal(seen.stored, null);
  key("mine-cancel").click();
  assert.ok(key("mine-save"), "the form is closed and the spot can still be saved");
  seen.refuseStore = true;
  await saveHere("Hytta");
  assert.match(A().textContent, /Nettleseren lar ikke appen lagre steder her\. De huskes bare til siden lukkes\./);
  assert.match(answer().textContent, /Lagret som «Hytta»/);               // kept for as long as the page is open
  stand.close();

  // a full list: twelve places, then one more
  const full = { v: 1, seen: {}, places: Array.from({ length: 12 }, (_, i) => ({ id: `p${i}`, name: `Sted ${i + 1}`, lat: 61.1 + i * 0.01, lon: 10.4, muni: "3405", muniName: "Lillehammer", added: null })) };
  const b = make(CALM, "nb", JSON.stringify(full));
  await b.stand.open({ preset: "hamar" });
  await saveHere("Ett til");
  assert.match(answer().textContent, /Du kan lagre 12 steder\. Fjern ett for å lagre et nytt\./);
  assert.equal(JSON.parse(b.seen.stored).places.length, 12);
  b.stand.close();

  // a place outside the county cannot be saved: the button is not there
  const c = make(CALM);
  await c.stand.open({ lat: 59.9139, lon: 10.7522, raw: "59.9139,10.7522" });
  assert.equal(key("mine-save"), null);
  c.stand.close();
});

test("a saved place can be renamed, and is removed only after the person has confirmed", async () => {
  const { stand, seen } = make(FEED);
  await stand.open({ preset: "hamar" });
  await saveHere("Hytta");
  key("mine-rename").click();
  assert.equal(key("mine-name").value, "Hytta");
  type("mine-name", "Hytta på Hamar");
  key("mine-ok").click();
  assert.match(answer().textContent, /Lagret som «Hytta på Hamar»/);
  assert.equal(saved(seen).places[0].name, "Hytta på Hamar");
  key("mine-remove").click();
  assert.match(answer().textContent, /Fjerne «Hytta på Hamar» fra stedene dine\?/);
  assert.equal(saved(seen).places.length, 1);                             // asking is not removing
  key("mine-cancel").click();
  assert.equal(saved(seen).places.length, 1);
  key("mine-remove").click();
  key("mine-remove-yes").click();
  assert.equal(saved(seen).places.length, 0);
  assert.deepEqual(saved(seen).seen.hans || {}, {});                      // and what was seen for it is gone as well
  assert.ok(key("mine-save"), "the spot can be saved again");
  assert.match(seen.said[seen.said.length - 1], /«Hytta på Hamar» er fjernet\./);
});

test("with a pin down the saved places are a row of buttons, the one the pin stands on is marked, and English reads right", async () => {
  const store = { v: 1, seen: {}, places: [
    { id: "a", name: "Cabin", lat: 60.7945, lon: 11.0679, muni: "3403", muniName: "Hamar", added: null },
    { id: "b", name: "Parents", lat: 61.7712, lon: 9.5352, muni: "3437", muniName: "Sel", added: null }] };
  const { stand, seen } = make(FEED, "en", JSON.stringify(store));
  await stand.open({ blank: true });
  assert.equal(news(), null);                                             // on the first screen the news is part of the list
  assert.equal(seen.alerts.length, 2);                                    // first sight of this situation: both places have a warning
  const rows = mine().querySelectorAll(".st-mine-row").map(r => r.textContent);
  assert.match(rows[0], /^CabinHamarNewARCHIVED Orange flood warning from Thu 10 Aug, red Fri 11 Aug\.$/);  // the highest level first, each marked as new and as an example
  assert.match(rows[1], /^ParentsSelNewARCHIVED Yellow flood and landslide warning from/);
  assert.match(mine().textContent, /Turn on alerts on this device/);
  key("alerts-on").click();
  await until(() => /Alerts are on and arrive while the app is open/.test(mine().textContent), "the alerts line");
  key("mine:b").click();
  await until(() => answer() && /Parents/.test(answer().textContent), "the place");
  assert.match(answer().textContent, /Saved as "Parents"/);
  assert.match(news().textContent, /New for your places.*Cabin ARCHIVED Orange flood warning from Thu 10 Aug, red Fri 11 Aug/);   // the other place's news is still to be read
  assert.match(news().textContent, /Parents ARCHIVED Yellow flood and landslide warning/);   // and this place's news is read here, at the place
  assert.equal(key("mine:b").getAttribute("aria-pressed"), "true");
  assert.equal(key("mine:a").getAttribute("aria-pressed"), "false");
  key("mine:a").click();                                                  // leaving a place is what clears its news
  await until(() => answer() && /Cabin/.test(answer().textContent), "the other place");
  assert.doesNotMatch(news().textContent, /Parents/);
  assert.match(news().textContent, /Cabin ARCHIVED/);
});

// ---- the Meteorological Institute's danger warnings -------------------------------------------------------------------
const HOUR = 3600000;
const iso = ms => new Date(ms).toISOString();
// a MET answer with one warning over the Hamar area, read by the app's own reader
const metDoc = (over = {}) => ({ type: "FeatureCollection", lang: "no", lastChange: iso(Date.now()), features: [{ type: "Feature",
  geometry: { type: "Polygon", coordinates: [[[10.9, 60.7], [11.3, 60.7], [11.3, 60.9], [10.9, 60.9], [10.9, 60.7]]] },
  when: { interval: [iso(Date.now() - 2 * HOUR), iso(Date.now() + 20 * HOUR)] },
  properties: { id: "met-1", event: "snow", eventAwarenessName: "Snø", awareness_level: "3; orange; Severe", status: "Actual", type: "Alert",
    title: "Snø, oransje nivå", area: "Hedmarken", description: "MET-SITUASJON: 30 cm snø ventes.", consequences: "MET-KONSEKVENS: stengte veier.",
    instruction: "MET-RÅD: la bilen stå.", ...over } }] });
const live = doc => ({ kind: "live", alerts: parseAlerts(doc).alerts, at: Date.now() });
const HYTTA = JSON.stringify({ v: 1, seen: {}, places: [
  { id: "a", name: "Hytta", lat: 60.7945, lon: 11.0679, muni: "3403", muniName: "Hamar", added: null },
  { id: "b", name: "Setra", lat: 61.7712, lon: 9.5352, muni: "3437", muniName: "Sel", added: null }] });

test("MET's snow warning for a saved place is told once, stands on the place's line, and is shown with MET's own text", async () => {
  const { stand, seen } = make(CALM, "nb", HYTTA, live(metDoc()));
  await stand.open({ blank: true });
  await until(() => /Meteorologisk institutt kl\./.test(mine().textContent), "MET's warnings");
  const rows = mine().querySelectorAll(".st-mine-row").map(r => r.textContent);
  assert.match(rows[0], /^HyttaHamarNyttIngen varsel på gult nivå eller høyereOransje farevarsel for snø fra Meteorologisk institutt, gjelder nå, til \S+ \d+\. \S+$/);
  assert.match(rows[1], /^SetraSelNyttARKIVERT Gult flomvarsel fra/);     // outside MET's area: only NVE's warning, and no line about the weather
  assert.doesNotMatch(rows[1], /Meteorologisk/);
  assert.match(mine().textContent, /Farevarsler for vær er hentet direkte fra Meteorologisk institutt kl\. \d\d[.:]\d\d\. Farevarslene for vær gjelder nå, uavhengig av den arkiverte situasjonen som vises\./);
  const sent = seen.alerts.filter(a => /Meteorologisk/.test(a.body));
  assert.equal(sent.length, 1);
  assert.equal(sent[0].title, "Hytta · Hamar");                           // a real warning from MET is not marked as an example
  assert.match(sent[0].body, /^Oransje farevarsel for snø fra Meteorologisk institutt, gjelder nå, til /);
  stand.refresh();                                                        // the same warning again is not news
  await until(() => seen.asked === 2, "the second look");
  await new Promise(r => setTimeout(r, 20));
  assert.equal(seen.alerts.filter(a => /Meteorologisk/.test(a.body)).length, 1);
  key("mine:a").click();
  await until(() => answer() && /Hytta/.test(answer().textContent), "the place");
  const r = answer().querySelectorAll(".st-ans").map(x => x.textContent);
  assert.match(r.find(x => /^Farevarsel for vær/.test(x)), /^Farevarsel for værOransje farevarsel for snø fra Meteorologisk institutt, gjelder nå, til /);
  const met = A().querySelector(".st-met").textContent;
  assert.match(met, /^Farevarsel fra Meteorologisk institutt/);
  assert.match(met, /Snø · oransje · gjelder nå, til /);
  assert.match(met, /Hedmarken.*SituasjonenMET-SITUASJON: 30 cm snø ventes\..*Hva kan skjeMET-KONSEKVENS: stengte veier\..*Hva bør du gjøreMET-RÅD: la bilen stå\./);
  assert.match(met, /Teksten er Meteorologisk institutts egen\. Kilde: Meteorologisk institutt \(CC BY 4\.0\)\.$/);
  key("mine:b").click();                                                  // a place MET's warning does not cover says so
  await until(() => answer() && /Setra/.test(answer().textContent), "the other place");
  assert.match(answer().querySelectorAll(".st-ans").map(x => x.textContent).find(x => /^Farevarsel for vær/.test(x)), /^Farevarsel for værIngen farevarsel fra Meteorologisk institutt for dette stedet nå\.$/);
  assert.equal(A().querySelector(".st-met"), null);
});

test("when MET cannot be reached the app says so, on the list and for the spot, and never says there is no warning", async () => {
  const { stand, seen } = make(CALM, "nb", HYTTA, { kind: "unable" });
  await stand.open({ blank: true });
  await until(() => /Kan ikke hente/.test(mine().textContent), "the failure");
  assert.match(mine().textContent, /Kan ikke hente Meteorologisk institutts farevarsler nå\. Det er ikke det samme som at det ikke er noen\./);
  assert.doesNotMatch(mine().textContent, /Ingen farevarsel fra Meteorologisk/);
  assert.equal(seen.alerts.filter(a => /Meteorologisk/.test(a.body)).length, 0);
  key("mine:a").click();
  await until(() => answer() && /Hytta/.test(answer().textContent), "the place");
  assert.match(answer().querySelectorAll(".st-ans").map(x => x.textContent).find(x => /^Farevarsel for vær/.test(x)),
    /^Farevarsel for værKan ikke avgjøre om Meteorologisk institutt har farevarsel her nå\. Det er ikke det samme som at det ikke er noe\.$/);
});

test("no warning from MET for the places is said as that, with the time it was fetched; an ended warning and a test from MET count as none", async () => {
  const ended = metDoc(); ended.features[0].when.interval = [iso(Date.now() - 30 * HOUR), iso(Date.now() - 2 * HOUR)];
  for (const doc of [{ type: "FeatureCollection", features: [] }, ended, metDoc({ status: "Test" })]) {
    const { stand, seen } = make(CALM, "nb", HYTTA, live(doc));
    await stand.open({ blank: true });
    await until(() => /hentet kl\./.test(mine().textContent), "MET's answer");
    assert.match(mine().textContent, /Ingen farevarsel fra Meteorologisk institutt for stedene dine nå \(hentet kl\. \d\d[.:]\d\d\)\./);
    assert.equal(mine().querySelectorAll(".met").length, 0);
    assert.equal(seen.alerts.filter(a => /Meteorologisk/.test(a.body)).length, 0);
    stand.close();
  }
});

test("in the synthetic situation the weather warnings are the labelled example, and every sentence about one says so", async () => {
  const example = { kind: "example", alerts: parseAlerts(json("data/weather_example.json"), { baseMs: Date.now() }).alerts, at: Date.now() };
  const { stand, seen } = make(SYNTH, "nb", HYTTA, example);
  await stand.open({ blank: true });
  await until(() => /syntetisk eksempel/.test(mine().textContent), "the example");
  const row = mine().querySelectorAll(".st-mine-row").map(r => r.textContent).find(x => /^Hytta/.test(x));
  assert.match(row, /SYNTETISK TESTDATA: Gult farevarsel for snø, gjelder nå, til /);
  assert.doesNotMatch(row, /fra Meteorologisk institutt/);                // an example is never laid at MET's door
  assert.match(mine().textContent, /Farevarslene for vær her er et syntetisk eksempel, ikke utstedt av Meteorologisk institutt\./);
  const sent = seen.alerts.filter(a => /farevarsel for snø/.test(a.body));
  assert.equal(sent.length, 1);
  assert.match(sent[0].body, /^SYNTETISK TESTDATA: Gult farevarsel for snø, gjelder nå, til /);
});

// ---- NVE's modelled snow depth ---------------------------------------------------------------------------------------
const ymd = (base, add) => { const d = new Date(`${base}T12:00:00Z`); d.setUTCDate(d.getUTCDate() + add); return d.toISOString().slice(0, 10); };
// the server's answer for a square: 6 cm today, a snowfall on the sixth day ahead, 14 cm on the ninth
const snowDoc = (x, y) => { const today = "2026-11-24", depth = [5.8, 5.7, 5.6, 5.5, 5.4, 5.3, 5.5, 12.1, 12.3, 14.2, 14.3], fresh = [0, 0, 0, 0, 0, 0, 0.3, 7.3, 0.9, 2.9, 0.8];
  return { ok: true, retrieved: "2026-11-24T17:00:00+00:00", source: "NVE seNorge", credit: "Kilde: NVE (seNorge)", cell: { x, y, masl: 810 }, today,
    days: depth.map((v, i) => ({ date: ymd(today, i - 1), depth_cm: v, new_cm: fresh[i] })) }; };
const snowSec = () => A().querySelector(".st-snow");

test("snow depth is off until the person turns it on, and nothing about a place is asked for before that", async () => {
  const { stand, seen } = make(CALM, "nb", HYTTA, undefined, async (x, y) => snowDoc(x, y));
  await stand.open({ blank: true });
  assert.deepEqual(seen.squares, []);
  assert.match(mine().textContent, /Vis snødybde og snøskredvarsel \(NVE\)/);
  assert.match(mine().textContent, /Da sendes kilometerruta stedet ligger i til NVE, gjennom appens tjener\. Navn og nøyaktig posisjon sendes ikke\./);
  assert.match(mine().textContent, /Stedene lagres bare i denne nettleseren på denne enheten, og sendes ikke til noen\./);
  assert.doesNotMatch(mine().textContent, /Snødybde \d/);
  key("snow-on").click();
  await until(() => /Snødybde 6 cm nå/.test(mine().textContent), "the snow depth");
  assert.equal(seen.snowOn, true);                                        // the choice is kept for the next visit
  assert.equal(seen.squares.length, 2);                                   // one square per saved place, and no more
  assert.ok(seen.squares.every(q => /^\d+500,\d+500$/.test(q)), `only the centre of a square is sent: ${seen.squares}`);
  const row = mine().querySelectorAll(".st-mine-row").map(r => r.textContent).find(x => /^Hytta/.test(x));
  assert.match(row, /Snødybde 6 cm nå, ventet opptil 14 cm \S+ 3\. des\.$/);
  assert.match(mine().textContent, /Snødybden er NVEs beregning for kilometerruta hvert sted ligger i, ikke en måling på stedet\./);
  assert.match(mine().textContent, /Med snødybde slått på sendes kilometerruta hvert sted ligger i til NVE, ikke navn eller nøyaktig posisjon\./);
  assert.doesNotMatch(mine().textContent, /sendes ikke til noen/);        // the earlier promise is no longer made once it is on
  key("snow-off").click();
  assert.equal(seen.snowOn, false);
  assert.doesNotMatch(mine().textContent, /Snødybde \d/);
});

test("for a spot: the sentence, the days as columns with today and the highest day written, the numbers as a table, and what the numbers are", async () => {
  const { stand, seen } = make(CALM, "nb", HYTTA, undefined, async (x, y) => snowDoc(x, y));
  seen.snowOn = true;
  await stand.open({ preset: "hamar" });
  await until(() => snowSec() && /Snødybde 6 cm nå/.test(snowSec().textContent), "the snow depth");
  assert.match(answer().querySelectorAll(".st-ans").map(x => x.textContent).find(x => /^Snø/.test(x)), /^Snø på bakkenSnødybde 6 cm nå, ventet opptil 14 cm \S+ 3\. des\.$/);
  const cols = snowSec().querySelectorAll(".st-snow-col");
  assert.equal(cols.length, 11);
  assert.equal(cols.filter(c => c.classList.contains("ahead")).length, 9);             // the nine days after today are the forecast
  assert.equal(cols.filter(c => c.classList.contains("today")).length, 1);
  assert.deepEqual(cols.map(c => c.querySelector("b").textContent).filter(Boolean), ["6", "14"]);   // today, and the highest day ahead
  assert.equal(cols[1].querySelector("i").getAttribute("style"), "height:40%");        // 5.7 of 14.3 cm, on one scale from zero
  assert.equal(cols[10].querySelector("i").getAttribute("style"), "height:100%");
  assert.match(cols[10].getAttribute("title"), /3\. des\.: 14 cm$/);
  assert.match(snowSec().textContent, /beregnet til og med i dagNVEs prognose/);
  const rows = snowSec().querySelectorAll("tr").map(r => r.textContent);
  assert.equal(rows.length, 12);
  assert.match(rows[0], /^DagSnødybdeNysnø siste døgn$/);
  assert.match(rows[8], /30\. nov\. \(prognose\)12 cm7 cm$/);
  assert.match(snowSec().textContent, /NVEs snømodell \(seNorge\) for ruta på 1 × 1 km som stedet ligger i, 810 moh\. Beregnet, ikke målt på stedet: terreng og vind gir store lokale forskjeller\. Kilde: NVE \(seNorge\)\./);
});

test("when NVE's snow model cannot be had the app says so and shows no number; an empty answer counts the same", async () => {
  for (const answer of [async () => { throw new Error("502"); }, async () => ({ ok: false, error: "source_unavailable" }),
    async (x, y) => ({ ...snowDoc(x, y), days: snowDoc(x, y).days.map(d => ({ ...d, depth_cm: null })) })]) {
    const { stand, seen } = make(CALM, "nb", HYTTA, undefined, answer);
    seen.snowOn = true;
    await stand.open({ preset: "hamar" });
    await until(() => snowSec() && /Kan ikke hente/.test(snowSec().textContent), "the failure");
    assert.match(snowSec().textContent, /Kan ikke hente snødybde for stedet nå\./);
    assert.doesNotMatch(snowSec().textContent, /\d cm/);
    assert.equal(snowSec().querySelectorAll(".st-snow-col").length, 0);
    stand.close();
  }
});

test("a spot outside the county gets no snow lookup, and with snow depth off a spot only offers the switch", async () => {
  const a = make(CALM, "nb", null, undefined, async (x, y) => snowDoc(x, y));
  a.seen.snowOn = true;
  await a.stand.open({ lat: 59.9139, lon: 10.7522, raw: "59.9139,10.7522" });
  assert.equal(snowSec(), null);
  assert.deepEqual(a.seen.squares, []);
  a.stand.close();
  const b = make(CALM, "nb", null, undefined, async (x, y) => snowDoc(x, y));
  await b.stand.open({ preset: "hamar" });
  assert.match(snowSec().textContent, /^Snødybde herVis snødybde og snøskredvarsel \(NVE\)Da sendes kilometerruta/);
  assert.deepEqual(b.seen.squares, []);
});

// ---- sharing a place, and today's warnings straight from NVE -------------------------------------------------------------
test("a spot is shared as its position and the name it carries, and the person is told what the link holds", async () => {
  const { stand, seen } = make(CALM);
  await stand.open({ preset: "hamar" });
  key("share").click();
  await until(() => seen.shared.length === 1 && /Lenken er kopiert/.test(A().textContent), "the share");
  assert.equal(seen.shared[0].name, "Hamar, ved Mjøsa");
  assert.ok(Math.abs(seen.shared[0].lat - 60.794) < 0.01 && Math.abs(seen.shared[0].lon - 11.066) < 0.01, JSON.stringify(seen.shared[0]));
  assert.match(A().textContent, /Lenken er kopiert\. Den inneholder stedets posisjon og navn\./);
  await saveHere("Hytta");
  key("share").click();
  await until(() => seen.shared.length === 2, "the second share");
  assert.equal(seen.shared[1].name, "Hytta");                             // a saved place is shared under the person's own name
  seen.shareResult = "https://example.invalid/#stand=60.79450,11.06790";  // neither sharing nor copying worked: the link is shown instead
  key("share").click();
  await until(() => /Kopier lenken selv/.test(A().textContent), "the link");
  assert.match(A().textContent, /Kopier lenken selv: https:\/\/example\.invalid\/#stand=60\.79450,11\.06790/);
});

test("a link may carry a name: it is shown as plain text, cut to length, and offered when the spot is saved", async () => {
  const { stand } = make(CALM);
  await stand.open({ lat: 60.7945, lon: 11.0679, raw: "60.7945,11.0679", label: "  Hytta <b>til</b>\n Kari  " });
  assert.match(answer().textContent, /^Hytta <b>til<\/b> Kari/);          // text, not markup: the tags are letters on the screen
  assert.equal(answer().querySelectorAll("b").filter(x => x.textContent === "til").length, 0);
  key("mine-save").click();
  assert.equal(key("mine-name").value, "Hytta <b>til</b> Kari");
  stand.close();
  await stand.open({ lat: 60.7945, lon: 11.0679, raw: "60.7945,11.0679", label: "x".repeat(500) });
  assert.match(answer().textContent, /^x{40}Hamar kommune/);
});

test("today's warnings straight from NVE: the facts and NVE's own text are shown, a summary is not, and nothing is marked as an example", async () => {
  const LIVEFEED = { status: "live", fetched: "2026-11-24T17:00:00+00:00", covered_days: FEED.covered_days, source_url: "https://www.varsom.no/",
    warnings: FEED.warnings.map(w => ({ ...w, text_nb: "", text_en: "", unofficial_en: "", evidence: null, withheld: false })) };
  const { stand, seen } = make(LIVEFEED, "nb", HYTTA);
  await stand.open({ blank: true });
  const rows = mine().querySelectorAll(".st-mine-row").map(r => r.textContent);
  assert.match(rows[0], /^HyttaHamarNyttOransje flomvarsel fra \S+ 10\. aug, rødt \S+ 11\. aug\.$/);            // news for the saved place, with no example mark
  assert.doesNotMatch(mine().textContent, /ARKIVERT|SYNTETISK/);
  assert.equal(seen.alerts[0].title, "Hytta · Hamar");
  key("mine:a").click();
  await until(() => answer() && /Hytta/.test(answer().textContent), "the place");
  assert.match(rows[0], /Oransje flomvarsel/);
  assert.equal(answer().querySelectorAll(".st-grp-head")[0].textContent, "VarselI dag, direkte fra NVEBytt");   // no example mark
  assert.match(A().textContent, /Ingen oppsummering: varselet er hentet direkte fra NVE, og en oppsummering vises først når en person har lest den\./);
  assert.doesNotMatch(A().textContent, /Hamar: NVE varsler fare\./);      // the summary text of the other feeds is nowhere
  assert.equal(A().querySelector(".st-sum"), null);
  assert.doesNotMatch(A().textContent, /godkjent oppsummering/);            // nothing here was approved by anyone, and nothing says it was
  stand.close();
  const calm = make({ ...LIVEFEED, warnings: [] }, "nb", HYTTA);
  await calm.stand.open({ blank: true });
  key("mine:a").click();
  await until(() => answer() && /Hytta/.test(answer().textContent), "the place");
  assert.match(rows0(), /^Flom- og skredvarselIngen varsel på gult nivå eller høyere .* \(hentet direkte fra NVE\)\.$/);
  assert.match(A().textContent, /i dette datagrunnlaget \(hentet direkte fra NVE\)\./);
  assert.doesNotMatch(A().textContent, /godkjent oppsummering/);
  calm.stand.close();
  await stand.open({ blank: true });
  key("mine:a").click();
  await until(() => answer() && /Hytta/.test(answer().textContent), "the place again");
  key(`why:${FEED.warnings[0].id}`).click();                              // NVE's own text is still one press away
  assert.match(A().textContent, /Hva bør du gjøreNVE-RÅD senere\./);          // the day shown is the one with most warnings, 11 August
});

// ---- river now -----------------------------------------------------------------------------------------------------------
// two stations near Hamar and one far away, in the shape of the bundled file
const STATIONS = { retrieved: "2026-11-24T12:00:00+00:00", source: "NVE HydAPI", credit: "Kilde: NVE (HydAPI)", unit: "m3/s", sizes: { qm: "Middelflom", q5: "5-årsflom", q50: "50-årsflom" },
  columns: ["id", "name", "river", "municipality_id", "lat", "lon", "masl", "qm", "q5", "q50"], rows: [
    ["2.1.0", "Nærbekken", "Flagstadelva", "3403", 60.83, 11.09, 150, 40, 60, 90],
    ["2.2.0", "Storelva bru", "Svartelva", "3403", 60.76, 11.2, 130, 120, 160, 240],
    ["2.9.0", "Langt unna", "Otta", "3437", 61.77, 9.53, 300, 500, 700, 900]] };
const flowAt = (q, hoursAgo = 1) => id => ({ ok: true, retrieved: new Date().toISOString(), station: id, time: new Date(Date.now() - hoursAgo * 3600000).toISOString(), flow: q, unit: "m3/s" });
const riverSec = () => A().querySelector(".st-river");

test("river now: the nearest station is named with its river and distance, the flow stands beside NVE's sizes, and nothing is called safe", async () => {
  const { stand, seen } = make(CALM, "nb", null, undefined, undefined, { stations: STATIONS, flow: flowAt(47.5) });
  await stand.open({ preset: "hamar" });
  await until(() => riverSec() && /Vannføring 47,5 m³\/s, målt/.test(riverSec().textContent), "the flow");
  assert.deepEqual(seen.stations, ["2.1.0"]);                             // the station is asked for by its number, and only the nearest
  assert.match(riverSec().textContent, /^Elva nå: nærmeste målestasjonNærbekken · Flagstadelva · \d[\d,]* km unna/);
  assert.match(riverSec().textContent, /Over middelflom \(40 m³\/s\), under 5-årsflom \(60 m³\/s\)\./);
  const fill = riverSec().querySelector(".st-flow-fill"), ticks = riverSec().querySelectorAll(".st-flow-tick");
  assert.equal(fill.getAttribute("style"), "width:48.0%");                // 47.5 of 99: zero to a little past the 50-year flood
  assert.deepEqual(ticks.map(x => x.getAttribute("style")), ["left:40.4%", "left:60.6%", "left:90.9%"]);
  assert.deepEqual(ticks.map(x => x.textContent), ["middel", "5 år", "50 år"]);
  assert.match(riverSec().textContent, /Stasjonen måler Flagstadelva\. Det er ikke sikkert det er elva nærmest deg, og vannføringen sier ikke hvor vannet står der du er\./);
  assert.match(riverSec().textContent, /NVEs flomstørrelser for stasjonen: middelflom 40, 5-årsflom 60 og 50-årsflom 90 m³\/s\. Kilde: NVE \(HydAPI\)\./);
  assert.doesNotMatch(riverSec().textContent, /trygg|ufarlig|ingen fare/i);
  key("river:2.2.0").click();                                             // the next nearest station can be chosen
  await until(() => /Storelva bru · Svartelva/.test(riverSec().textContent) && /målt/.test(riverSec().textContent), "the other station");
  assert.match(riverSec().textContent, /Under middelflom \(120 m³\/s\)\./);
  assert.deepEqual(seen.stations, ["2.1.0", "2.2.0"]);
});

test("river now: each of NVE's sizes is named when the flow has reached it, an old measurement is not shown as now, and a failure is said", async () => {
  for (const [q, want] of [[10, /Under middelflom \(40 m³\/s\)\./], [40, /Over middelflom \(40 m³\/s\), under 5-årsflom/], [75, /Over 5-årsflom \(60 m³\/s\), under 50-årsflom \(90 m³\/s\)\./], [130, /Over 50-årsflom \(90 m³\/s\)\./]]) {
    const { stand } = make(CALM, "nb", null, undefined, undefined, { stations: STATIONS, flow: flowAt(q) });
    await stand.open({ preset: "hamar" });
    await until(() => riverSec() && /målt/.test(riverSec().textContent), `the flow ${q}`);
    assert.match(riverSec().textContent, want);
    stand.close();
  }
  const old = make(CALM, "nb", null, undefined, undefined, { stations: STATIONS, flow: flowAt(55, 30) });
  await old.stand.open({ preset: "hamar" });
  await until(() => riverSec() && /Siste måling/.test(riverSec().textContent), "the old measurement");
  assert.match(riverSec().textContent, /Siste måling er 55 m³\/s fra .*\. Den er for gammel til å vises som vannføringen nå\./);
  assert.equal(riverSec().querySelector(".st-flow"), null);               // no bar and no comparison for an old number
  assert.doesNotMatch(riverSec().textContent, /Over middelflom|Under middelflom/);
  old.stand.close();
  for (const flow of [async () => { throw new Error("502"); }, async () => ({ ok: false, error: "no_key" }), id => ({ ...flowAt(1)(id), flow: null, time: null })]) {
    const bad = make(CALM, "nb", null, undefined, undefined, { stations: STATIONS, flow });
    await bad.stand.open({ preset: "hamar" });
    await until(() => riverSec() && /Kan ikke hente/.test(riverSec().textContent), "the failure");
    assert.match(riverSec().textContent, /Kan ikke hente vannføringen nå\./);
    assert.doesNotMatch(riverSec().textContent, /\d m³\/s, målt/);
    bad.stand.close();
  }
});

test("river now: no station within 30 km is said as that, a server without the lookup shows no river section, and nothing is asked", async () => {
  const far = make(CALM, "nb", null, undefined, undefined, { stations: { ...STATIONS, rows: [STATIONS.rows[2]] }, flow: flowAt(5) });
  await far.stand.open({ preset: "hamar" });
  await until(() => riverSec() && /innen 30 km/.test(riverSec().textContent), "the answer");
  assert.match(riverSec().textContent, /NVE har ingen målestasjon med flomstørrelser innen 30 km fra stedet\./);
  assert.deepEqual(far.seen.stations, []);
  far.stand.close();
  const none = make(CALM, "nb", null, undefined, undefined, { stations: STATIONS, flow: flowAt(5) });
  none.seen.lacks.push("river");
  await none.stand.open({ preset: "hamar" });
  assert.equal(riverSec(), null);
  assert.deepEqual(none.seen.stations, []);
});

// ---- the person's own snow limit -------------------------------------------------------------------------------------------
test("a saved place can carry the person's own snow limit, and reaching it in NVE's model is told once", async () => {
  const { stand, seen } = make(CALM, "nb", HYTTA, undefined, async (x, y) => snowDoc(x, y));
  seen.snowOn = true;
  await stand.open({ blank: true });
  key("mine:a").click();
  await until(() => snowSec() && /Snødybde 6 cm nå/.test(snowSec().textContent), "the snow depth");
  assert.match(snowSec().textContent, /Si fra når NVE venter.*cm snø eller mer her/);
  type("snow-limit", "abc");
  key("snow-limit-ok").click();
  assert.match(A().textContent, /Skriv et helt tall fra 1 til 1000, eller la feltet stå tomt\./);
  assert.equal(saved(seen).places.find(x => x.id === "a").snowLimit, null);
  const before = seen.alerts.length;
  type("snow-limit", "12");
  key("snow-limit-ok").click();
  assert.equal(saved(seen).places.find(x => x.id === "a").snowLimit, 12);
  assert.match(snowSec().textContent, /Grensen din er 12 cm\./);
  const told = seen.alerts.slice(before);
  assert.equal(told.length, 1);                                           // NVE's model passes 12 cm on 30 November
  assert.equal(told[0].title, "Hytta · Hamar");
  assert.match(told[0].body, /^NVE venter 12 cm snø \S+ 30\. nov\. Grensen din er 12 cm\.$/);
  key("snow-limit-ok").click();                                           // the same limit and the same day again: not told twice
  assert.equal(seen.alerts.length, before + 1);
  type("snow-limit", "200");                                              // a limit NVE's model does not reach: nothing to tell
  key("snow-limit-ok").click();
  assert.equal(seen.alerts.length, before + 1);
  type("snow-limit", "");                                                 // an empty field removes the limit
  key("snow-limit-ok").click();
  assert.equal(saved(seen).places.find(x => x.id === "a").snowLimit, null);
  assert.doesNotMatch(snowSec().textContent, /Grensen din er/);
});

test("a limit already passed today says so, and an unsaved spot is told to save the place first", async () => {
  const { stand, seen } = make(CALM, "nb", HYTTA, undefined, async (x, y) => snowDoc(x, y));
  seen.snowOn = true;
  await stand.open({ blank: true });
  key("mine:a").click();
  await until(() => snowSec() && /Snødybde 6 cm nå/.test(snowSec().textContent), "the snow depth");
  const before = seen.alerts.length;
  type("snow-limit", "5");
  key("snow-limit-ok").click();
  assert.match(seen.alerts[before].body, /^Snødybden er 6 cm nå\. Grensen din er 5 cm\.$/);
  stand.close();
  const b = make(CALM, "nb", null, undefined, async (x, y) => snowDoc(x, y));
  b.seen.snowOn = true;
  await b.stand.open({ preset: "hamar" });
  await until(() => snowSec() && /Snødybde 6 cm nå/.test(snowSec().textContent), "the snow depth");
  assert.match(snowSec().textContent, /Lagre stedet for å sette din egen grense for snødybde\./);
  assert.equal(key("snow-limit"), null);
});

// ---- NVE's avalanche warning ---------------------------------------------------------------------------------------------
const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
// the server's answer: `levels` for today and the two days after it, as NVE gives them (0 = not assessed, with NVE's own words)
const avalDoc = levels => ({ ok: true, retrieved: new Date().toISOString(), source: "NVE Varsom snøskredvarsel", credit: "Varsler fra Snøskredvarslingen i Norge og www.varsom.no",
  today: today(), region: { id: 3028, name: "Jotunheimen", type: "A" },
  days: levels.map((lv, i) => ({ date: ymd(today(), i), level: lv, name: lv ? `${lv} ${["", "Liten", "Moderat", "Betydelig", "Stor", "Meget stor"][lv]}` : null, main: lv ? `NVE-SKREDTEKST nivå ${lv}.` : "Ikke vurdert" })) });
const avalRow = () => answer().querySelectorAll(".st-ans").map(x => x.textContent).find(x => /^Snøskred/.test(x));
const avalSec = () => A().querySelector(".st-aval");

test("avalanche: NVE's level and name for the region today, each day with NVE's main text, and what the level does and does not say", async () => {
  const { stand, seen } = make(CALM, "nb", null, undefined, undefined, undefined, async () => avalDoc([3, 2, 0]));
  seen.snowOn = true;                                                     // the same switch as snow depth: the lookup names the square
  await stand.open({ preset: "hamar" });
  await until(() => avalRow() && /faregrad/.test(avalRow()), "the avalanche warning");
  assert.match(avalRow(), /^SnøskredSnøskred: faregrad 3 \(betydelig\) i Jotunheimen i dag\.$/);   // the number is written once
  assert.equal(seen.regions.length, 1);
  assert.match(seen.regions[0], /^\d+500,\d+500$/);
  const days = avalSec().querySelectorAll(".st-aval-day").map(d => d.textContent);
  assert.equal(days.length, 3);
  assert.match(days[0], /faregrad 3 \(betydelig\)NVE-SKREDTEKST nivå 3\.$/);
  assert.match(days[1], /faregrad 2 \(moderat\)NVE-SKREDTEKST nivå 2\.$/);
  assert.match(days[2], /ikke vurdert$/);                                 // a day NVE has not assessed is said to be that, with no text made up
  assert.match(avalSec().textContent, /^Snøskredvarsel fra NVE: Jotunheimen/);
  assert.match(avalSec().textContent, /Faregraden gjelder hele regionen, ikke stedet: terrenget avgjør\./);
  assert.match(avalSec().textContent, /Varsler fra Snøskredvarslingen i Norge og www\.varsom\.no\. Se hele varselet på varsom\.no/);
});

test("avalanche: a region NVE has not assessed is never shown as no danger; outside every region, a failure, and the switch off each say what is so", async () => {
  const a = make(CALM, "nb", null, undefined, undefined, undefined, async () => avalDoc([0, 0, 0]));
  a.seen.snowOn = true;
  await a.stand.open({ preset: "hamar" });
  await until(() => avalRow() && /ikke vurdert/.test(avalRow()), "the answer");
  assert.match(avalRow(), /^SnøskredNVE har ikke vurdert snøskredfaren i Jotunheimen i dag\. Det er ikke det samme som at det ikke er fare\.$/);
  assert.doesNotMatch(answer().textContent, /faregrad|ingen fare\b/);
  a.stand.close();
  const b = make(CALM, "nb", null, undefined, undefined, undefined, async () => ({ ...avalDoc([]), region: null, days: [] }));
  b.seen.snowOn = true;
  await b.stand.open({ preset: "hamar" });
  await until(() => avalRow() && /varslingsregioner/.test(avalRow()), "the answer");
  assert.match(avalRow(), /Stedet ligger ikke i en av NVEs varslingsregioner for snøskred\./);
  assert.equal(avalSec(), null);
  b.stand.close();
  const c = make(CALM, "nb", null, undefined, undefined, undefined, async () => { throw new Error("502"); });
  c.seen.snowOn = true;
  await c.stand.open({ preset: "hamar" });
  await until(() => avalRow() && /Kan ikke hente/.test(avalRow()), "the failure");
  assert.match(avalRow(), /Kan ikke hente snøskredvarselet for stedet nå\./);
  c.stand.close();
  const d = make(CALM, "nb", null, undefined, undefined, undefined, async () => avalDoc([4, 4, 4]));   // the switch is off: nothing is asked
  await d.stand.open({ preset: "hamar" });
  assert.equal(avalRow(), undefined);
  assert.deepEqual(d.seen.regions, []);
});

test("with a pin down, 'all my places' leads back to the first screen with the whole list", async () => {
  const { stand, seen } = make(CALM, "nb", HYTTA);
  await stand.open({ blank: true });
  key("mine:a").click();
  await until(() => answer() && /Hytta/.test(answer().textContent), "the place");
  assert.equal(mine().querySelectorAll(".st-mine-row").length, 0);        // a row of buttons here, not the list
  key("mine-all").click();
  await until(() => stand.active && !answer() && mine() && mine().querySelectorAll(".st-mine-row").length === 2, "the first screen");
  assert.match(A().textContent, /^Mine steder \(2\)/);
  assert.equal(stand.tab(), "mine");
  assert.equal(seen.exits, 0);                                            // straight back to the list, not through the overview
});

// ---- reading a place: one row per topic ------------------------------------------------------------------------------------
const topics = () => answer().querySelectorAll(".st-topic");
const short = i => (topics()[i].querySelector(".st-short") || { textContent: null }).textContent;

test("each topic has a plain name and a short answer, and '?' says what the topic is, once asked", async () => {
  const { stand } = make(FEED);
  await stand.open({ preset: "hamar" });
  assert.deepEqual(topics().map(r => r.querySelector("small").textContent), ["Flom- og skredvarsel", "Flomsone", "Tidligere skred"]);
  assert.match(short(0), /^Oransje fra \S+ 10\. aug, rødt \S+ 11\. aug$/);   // what starts when, then the highest level with its day
  assert.equal(short(1), "Innenfor (20-årsflom)");
  assert.match(short(2), /^(Ingen registrert|\d+ registrert) innen 1 km$/);
  assert.equal(answer().querySelector(".st-what"), null);                 // no explanation until it is asked for
  key("what:flood").click();
  assert.match(answer().querySelector(".st-what").textContent, /^Områder NVE har beregnet blir stående under vann ved en flom av en viss størrelse\. En 20-årsflom har 5 % sjanse hvert år\./);
  assert.equal(key("what:flood").getAttribute("aria-expanded"), "true");
  assert.equal(key("what:flood").getAttribute("aria-label"), "Hva er «Flomsone»?");
  key("what:slide").click();                                              // one explanation at a time
  assert.equal(answer().querySelectorAll(".st-what").length, 1);
  assert.match(answer().querySelector(".st-what").textContent, /^Jord- og flomskred som er registrert hos NVE i nærheten\./);
  key("what:slide").click();
  assert.equal(answer().querySelector(".st-what"), null);
  for (const k of ["warn", "flood", "slide"]) assert.ok(key(`more:${k}`), `${k} leads to its details`);
  assert.equal(short(0) === null, false);
});

test("short answers never say more than the sentence: unknown, not mapped, outside and switched off are each said as that", async () => {
  const a = make({ status: "unable", text_nb: "Kan ikke avgjøre.", text_en: "Unable to determine." });
  await a.stand.open({ preset: "hamar" });
  assert.equal(short(0), "Kan ikke avgjøre");                             // never "no warning" when the feed cannot say
  a.stand.close();
  const b = make(CALM);
  await b.stand.open({ lat: 62.05, lon: 9.1, raw: "62.05,9.1" });         // high ground in Lesja, far from any calculated zone
  assert.equal(short(0), "Ingen varsel");
  assert.equal(short(1), "Ikke kartlagt her");
  b.stand.close();
  const c = make(CALM, "nb", null, undefined, async (x, y) => snowDoc(x, y));   // snow can be had, but the person has not turned it on
  await c.stand.open({ preset: "hamar" });
  const snow = topics().find(r => r.querySelector("small").textContent === "Snø på bakken");
  assert.equal(snow.querySelector(".st-short").textContent, "Ikke slått på");
  assert.match(snow.textContent, /Slå på for å se snødybde og snøskredvarsel for stedet\./);
  assert.deepEqual(c.seen.squares, []);                                   // and nothing was asked for
});

test("the first screen says what the app shows, topic by topic, in the same words as the '?'", async () => {
  const { stand } = make(CALM);
  await stand.open({ blank: true });
  const guide = A().querySelector(".st-guide");
  assert.match(guide.textContent, /^Hva viser appen\?/);
  assert.deepEqual(guide.querySelectorAll("b").map(x => x.textContent),
    ["Flom- og skredvarsel", "Flomsone", "Tidligere skred", "Farevarsel for vær", "Elva nå", "Snø på bakken", "Snøskred"]);
  assert.match(guide.textContent, /Hvor mye snø som ligger på bakken, beregnet av NVE for kvadratkilometeren stedet ligger i\./);
  assert.doesNotMatch(guide.textContent, /trygg|ufarlig/i);
});

test("the details of weather, river, snow and avalanche stay folded until 'see more', and fold again on a second press", async () => {
  const { stand, seen } = make(CALM, "nb", null, live(metDoc()), async (x, y) => snowDoc(x, y), { stations: STATIONS, flow: flowAt(47.5) }, async () => avalDoc([3, 2, 0]));
  seen.snowOn = true;
  await stand.open({ preset: "hamar" });
  await until(() => riverSec() && /målt/.test(riverSec().textContent) && snowSec() && /6 cm nå/.test(snowSec().textContent) && avalSec() && A().querySelector(".st-met"), "the details");
  const sections = () => ({ met: A().querySelector(".st-met").hidden, river: riverSec().hidden, snow: snowSec().hidden, aval: avalSec().hidden });
  assert.deepEqual(sections(), { met: true, river: true, snow: true, aval: true });   // the short answers are what is seen first
  assert.equal(A().querySelector(".st-sec").hidden, false);               // the warning's own details are always there
  assert.equal(key("more:snow").textContent, "Se mer");
  key("more:snow").click();
  assert.deepEqual(sections(), { met: true, river: true, snow: false, aval: true });
  assert.equal(key("more:snow").textContent, "Skjul");
  assert.equal(key("more:snow").getAttribute("aria-expanded"), "true");
  key("more:river").click();                                              // one does not close another
  assert.deepEqual(sections(), { met: true, river: false, snow: false, aval: true });
  key("more:snow").click();
  assert.deepEqual(sections(), { met: true, river: false, snow: true, aval: true });
  assert.deepEqual(seen.squares.length, 1);                               // folding and unfolding asks NVE for nothing more
  await stand.close();
  await stand.open({ preset: "lillehammer" });                            // a new spot starts folded again
  await until(() => riverSec(), "the next spot");
  assert.equal(riverSec().hidden, true);
});

test("with snow depth off the switch is never folded away", async () => {
  const { stand } = make(CALM, "nb", null, undefined, async (x, y) => snowDoc(x, y));
  await stand.open({ preset: "hamar" });
  assert.equal(snowSec().hidden, false);
  assert.ok(key("snow-on"), "the switch is there to press");
});

// ---- the person's own river limit ------------------------------------------------------------------------------------------
test("a saved place can ask to be told when the flow reaches one of NVE's sizes, and is told once", async () => {
  const { stand, seen } = make(CALM, "nb", HYTTA, undefined, undefined, { stations: STATIONS, flow: flowAt(47.5) });
  await stand.open({ blank: true });
  key("mine:a").click();
  await until(() => riverSec() && /målt/.test(riverSec().textContent), "the flow");
  assert.match(riverSec().textContent, /Si fra når vannføringen her nårmiddelflom \(40\)5-årsflom \(60\)50-årsflom \(90\)/);
  const before = seen.alerts.length;
  key("river-limit:q5").click();                                          // 47.5 is under the 5-year flood (60): nothing to tell yet
  assert.deepEqual(saved(seen).places.find(x => x.id === "a").river, { station: "2.1.0", size: "q5" });
  assert.equal(key("river-limit:q5").getAttribute("aria-pressed"), "true");
  assert.equal(seen.alerts.length, before);
  key("river-limit:qm").click();                                          // the mean flood (40) is already reached
  assert.equal(seen.alerts.length, before + 1);
  assert.equal(seen.alerts[before].title, "Hytta · Hamar");
  assert.equal(seen.alerts[before].body, "Vannføringen ved Nærbekken er 47,5 m³/s, over middelflom (40 m³/s).");
  stand.refresh();
  assert.equal(seen.alerts.length, before + 1);                           // the same thing is not told twice
  key("river-limit:qm").click();                                          // a press on the chosen size removes the limit
  assert.equal(saved(seen).places.find(x => x.id === "a").river, null);
  assert.match(seen.said[seen.said.length - 1], /Grensen for vannføring er fjernet\./);
});

test("the river limit is checked when the saved places are read, without opening the place, and an old measurement decides nothing", async () => {
  const withLimit = JSON.stringify({ v: 1, seen: {}, places: [{ id: "a", name: "Hytta", lat: 60.7945, lon: 11.0679, muni: "3403", muniName: "Hamar", added: null,
    river: { station: "2.1.0", size: "q5" } }] });
  const a = make(CALM, "nb", withLimit, undefined, undefined, { stations: STATIONS, flow: flowAt(75) });
  await a.stand.open({ blank: true });
  await until(() => a.seen.alerts.length === 1, "the news");
  assert.deepEqual(a.seen.stations, ["2.1.0"]);                           // only the station the person asked about
  assert.equal(a.seen.alerts[0].body, "Vannføringen ved Nærbekken er 75 m³/s, over 5-årsflom (60 m³/s).");
  assert.match(mine().querySelectorAll(".st-mine-row")[0].textContent, /^HyttaHamarNytt/);
  a.stand.close();
  const b = make(CALM, "nb", withLimit, undefined, undefined, { stations: STATIONS, flow: flowAt(75, 30) });   // thirty hours old
  await b.stand.open({ blank: true });
  await until(() => b.seen.stations.length === 1, "the lookup");
  await new Promise(r => setTimeout(r, 30));
  assert.deepEqual(b.seen.alerts, []);
  b.stand.close();
  const c = make(CALM, "nb", null, undefined, undefined, { stations: STATIONS, flow: flowAt(75) });             // an unsaved spot cannot carry a limit
  await c.stand.open({ preset: "hamar" });
  await until(() => riverSec() && /målt/.test(riverSec().textContent), "the flow");
  assert.match(riverSec().textContent, /Lagre stedet for å få beskjed når vannføringen når en av NVEs flomstørrelser\./);
  assert.equal(key("river-limit:qm"), null);
});

// ---- repairs after an independent read of the code (F34) ---------------------------------------------------------------------
test("while a new spot is being looked up, nothing about the earlier spot is said under it", async () => {
  const { stand } = make(FEED);
  await stand.open({ preset: "hamar" });
  assert.match(B().textContent, /innenfor området NVE har beregnet/);     // Hamar by the lake is inside the 20-year area
  key("pre:lillehammer").click();                                         // the lookup has started and has not answered yet
  assert.equal(answer(), null);
  assert.equal(B().textContent, "");                                      // the earlier spot's flood sentence is gone at once
  await until(() => answer() && /Lillehammer/.test(answer().textContent), "the new spot");
});

test("news about a place is told for a new warning, a raised level and an ended one, but not when the days only roll forward", async () => {
  const seenBefore = JSON.stringify({ v: 1, seen: { hans: { a: "w:4:2023-08-10:flood" } }, places: [
    { id: "a", name: "Hytta", lat: 60.7945, lon: 11.0679, muni: "3403", muniName: "Hamar", added: null }] });
  // the same warning a day later: the red day has passed, so the highest level in view is lower and the first day is later
  const rolled = { status: "approved", covered_days: ["2023-08-12", "2023-08-13"], warnings: [warning("3403", "Hamar", "flood", [day("2023-08-12", 3), day("2023-08-13", 2)])] };
  const { stand, seen, state } = make(rolled, "nb", seenBefore);
  await stand.open({ blank: true });
  assert.deepEqual(seen.alerts, []);                                      // "lowered" and "moved" are not news
  assert.doesNotMatch(mine().textContent, /Nytt/);
  assert.equal(saved(seen).seen.hans.a, "w:3:2023-08-12:flood");          // what is seen is still kept up to date
  state.feed = { ...rolled, warnings: [warning("3403", "Hamar", "flood", [day("2023-08-12", 3), day("2023-08-13", 4)])] }; stand.refresh();
  assert.equal(seen.alerts.length, 1);                                    // a raised level is
  assert.match(seen.alerts[0].body, /^Varselet er hevet fra oransje til rødt nivå\.$/);
});

test("being over the snow limit is one piece of news for as long as it lasts, not one a day", async () => {
  const told = JSON.stringify({ v: 1, seen: { snow: { a: "over:5" } }, places: [
    { id: "a", name: "Hytta", lat: 60.7945, lon: 11.0679, muni: "3403", muniName: "Hamar", added: null, snowLimit: 5 }] });
  const { stand, seen } = make(CALM, "nb", told, undefined, async (x, y) => snowDoc(x, y));
  seen.snowOn = true;
  await stand.open({ blank: true });
  await until(() => /Snødybde 6 cm nå/.test(mine().textContent), "the snow depth");
  assert.deepEqual(seen.alerts, []);                                      // told on an earlier day already
  assert.equal(saved(seen).seen.snow.a, "over:5");
});

test("news about a limit is written on the place's row, is not marked as an example, and survives a change of situation", async () => {
  const withLimit = JSON.stringify({ v: 1, seen: {}, places: [{ id: "a", name: "Hytta", lat: 60.7945, lon: 11.0679, muni: "3403", muniName: "Hamar", added: null,
    river: { station: "2.1.0", size: "q5" } }] });
  const { stand, seen, state } = make(CALM, "nb", withLimit, undefined, undefined, { stations: STATIONS, flow: flowAt(75) });
  await stand.open({ blank: true });
  await until(() => seen.alerts.length === 1, "the news");
  const line = () => mine().querySelectorAll(".st-mine-row")[0].textContent;
  assert.match(line(), /Vannføringen ved Nærbekken er 75 m³\/s, over 5-årsflom \(60 m³\/s\)\.$/);   // the text, not only a mark
  state.feed = SYNTH; stand.refresh();                                    // another situation: the river is the same river
  assert.match(line(), /Vannføringen ved Nærbekken er 75 m³\/s/);
  key("mine:a").click();
  await until(() => answer() && /Hytta/.test(answer().textContent) && news(), "the place");
  assert.match(news().textContent, /Vannføringen ved Nærbekken er 75 m³\/s/);
  assert.doesNotMatch(news().textContent.split("Vannføringen")[0].split("Hytta").pop(), /SYNTETISK|ARKIVERT/);   // a measurement is not an example
  key("mine-all").click();                                                // back on the first screen: read at the place, so it is gone
  await until(() => stand.active && !answer() && mine(), "the first screen");
  assert.doesNotMatch(line(), /Vannføringen/);
  assert.equal(seen.alerts.filter(a => /Vannføringen/.test(a.body)).length, 1);   // and it was told once
});

test("an answer from a lookup is asked for again after a while, and what is typed in the limit field survives the redraw", async () => {
  const { stand, seen } = make(CALM, "nb", HYTTA, undefined, async (x, y) => snowDoc(x, y), { stations: STATIONS, flow: flowAt(47.5) });
  seen.snowOn = true;
  await stand.open({ blank: true });
  key("mine:a").click();
  await until(() => snowSec() && /6 cm nå/.test(snowSec().textContent) && riverSec() && /målt/.test(riverSec().textContent), "the answers");
  const asked = { squares: seen.squares.length, stations: seen.stations.length };
  type("snow-limit", "33");                                               // typed, not saved yet
  stand.tick();                                                           // ten minutes on: nothing is due
  assert.deepEqual({ squares: seen.squares.length, stations: seen.stations.length }, asked);
  assert.equal(key("snow-limit").value, "33");
  const clock = Date.now;
  Date.now = () => clock() + 31 * 60000;                                  // half an hour on: both are asked for again
  try {
    stand.tick();
    assert.ok(seen.squares.length > asked.squares && seen.stations.length > asked.stations, JSON.stringify(seen.squares.length) + " " + seen.stations.length);
    assert.match(snowSec().textContent, /6 cm nå/);                       // the earlier answer stays on the screen until the new one is in
    assert.equal(key("snow-limit").value, "33");
  } finally { Date.now = clock; }
});

test("a saved place whose warning cannot be determined is marked as unknown on its button, not as having no warning", async () => {
  const { stand } = make({ status: "unable", text_nb: "Kan ikke avgjøre.", text_en: "Unable to determine." }, "nb", HYTTA);
  await stand.open({ blank: true });
  assert.ok(key("mine:a").classList.contains("unk"));
  stand.close();
  const b = make(CALM, "nb", HYTTA);
  await b.stand.open({ blank: true });
  assert.equal(key("mine:a").classList.contains("unk"), false);
});

// ---- the tabs, and the short answer in three groups ------------------------------------------------------------------------
test("the tabs: a saved place is read under 'My places', any other spot under 'A place', and a tab opens at its start", async () => {
  const { stand, seen } = make(CALM, "nb", HYTTA);
  await stand.open({ blank: true });
  assert.equal(stand.tab(), "mine");
  assert.equal(key("find"), null);                                        // the search belongs to the other tab
  key("mine:a").click();
  await until(() => answer() && /Hytta/.test(answer().textContent), "the place");
  assert.equal(stand.tab(), "mine");
  assert.match(A().textContent, /^Mine steder \(2\)Hytta/);
  assert.ok(key("mine:b"), "the other saved places are a press away");
  assert.equal(key("find"), null);
  await stand.home("place");
  assert.equal(stand.tab(), "place");
  assert.equal(answer(), null);                                           // the start of the tab: no place open
  assert.match(A().textContent, /^Hvor er du\?/);
  key("pre:lillehammer").click();
  await until(() => answer() && /Lillehammer/.test(answer().textContent), "the spot");
  assert.equal(stand.tab(), "place");
  assert.equal(key("mine:a"), null);                                      // the saved places are under their own tab
  await stand.home("mine");
  assert.equal(stand.tab(), "mine");
  assert.equal(answer(), null);
  assert.equal(mine().querySelectorAll(".st-mine-row").length, 2);
  await stand.home("mine");                                               // pressed again: still the list
  assert.equal(mine().querySelectorAll(".st-mine-row").length, 2);
  assert.equal(seen.exits, 0);                                            // moving between the tabs never passes through the overview
  stand.close();
  await stand.home("place");                                              // from the overview: the panel opens on the tab pressed
  assert.equal(stand.active, true);
  assert.equal(stand.tab(), "place");
});

test("'My places' with nothing saved says how to save a place and leads to the search; news leads the other way", async () => {
  const { stand, state } = make(CALM, "nb", null);
  await stand.open({ blank: true, tab: "mine" });
  assert.equal(stand.tab(), "mine");
  assert.match(mine().textContent, /finn stedet under «Et sted», og velg «Lagre stedet»/);
  key("find-place").click();
  await until(() => stand.tab() === "place" && key("find"), "the search");
  key("pre:hamar").click();
  await until(() => answer(), "the place");
  await saveHere("Hytta");
  await stand.home("place");
  state.feed = SYNTH; stand.refresh();                                    // a warning for the saved place in another situation
  key("news-mine").click();                                               // on the start of "A place" the news is a button to it
  await until(() => stand.tab() === "mine", "the saved places");
  assert.match(mine().textContent, /Nytt/);
});

test("the short answer comes in three groups: the warning with its situation, NVE's maps, and what is always today", async () => {
  const { stand } = make(FEED, "nb", null, undefined, undefined, { stations: STATIONS, flow: flowAt(47.5) });
  await stand.open({ preset: "hamar" });
  await until(() => answer() && /m³\/s/.test(answer().textContent), "the flow");
  assert.deepEqual(answer().querySelectorAll(".st-grp-head").map(x => x.textContent),
    ["VarselARKIVERT Etter Hans, 10.–12. aug. 2023Bytt", "KartNVEs kart, de samme uansett situasjon", "Akkurat nåAlltid i dag, uansett situasjon"]);
  assert.deepEqual(answer().querySelectorAll(".st-grp").map(g => g.querySelectorAll(".st-topic").map(r => r.querySelector("small").textContent)),
    [["Flom- og skredvarsel"], ["Flomsone", "Tidligere skred"], ["Elva nå"]]);
  stand.close();
  const live = make({ ...FEED, status: "live" }, "en", null, undefined, undefined, { stations: STATIONS, flow: flowAt(47.5) });
  await live.stand.open({ preset: "hamar" });
  await until(() => answer() && /m³\/s/.test(answer().textContent), "the flow");
  assert.deepEqual(answer().querySelectorAll(".st-grp-head").map(x => x.textContent),
    ["WarningI dag, direkte fra NVEChange", "MapsNVE's maps, the same whatever the situation", "Right nowToday"]);
});
