// Loading the exported feed. One generation at a time: feed/current.json names it; everything else is read from that
// generation's folder, so a scenario file and the index can never come from two different exports.
import { getJSON, HttpError } from "./util.js";

const GEN_BASE = /^gen\/[A-Za-z0-9._-]+\/$/;

// -> { generation, exported, base, index }   (generation null for the older single-folder layout)
export async function loadIndex() {
  let pointer = null;
  try {
    pointer = await getJSON("feed/current.json");
  } catch (e) {
    if (!(e instanceof HttpError && e.status === 404)) throw e;  // only a missing pointer means "older layout"
  }
  if (pointer) {
    if (!pointer || typeof pointer.base !== "string" || !GEN_BASE.test(pointer.base)) {
      throw new Error("feed/current.json does not name a valid generation folder");
    }
    const base = "feed/" + pointer.base;
    const index = await getJSON(base + "index.json");  // no fallback: mixing generations is worse than failing
    return { generation: pointer.generation || null, exported: pointer.exported || index.exported || null, base, index };
  }
  const index = await getJSON("feed/index.json");
  return { generation: null, exported: index.exported || null, base: "feed/", index };
}

// Scenario loads can overlap when someone clicks quickly. Only the most recent request may commit its result.
// `elsewhere`: situations that are not exported files, as slug -> address (today's warnings come from the server's own lookup)
export function scenarioLoader(base, elsewhere = {}) {
  let seq = 0, ctrl = null;
  return async function load(slug, onCommit, onError) {
    const id = ++seq;
    if (ctrl) ctrl.abort();
    ctrl = new AbortController();
    try {
      const feed = await getJSON(elsewhere[slug] || `${base}${encodeURIComponent(slug)}.json`, ctrl.signal);
      if (id !== seq) return false;
      onCommit(slug, feed);
      return true;
    } catch (e) {
      if (id !== seq || e.name === "AbortError") return false;
      onError(slug, e);
      return false;
    }
  };
}
