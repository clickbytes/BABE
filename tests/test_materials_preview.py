import json
import re
import unittest

from atlas.materials_preview import OUTPUT, render_preview


class MaterialsPreviewTest(unittest.TestCase):
    def test_tracked_page_is_generated_and_has_only_constructed_geometries(self):
        page = render_preview()
        self.assertEqual(OUTPUT.read_text(encoding="utf-8"), page)
        match = re.search(r'<script\b(?=[^>]*\bid="materials-data")[^>]*>(.*?)</script>', page, re.S)
        self.assertIsNotNone(match)
        data = json.loads(match[1])
        self.assertEqual(data["schema"], "babe-cri3-preview/1")
        self.assertEqual({row["id"] for row in data["references"]},
                         {"S-0024", "S-0025", "S-0026", "S-0028"})
        for ref in data["references"]:
            self.assertTrue(ref["url"].startswith("https://doi.org/"))
            self.assertTrue(ref["scope"])
        variants = data["geometry"]["anchors"]
        self.assertEqual({row["id"] for row in variants}, {"AB", "ABprime"})
        for variant in variants:
            self.assertEqual(len(variant["atoms"]), 16)
        serial = json.dumps(data)
        for field in ("babe_sign", "energy", "energies", "preference", "sensitivity", "anchor_context"):
            self.assertNotIn(f'"{field}":', serial)
        for label in ("parallel", "antiparallel"):
            self.assertNotIn(f'"{label}"', serial)
        self.assertNotRegex(page, r"<script[^>]+src=")
