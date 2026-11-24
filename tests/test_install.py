"""Home-screen install files: the manifest, the icons it names, and that both servers serve them with the right types."""
import functools
import http.client
import http.server
import json
import struct
import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from hazard import app  # noqa: E402
import kiosk  # noqa: E402

APP = ROOT / "app"
MANIFEST = APP / "manifest.webmanifest"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def png_size(path: Path) -> tuple[int, int]:
    head = path.read_bytes()[:24]
    assert head[:8] == PNG_SIGNATURE and head[12:16] == b"IHDR", f"{path} is not a PNG"
    return struct.unpack(">II", head[16:24])


class ManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = json.loads(MANIFEST.read_text("utf-8"))

    def test_names_and_display(self):
        m = self.m
        self.assertEqual(m["name"], "Farevarsel Innlandet")
        self.assertEqual(m["short_name"], "Farevarsel")
        self.assertEqual(m["display"], "standalone")
        self.assertEqual(m["lang"], "nb")

    def test_start_url_and_scope_are_relative(self):
        for key in ("start_url", "scope"):
            v = self.m[key]
            self.assertEqual(v, "./", key)
            self.assertFalse(v.startswith("/") or "://" in v, key)

    def test_colours_are_the_headers(self):
        css = (APP / "style.css").read_text("utf-8")
        ink = css.split("--ink:")[1].split(";")[0].strip()
        self.assertEqual(self.m["background_color"].lower(), ink.lower())
        self.assertEqual(self.m["theme_color"].lower(), ink.lower())
        self.assertIn(f'name="theme-color" content="{ink}"', (APP / "index.html").read_text("utf-8"))

    def test_description_says_what_it_is(self):
        d = self.m["description"].lower()
        self.assertIn("studentprototype", d)
        self.assertIn("ikke en offisiell", d)

    def test_every_icon_exists_with_the_stated_size(self):
        icons = self.m["icons"]
        self.assertEqual({i["src"] for i in icons},
                         {"icons/icon-192.png", "icons/icon-512.png", "icons/icon-maskable-512.png"})
        for i in icons:
            self.assertFalse(i["src"].startswith("/"), i["src"])
            w, h = i["sizes"].split("x")
            self.assertEqual(png_size(APP / i["src"]), (int(w), int(h)), i["src"])
            self.assertEqual(i["type"], "image/png")
        self.assertEqual(sorted(i.get("purpose", "any") for i in icons), ["any", "any", "maskable"])

    def test_the_page_links_the_manifest_and_icon(self):
        html = (APP / "index.html").read_text("utf-8")
        self.assertIn('<link rel="manifest" href="manifest.webmanifest">', html)
        self.assertIn('rel="apple-touch-icon" href="icons/', html)
        self.assertIn('name="apple-mobile-web-app-capable"', html)
        href = html.split('rel="apple-touch-icon" href="')[1].split('"')[0]
        self.assertTrue((APP / href).is_file())

    def test_maskable_icon_is_opaque_and_the_mark_stays_in_the_safe_circle(self):
        try:  # Pillow draws the icons (scripts/make_icons.py) and reads them back here; it is not needed to run the project
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is not installed")
        img = Image.open(APP / "icons" / "icon-maskable-512.png").convert("RGBA")
        self.assertEqual(img.getchannel("A").getextrema(), (255, 255))
        dark = [(x, y) for y in range(0, 512, 2) for x in range(0, 512, 2) if img.getpixel((x, y))[0] < 0x20]
        self.assertTrue(dark)
        self.assertTrue(all((x - 256) ** 2 + (y - 256) ** 2 <= (0.4 * 512) ** 2 for x, y in dark))


class QuietKiosk(kiosk.Handler):
    def log_message(self, fmt, *args):
        pass


class QuietApp(app.AppHandler):
    def log_message(self, fmt, *args):
        pass


def start(handler):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def stop(srv):
    srv.shutdown()
    srv.server_close()


def get(port, path):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        c.request("GET", path)
        r = c.getresponse()
        return r.status, dict((k.lower(), v) for k, v in r.getheaders()), r.read()
    finally:
        c.close()


class ServedMixin:
    PREFIX = ""

    def check(self):
        for rel, ctype in (("manifest.webmanifest", "application/manifest+json"),
                           ("sw.js", "text/javascript"),
                           ("js/install.js", "text/javascript"),
                           ("icons/icon-192.png", "image/png"),
                           ("icons/icon-512.png", "image/png"),
                           ("icons/icon-maskable-512.png", "image/png")):
            status, headers, body = get(self.port, f"{self.PREFIX}/{rel}")
            self.assertEqual(status, 200, rel)
            self.assertEqual(headers["content-type"].split(";")[0], ctype, rel)
            self.assertEqual(body, (APP / rel).read_bytes(), rel)

    def check_page_still_served(self):
        status, headers, body = get(self.port, f"{self.PREFIX}/")
        self.assertEqual(status, 200)
        self.assertIn(b'rel="manifest"', body)


class AppServerTests(ServedMixin, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv, cls.port = start(functools.partial(QuietApp, directory=str(app.APP_DIR)))

    @classmethod
    def tearDownClass(cls):
        stop(cls.srv)

    def test_install_files_are_served_with_the_right_types(self):
        self.check()
        self.check_page_still_served()


class KioskServerTests(ServedMixin, unittest.TestCase):
    PREFIX = "/app"

    @classmethod
    def setUpClass(cls):
        cls.srv, cls.port = start(QuietKiosk)

    @classmethod
    def tearDownClass(cls):
        stop(cls.srv)

    def test_install_files_are_served_with_the_right_types(self):
        self.check()
        self.check_page_still_served()

    def test_the_manifest_type_is_in_the_content_type_table(self):
        self.assertEqual(kiosk.MIME[".webmanifest"], "application/manifest+json")

    def test_the_worker_is_not_reachable_outside_the_app_prefix(self):
        self.assertEqual(get(self.port, "/sw.js")[0], 404)


if __name__ == "__main__":
    unittest.main()
