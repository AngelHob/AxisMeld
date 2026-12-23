# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Factory keyconfig, including all otherwise hidden fallback maps."""
import copy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/modules"))
sys.path.insert(0, str(ROOT / "tools/utils"))
import axismeld_input_audit as audit
from axismeld import keymap
from axismeld.commands import baseline_bindings


class FactoryKeyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = audit.load_base()
        cls.original = copy.deepcopy(cls.base)
        cls.raw = keymap.generate_keymaps(cls.base, baseline_bindings())
        cls.data = keymap.preset_keymaps(cls.base, baseline_bindings())
        cls.rows = {n: d["items"] for n, args, d in cls.data if not args.get("modal")}

    def matches(self, name, key, **mods):
        return [(op, dict((data or {}).get("properties", [])))
                for op, event, data in self.rows[name] if event["type"] == key and
                (data or {}).get("active", True) and
                all(bool(event.get(m)) == bool(mods.get(m)) for m in ("ctrl", "alt", "shift", "oskey"))]

    def test_no_fallback_in_any_map(self):
        self.assertEqual(self.original, self.base)
        self.assertEqual([r[:2] for r in self.raw], [r[:2] for r in self.data])
        for source, strict in zip(self.raw, self.data, strict=True):
            if strict[1].get("modal"):
                self.assertEqual(source, strict)
            for op, event, data in strict[2]["items"]:
                if strict[1].get("modal"):
                    continue
                self.assertNotEqual(event.get("key_modifier"), "D", strict[0])
                self.assertNotIn((event["type"], op), {("D", "wm.tool_set_by_id"),
                                                       ("D", "anim.driver_button_add"),
                                                       ("K", "wm.tool_set_by_id"),
                                                       ("SPACE", "screen.animation_play")}, strict[0])

    def test_pivot_and_virtual_time(self):
        for scope in ("Object Mode", "Mesh"):
            pivot = 'pivot' if scope == 'Object Mode' else 'component_pivot'
            self.assertEqual(self.matches(scope, 'D'), [('view3d.axismeld_' + pivot, {})])
            self.assertEqual(self.matches(scope, 'K'), [('anim.axismeld_virtual_time', {})])
            for key in "QWER":
                self.assertEqual([op for op, _ in self.matches(scope, key)], ['wm.axismeld_command'])
        self.assertFalse(self.matches("Object Non-modal", "ACCENT_GRAVE")[1:])
        self.assertFalse(self.matches("3D View", "F1") and
                         self.matches("3D View", "F1")[0][0] == "view3d.view_axis")

    def test_cross_editor_bindings(self):
        self.assertEqual(self.matches("Outliner", "F"), [("outliner.show_active", {"axismeld_reveal": True})])
        self.assertEqual(self.matches("Outliner", "RET")[0][0], "outliner.item_rename")
        self.assertFalse(self.matches("Outliner", "D", ctrl=True))
        self.assertEqual(self.matches("Graph Editor", "D"), [("graph.handle_type", {"type": "AUTO"})])
        self.assertIn(("ed.redo", {}), self.matches("Screen", "Y", ctrl=True))
        self.assertFalse(self.matches("Screen", "Z", ctrl=True, shift=True))
        self.assertTrue(self.matches("Window", "S", ctrl=True))
        self.assertFalse(self.matches("3D View", "COMMA")[1:])
        self.assertEqual(self.matches("UV Editor", "R")[0][1]["name"], "builtin.scale")
        self.assertIn("text.paste", [x[0] for x in self.matches("Text", "V", ctrl=True)])
        self.assertFalse(any(op == 'text.run_script' for op, _, _ in self.rows["Text"]))

    def test_new_keymaps_and_modifiers_do_not_leak(self):
        extra = ("Future Tool", {"space_type": "EMPTY", "region_type": "WINDOW"},
                 {"items": [("wm.save_mainfile", {"type": "S", "value": "PRESS", "ctrl": True}, None)]})
        base = copy.deepcopy(self.base) + [extra]
        screen = next(d["items"] for n, a, d in base if n == "Screen")
        screen.append(("ed.undo", {"type": "Z", "any": True, "value": "RELEASE"}, None))
        result = {n: d["items"] for n, a, d in keymap.preset_keymaps(base, baseline_bindings())}
        self.assertEqual(result["Future Tool"], [])
        self.assertNotIn(screen[-1], result["Screen"])

    def test_custom_profile_unbound_and_rebound(self):
        bindings = baseline_bindings()
        bindings["transform.edit_pivot"] = None
        bindings["view.focus_selected"] = dict(bindings["view.focus_selected"], type='F13')
        result = {n: d["items"] for n, a, d in keymap.preset_keymaps(self.base, bindings)}
        self.assertFalse(any(e["type"] == "D" and not (e.get("ctrl") or e.get("alt") or e.get("shift"))
                             for op, e, p in result["Mesh"]))
        self.assertEqual([e["type"] for op, e, p in result["3D View"]
                          if dict((p or {}).get("properties", [])).get("command") == "view.focus_selected"],
                         ["F13"])

    def test_direct_maya_chords(self):
        def command(key, **mods):
            return [args["command"] for op, args in self.matches("Object Mode", key, **mods)
                    if op == "wm.axismeld_command"]
        self.assertEqual(command("D", ctrl=True, shift=True), ["edit.duplicate_special"])
        self.assertEqual(command("X", alt=True), ["view.walk"])
        for side, direction in (("LEFT", "previous"), ("RIGHT", "next")):
            self.assertEqual(command(side + "_BRACKET", shift=True), ["panel." + direction + "_arrangement"])
            for area in ("3D View", "Dopesheet"):
                self.assertEqual(self.matches(area, side + "_ARROW", ctrl=True),
                                 [("anim.axismeld_" + direction + "_camera_cut", {})])
            self.assertEqual(self.matches("Image", side + "_ARROW", ctrl=True),
                             [("render.axismeld_" + direction + "_render_slot", {})])
        for scope, prefix in (("Graph Editor", "graph"), ("Dopesheet", "action")):
            self.assertEqual(self.matches(scope, "T")[0][0], prefix + ".view_frame")
            self.assertEqual(self.matches(scope, "G"), [("anim.scene_range_frame", {})])
            for key, suffix in (("H", "enable"), ("J", "disable")):
                self.assertEqual(self.matches(scope, key),
                                 [("anim.channels_setting_" + suffix, {"type": "PROTECT"})])
        for key, normalized in (("THREE", True), ("ONE", False)):
            self.assertEqual(self.matches("Graph Editor", key), [
                ("wm.context_set_boolean", {"data_path": "space_data.use_normalization", "value": normalized})])
        self.assertFalse(self.matches("Graph Editor", "TWO"))
        for key, path in (("B", "size"), ("M", "strength")):
            (op, props), = self.matches("Sculpt", key)
            self.assertEqual(op, "wm.radial_control")
            self.assertTrue(props["axismeld_hold"] and props["release_confirm"])
            self.assertEqual(props["data_path_primary"], "tool_settings.sculpt.brush." + path)
        self.assertEqual(command("ACCENT_GRAVE", alt=True), ["surface.subdiv_copy"])
        self.assertEqual(command("ACCENT_GRAVE", alt=True, shift=True), ["surface.subdiv_copy.options"])

    def test_alternative_delete_and_home(self):
        self.assertEqual(self.matches("Mesh", "BACK_SPACE", ctrl=True), self.matches("Mesh", "DEL", ctrl=True))
        self.assertEqual(self.matches("Window", "HOME", alt=True), [("wm.splash", {})])

    def test_hide_and_select_are_contextual(self):
        for scope in ("Mesh", "Curve"):
            self.assertFalse(self.matches(scope, 'H', shift=True))
            self.assertEqual(self.matches(scope, 'H', alt=True), [(scope.lower() + '.hide', {'unselected': True})])
        for scope in ("Graph Editor", "Outliner", "Node Editor", "Dopesheet"):
            self.assertFalse(self.matches(scope, 'A', ctrl=True))
            self.assertFalse(self.matches(scope, 'I', ctrl=True))
            for key, mods, action in (("A", {"ctrl": True, "shift": True}, "SELECT"),
                                      ("D", {"alt": True}, "DESELECT"),
                                      ("I", {"ctrl": True, "shift": True}, "INVERT")):
                (op, props), = self.matches(scope, key, **mods)
                self.assertTrue(op.endswith('.select_all'))
                self.assertEqual(props, {'action': action})


if __name__ == "__main__":
    unittest.main()
