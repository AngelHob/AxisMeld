# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check both sides of the RMB snapshot contract without Blender."""

from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))

from axismeld import cad_hotbox, control_hotbox, hotbox_catalog


class CADHotboxCatalog(unittest.TestCase):
    def test_native_contract(self):
        table = (ROOT / 'source/blender/axismeld/AXM_context_modeling.hh').read_text('utf8')
        native = re.findall(r'\{"(context\.control_\w+\.cad_\w+)", "([NESW]*)", "(control\.cad_\w+)"\}', table)
        self.assertEqual(len(native), len(cad_hotbox.ROWS))
        for key, (direction, label, translated) in cad_hotbox.ROWS.items():
            with self.subTest(key=key):
                parent = control_hotbox.ROOT if direction else control_hotbox.LIST
                command = 'control.' + key
                identifier = parent + '.' + key
                self.assertIn((identifier, direction, command), native)
                self.assertIn(command, control_hotbox.COMMANDS)
                self.assertTrue(translated)
                row = hotbox_catalog._node(identifier, 'command', label, command=command,
                                           direction=direction or None)
                self.assertTrue(control_hotbox.valid_slot(row, parent, 3))
                self.assertFalse(control_hotbox.valid_slot(row, 'context.components', 3))
                self.assertFalse(control_hotbox.valid_slot(row, parent, 2))
                self.assertFalse(control_hotbox.valid_slot(dict(row, command='control.cv'), parent, 3))
                self.assertFalse(control_hotbox.valid_slot(dict(row, direction='?'), parent, 3))

    def test_distinct_icons(self):
        source = ROOT / 'source/blender/editors/space_view3d/view3d_axismeld_hotbox_icons.cc'
        pairs = re.findall(r'\{"control\.(cad_\w+)", ICON_(\w+)\}', source.read_text('utf8'))
        self.assertEqual({key for key, _ in pairs}, set(cad_hotbox.ROWS))
        icons = {icon for _, icon in pairs}
        self.assertEqual(len(icons), len(pairs))
        self.assertFalse(icons & {'NONE', 'TOOL_SETTINGS'})
        available = (ROOT / 'source/blender/editors/include/UI_icons.hh').read_text('utf8')
        for icon in icons:
            self.assertIn('(' + icon + ')', available)


if __name__ == '__main__':
    unittest.main()
