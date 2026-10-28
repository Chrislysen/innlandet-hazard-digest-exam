import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hazard import draft, fetch, normalize  # noqa: E402


class CompactPayloadTests(unittest.TestCase):
    """Section 5 of the second review: send each distinct official text once; every item must get back its own
    texts exactly, in order, and no other item's."""

    def windows(self):
        for d in ("2023-08-07", "2020-06-18", "2025-10-03"):
            yield d, normalize.normalize(fetch.load_dir(ROOT / "data" / "cases" / "real" / d))[0]

    def test_round_trip_is_exact_for_every_item(self):
        for d, items in self.windows():
            back = draft.expand_payload(json.loads(draft._dump(draft.model_payload(items))))
            self.assertEqual(back, [i.to_model_dict() for i in items], d)

    def test_large_window_shrinks_and_small_one_is_never_larger(self):
        sizes = {}
        for d, items in self.windows():
            plain = len(draft._dump([i.to_model_dict() for i in items]))
            sizes[d] = (plain, len(draft._dump(draft.model_payload(items))))
            self.assertLessEqual(sizes[d][1], sizes[d][0], d)
        self.assertLess(sizes["2023-08-07"][1], sizes["2023-08-07"][0] / 4)  # storm Hans repeats its texts a lot

    def test_hazards_and_order_are_kept(self):
        items = [normalize.Item("1-flood", "1", "A", "flood", 2, [], ["x", "y"]),
                 normalize.Item("1-landslide", "1", "A", "landslide", 2, [], ["y", "x"]),
                 normalize.Item("2-flood", "2", "B", "flood", 2, [], ["x", "y"])]
        p = draft.model_payload(items)
        if isinstance(p, dict):
            self.assertEqual([i["text_refs"] for i in p["items"]], [["T1", "T2"], ["T2", "T1"], ["T1", "T2"]])
        self.assertEqual([d["hazard"] for d in draft.expand_payload(p)], ["flood", "landslide", "flood"])


if __name__ == "__main__":
    unittest.main()
