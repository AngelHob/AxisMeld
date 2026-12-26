# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline differential checks for #93. No Blender imports or preference reads."""
import ast
from pathlib import Path
import runpy
from types import SimpleNamespace as NS
import unittest

ROOT = Path(__file__).resolve().parents[2]
audit = runpy.run_path(str(ROOT / 'tools/utils/axismeld_input_audit.py'))
keys = audit['keymap']
registry = runpy.run_path(str(ROOT / 'tools/utils/axismeld_phase_review.py'))


class Changes(unittest.TestCase):
    def test_busy(self):
        source = ROOT / 'scripts/modules/axismeld/uv_editor/geometry.py'
        module = ast.parse(source.read_text('utf8'))
        module.body = [n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == 'mesh_busy']
        scope = {}
        exec(compile(module, str(source), 'exec'), scope)
        busy = scope['mesh_busy']
        owner = NS(bl_idname='UV_OT_axismeld_uv_surface', as_pointer=lambda: 7)
        first, other = NS(modal_operators=[owner]), NS(modal_operators=[])
        ctx = NS(window_manager=NS(windows=[first, other]))
        self.assertTrue(busy(ctx))
        self.assertFalse(busy(ctx, surface_owner=owner))
        for kind in (owner.bl_idname, 'MESH_OT_bevel', 'UV_OT_unwrap', 'TRANSFORM_OT_translate'):
            other.modal_operators = [NS(bl_idname=kind, as_pointer=lambda: 99)]
            self.assertTrue(busy(ctx, surface_owner=owner))
        other.modal_operators = [NS(bl_idname='TRANSFORM_OT_translate', as_pointer=lambda: 7)]
        self.assertTrue(busy(ctx, surface_owner=owner))

    def test_factory_delta(self):
        from _axismeld_input_audit_api import maya_shortcuts
        from unittest.mock import patch
        base, bindings = audit['load_base'](), audit['baseline_bindings']()
        with patch.object(maya_shortcuts, '_additional_keys', return_value=()):
            original = keys.preset_keymaps(base, bindings)
        changed = keys.preset_keymaps(base, bindings)
        added = {}
        for (s, meta, old), (name, props, new) in zip(original, changed, strict=True):
            self.assertEqual((s, meta), (name, props))
            n = len(old['items'])
            self.assertEqual(old['items'], new['items'][:n])
            if extra := new['items'][n:]:
                added[s] = len(extra)
                for op, event, data in extra:
                    self.assertEqual(event['value'], 'PRESS')
                    self.assertNotIn('any', event)
                    self.assertFalse(any(keys.overlaps(e, event) for _, e, _ in old['items']))
        self.assertEqual(added, {'Mesh': 3, 'Object Mode': 2, 'Graph Editor': 6, 'Sculpt': 9})
        self.assertEqual(audit['load_base'](), base)
        # An explicit AxisMeld remap keeps ownership.
        event = dict(ctrl=True, type='F12', value='PRESS')
        own = ('wm.axismeld_command', event, {'properties': [('command', 'tool.select')]})
        entries = maya_shortcuts.filter_factory_maps([('Mesh', {}, {'items': [own]})])[0][2]['items']
        self.assertEqual([row for row in entries if keys.overlaps(row[1], event)], [own])

    def test_modal_drift(self):
        import copy
        base = audit['load_base']()
        changed = copy.deepcopy(base)
        item = next(c['items'][0] for _, m, c in changed if m.get('modal'))
        item[1]['value'] = 'ANY' if item[1]['value'] != 'ANY' else 'PRESS'
        with self.assertRaises(AssertionError):
            list(registry['modal_rows'](base, changed, str, str))


if __name__ == '__main__':
    unittest.main()
