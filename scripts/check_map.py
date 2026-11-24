"""Scripted check of the map side of "Stand here" in a real browser, with nothing but this computer.

  python scripts/check_map.py [--chrome PATH] [--keep]      # writes logs/map_check.md; exit 1 if a check fails, 2 if no browser

What it does: serves app/ and a small synthetic feed from a local port, opens the page in headless Chrome twice (a desktop
window and a phone-sized one) with #selftest=1, and reads the result app/js/selftest.js writes into the page. Every address
outside this computer is made unreachable for the browser, so the run needs no network, asks nothing of NVE, Kartverket or
the tile services, and at the same time shows that the mode keeps working when all of them are down: no base map, no
terrain, no building tiles. Buildings are therefore stand-ins placed by the check.

What it does not do: judge how the map looks, measure smoothness, exercise the animated camera moves (they run without
animation here, as for a person who has asked for reduced motion), or stand in for a test on a real phone.
"""
import argparse
import functools
import html
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
LOG = ROOT / "logs" / "map_check.md"
SIZES = [("desktop", 1280, 800), ("phone", 390, 844)]
CHROMES = [os.environ.get("CHROME"), r"C:\Program Files\Google\Chrome\Application\chrome.exe",
           r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe", "google-chrome", "google-chrome-stable", "chromium",
           "chromium-browser", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]


def find_chrome(given=None):
    for c in [given, *CHROMES]:
        if not c:
            continue
        if os.path.isfile(c):
            return c
        w = shutil.which(c)
        if w:
            return w
    return None


def test_feed(folder: Path):
    """A synthetic feed, enough for the mode to have warnings, colours and neighbours. Not NVE data."""
    days = ["2026-10-28", "2026-10-29", "2026-10-30"]
    colour = {2: ("gult", "yellow"), 3: ("oransje", "orange"), 4: ("rødt", "red")}

    def warning(mid, name, hazard, levels):
        return {"id": f"{mid}-{hazard}", "municipality_id": mid, "municipality": name, "hazard": hazard, "max_level": max(levels),
                "days": [{"date": d, "level": lv, "nb": colour[lv][0], "en": colour[lv][1]} for d, lv in zip(days, levels)],
                "text_nb": f"{name}: syntetisk testtekst.", "text_en": f"{name}: synthetic test text.", "unofficial_en": "(Synthetic.)",
                "withheld": False, "evidence": None, "attribution": "Synthetic test data",
                "official": [{"dates": days, "main": "Syntetisk", "warning": "Syntetisk situasjon.", "advice": "Syntetisk råd.",
                              "consequence": "Syntetisk konsekvens.", "level_meaning": "Syntetisk nivå."}]}
    feed = {"run": "map-check", "started": "2026-10-28T06:00:00", "source": "synthetic", "mode": "fixture", "outcome": "digest",
            "label": "SYNTHETIC TEST DATA for the map check. Not real warnings.", "status": "approved", "approved_at": "2026-10-28T06:05:00",
            "backend": "template", "replay": True, "covered_days": days, "source_url": "https://www.varsom.no/flom-og-jordskred/",
            "official_labels": {"main": "Warning", "warning": "Situation", "advice": "Advice", "consequence": "Consequences", "level_meaning": "Level meaning"},
            "review_note": "Synthetic.", "withheld_text": "Withheld.",
            "warnings": [warning("3403", "Hamar", "flood", [3, 3, 3]), warning("3411", "Ringsaker", "flood", [2, 3, 2]),
                         warning("3413", "Stange", "flood", [2, 2, 2]), warning("3405", "Lillehammer", "flood", [2, 2, 2]),
                         warning("3437", "Sel", "flood", [3, 3, 2]), warning("3436", "Nord-Fron", "flood", [2, 2, 2]),
                         warning("3438", "Sør-Fron", "landslide", [2, 2, 2])]}
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "index.json").write_text(json.dumps({"exported": "2026-10-28T06:05:00", "scenarios": [
        {"slug": "check", "title": "Map check (synthetic)", "note": "", "status": "approved"}]}), encoding="utf-8")
    (folder / "check.json").write_text(json.dumps(feed, ensure_ascii=False), encoding="utf-8")


class Handler(http.server.SimpleHTTPRequestHandler):
    """app/ as it is, with feed/ taken from the temporary folder."""
    feed_dir: Path = None

    def translate_path(self, path):
        clean = path.split("?", 1)[0].split("#", 1)[0]
        if clean.startswith("/feed/"):
            return str(self.feed_dir / clean[len("/feed/"):])
        return super().translate_path(path)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *a):
        pass


def run_size(chrome, port, name, width, height, profile, timeout=900):  # software rendering on a small machine is slow
    url = f"http://127.0.0.1:{port}/#s=check&lang=nb&selftest=1"
    cmd = [chrome, "--headless=new", f"--user-data-dir={profile}", "--no-first-run", "--disable-extensions", "--hide-scrollbars",
           "--no-sandbox", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", f"--window-size={width},{height}",
           # Camera moves are made without animation (the app's reduced-motion path). A headless browser does not deliver
           # frames at a steady rate, so an animated move can stand still for seconds and the check would test the browser.
           "--force-prefers-reduced-motion",
           # nothing outside this computer can be reached: the check is offline and the map's sources all fail
           "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1", "--virtual-time-budget=180000", "--dump-dom", url]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"name": name, "error": f"the browser did not finish within {timeout} s"}
    m = re.search(r'<pre id="selftest-result"[^>]*>(.*?)</pre>', r.stdout, re.S)
    if not m:
        state = re.search(r'data-selftest="(\w+)"', r.stdout)
        return {"name": name, "error": "no result in the page" + (f" (state {state.group(1)})" if state else "") + f"; browser exit {r.returncode}",
                "stderr": r.stderr[-600:]}
    out = json.loads(html.unescape(m.group(1)))
    out["name"] = name
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--chrome")
    p.add_argument("--keep", action="store_true", help="do not write logs/map_check.md")
    args = p.parse_args(argv)
    chrome = find_chrome(args.chrome)
    if not chrome:
        print("no Chrome or Chromium found (set CHROME or pass --chrome); nothing was checked")
        return 2
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        test_feed(td / "feed")
        Handler.feed_dir = td / "feed"
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(APP)))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            results = [run_size(chrome, srv.server_address[1], n, w, h, td / f"profile-{n}") for n, w, h in SIZES]
        finally:
            srv.shutdown()
    version = subprocess.run([chrome, "--version"], capture_output=True, text=True).stdout.strip() or "version not reported"
    lines = ["# Scripted check of the map in \"Stand here\"", "",
             f"Written by `scripts/check_map.py` on {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')} UTC. Browser: {version}, headless, software rendering.",
             "The page was served from this computer with a synthetic feed, and every address outside it was unreachable: no base map,",
             "no terrain, no building tiles, nothing asked of NVE. The checks are in `app/js/selftest.js`. They read what the map holds",
             "(layers, paint values, the camera, the pin, what is left after leaving); they do not judge how it looks.", ""]
    ok_all = True
    for r in results:
        if "error" in r:
            ok_all = False
            lines += [f"## {r['name']}", "", f"**Did not run:** {r['error']}", ""]
            print(f"{r['name']}: did not run: {r['error']}\n{r.get('stderr', '')}")
            continue
        good = sum(c["ok"] for c in r["checks"])
        ok_all = ok_all and good == len(r["checks"])
        print(f"{r['name']} ({r['width']}x{r['height']}): {good} of {len(r['checks'])} checks passed")
        lines += [f"## {r['name']} ({r['width']} x {r['height']})", "",
                  f"**{good} of {len(r['checks'])} checks passed.** Map problems the page reported, as expected with every outside address unreachable: "
                  f"{', '.join(r['issues']) or 'none'}.", "", "| Check | Result | Read back |", "|---|---|---|"]
        for c in r["checks"]:
            detail = c["detail"].replace("|", "/").replace("\n", " ")[:160]
            lines.append(f"| {c['name']} | {'ok' if c['ok'] else '**FAILED**'} | {detail} |")
            if not c["ok"]:
                print(f"   FAILED: {c['name']}: {c['detail'][:300]}")
        lines.append("")
    if not args.keep:
        LOG.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"wrote {LOG}")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
