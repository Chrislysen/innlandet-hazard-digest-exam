// The map's events carry a position that over terrain costs a read-back from the graphics card. It is worked out only when
// something reads it, and one scroll reuses the point it found while the pointer stays put (app/js/mapview.js).
import test from "node:test";
import assert from "node:assert/strict";

class LngLat {
  constructor(lng, lat) { this.lng = lng; this.lat = lat; }
  toArray() { return [this.lng, this.lat]; }
}
globalThis.maplibregl = { LngLat };
const { lazyLngLat, askGroundOnlyWhenNeeded } = await import("../../app/js/mapview.js");

function fakeMap() {
  const seen = { ground: 0, scroll: 0 }, on = {};
  const map = {
    unproject: p => { seen.ground++; const [x, y] = Array.isArray(p) ? p : [p.x, p.y]; return new LngLat(10 + x / 1000, 60 + y / 1000); },
    scrollZoom: { _tr: { unproject: p => { seen.scroll++; return new LngLat(10 + p.x / 1000, 60 + p.y / 1000); } } },
    on: (ev, fn) => { (on[ev] = on[ev] || []).push(fn); },
  };
  return { map, seen, fire: ev => (on[ev] || []).forEach(fn => fn({})) };
}

test("a position is worked out only when it is read, once, and behaves as the map library's own", () => {
  let n = 0;
  const ll = lazyLngLat(() => { n++; return new LngLat(10.5, 60.8); });
  assert.equal(n, 0);
  assert.ok(ll instanceof LngLat);
  assert.equal(ll.lat, 60.8);
  assert.deepEqual(ll.toArray(), [10.5, 60.8]);
  assert.equal(JSON.stringify(ll), '{"lng":10.5,"lat":60.8}');
  assert.equal(n, 1);
});

test("the map's events no longer ask for the ground unless the position is read, and then get the same point", () => {
  const { map, seen } = fakeMap();
  askGroundOnlyWhenNeeded(map);
  const point = { x: 300, y: 200 };
  const moves = Array.from({ length: 50 }, () => map.unproject(point));    // fifty mouse moves nobody listens to
  assert.equal(seen.ground, 0);
  point.x = 999;                                                           // the event's point object changing later does not matter
  const press = map.unproject({ x: 120, y: 80 });
  assert.deepEqual(press.toArray(), [10.12, 60.08]);                       // a press reads it: the exact point, asked for once
  assert.deepEqual(moves[0].toArray(), [10.3, 60.2]);
  assert.equal(seen.ground, 2);
});

test("one scroll asks for the ground once while the pointer stays put, again when it moves or another gesture comes", () => {
  const { map, seen, fire } = fakeMap();
  askGroundOnlyWhenNeeded(map);
  const tr = map.scrollZoom._tr;
  for (let i = 0; i < 30; i++) tr.unproject({ x: 500, y: 400 + (i % 2) });  // thirty wheel steps, the pointer still
  assert.equal(seen.scroll, 1);
  tr.unproject({ x: 540, y: 400 });                                         // the pointer has moved
  assert.equal(seen.scroll, 2);
  fire("mousedown");                                                        // a drag may move the map under the pointer
  tr.unproject({ x: 540, y: 400 });
  assert.equal(seen.scroll, 3);
});
