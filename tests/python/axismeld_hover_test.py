# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline hover tests. Set AXISMELD_HOVER_OUTPUT to also inspect an isolated screenshot run."""
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/modules/axismeld"))
import preselection as p
sys.path.pop(0)


class Hover(unittest.TestCase):
    def setUp(self):
        self.view = NS(type="VIEW_3D", axismeld_preselection=True, axismeld_preselection_closest=True,
                       axismeld_preselection_backfaces=True, overlay=NS(show_overlays=True),
                       shading=NS(type="SOLID", show_xray=False, show_xray_wireframe=False))
        self.ctx = NS(space_data=self.view, area=NS(tag_redraw=Mock()), mode="OBJECT",
                      region=NS(type="WINDOW"), tool_settings=NS(mesh_select_mode=(True, False, False)))

    def test_object_toggle(self):
        for checked in (False, True):
            self.assertEqual(p.run(self.ctx, p.TOGGLE), {"FINISHED"})
            self.assertEqual(p.state(self.ctx, p.TOGGLE), ("checkbox", checked))
        for command in (p.CLOSEST, p.BACKFACES):
            self.assertEqual(p.run(self.ctx, command), {"CANCELLED"})
        self.assertEqual(self.ctx.area.tag_redraw.call_count, 2)

    def test_context(self):
        for mode, region in (("POSE", "WINDOW"), ("OBJECT", "HEADER"), ("EDIT_MESH", "UI")):
            self.ctx.mode, self.ctx.region.type = mode, region
            self.assertEqual(p.run(self.ctx, p.TOGGLE), {"CANCELLED"})
        self.ctx.area.tag_redraw.assert_not_called()

    def test_edit_off_is_always_possible(self):
        self.ctx.mode = "EDIT_MESH"
        self.view.shading.show_xray = True
        self.assertEqual(p.run(self.ctx, p.TOGGLE), {"FINISHED"})
        self.assertEqual(p.run(self.ctx, p.TOGGLE), {"CANCELLED"})
        self.view.shading.show_xray = False
        self.view.overlay.show_overlays = False
        self.assertEqual(p.run(self.ctx, p.TOGGLE), {"CANCELLED"})
        self.view.overlay.show_overlays = True
        self.ctx.tool_settings.mesh_select_mode = (False,) * 3
        self.assertEqual(p.run(self.ctx, p.TOGGLE), {"CANCELLED"})
        self.ctx.tool_settings.mesh_select_mode = (False, True, False)
        for command in p.COMMANDS:
            self.assertEqual(p.run(self.ctx, command), {"FINISHED"})

    @unittest.skipUnless(os.getenv("AXISMELD_HOVER_OUTPUT"), "requires isolated screenshot run")
    def test_pixels(self):
        from PIL import Image
        root = Path(os.environ["AXISMELD_HOVER_OUTPUT"])
        data = json.loads((root / "hover.json").read_text(encoding="utf8"))
        lo, hi = data.pop("bounds")

        def blue(name):
            with Image.open(root / (name + ".png")) as shot:
                box = lo["x"] - 8, shot.height - hi["y"] - 8, hi["x"] + 8, shot.height - lo["y"] + 8
                rgb = shot.crop(box).convert("RGB")
                raw = rgb.get_flattened_data() if hasattr(rgb, "get_flattened_data") else rgb.getdata()
                return {i for i, (r, g, b) in enumerate(raw)
                        if b >= 135 and b > r + 65 and b > g + 25}

        pixels = {name: blue(name) for name in data}
        counts = {name: len(mask - pixels["empty"]) for name, mask in pixels.items()}
        print("HOVER_BLUE", counts, flush=True)
        print("HOVER_CURSOR", {name: item["cursor"] for name, item in data.items()}, flush=True)
        if "grid_object" in data:
            self.assertGreaterEqual(counts["grid_object"], 20)
            self.assertEqual(counts["grid_leave"], 0)
        for name in ("object_leave", "selected", "xray", "disabled", "restricted", "hidden", "hidden_move",
                     "vert_leave", "edge_leave", "face_leave", "style_leave"):
            with self.subTest(cleared=name):
                self.assertEqual(counts[name], 0)
        for name, minimum in (("object", 20), ("unblocked", 20), ("vert", 2), ("edge", 10),
                              ("face", 10), ("move_edge", 10), ("style_edge", 10)):
            with self.subTest(visible=name):
                self.assertGreaterEqual(counts[name], minimum)
                self.assertNotEqual(data[name]["cursor"], "cross")


if __name__ == "__main__":
    unittest.main()
