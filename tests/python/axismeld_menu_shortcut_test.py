# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Menu-set profile overrides versus earlier 3D View mode handlers."""
import copy
import json
from pathlib import Path
import runpy
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
audit = runpy.run_path(str(ROOT / 'tools/utils/axismeld_input_audit.py'))
from _axismeld_input_audit_api.keymap import generate_keymaps, validate_global_bindings
from _axismeld_input_audit_api.profiles import load_profiles, resolve_profiles

CMD = 'view.menu_set_rigging'


def layer(key, **modifiers):
    return {'schema_version': 1, 'bindings': {CMD: {'type': key, **modifiers} if key else None}}


def resolve(base, document):
    return resolve_profiles([('session', document)], validate=lambda b: validate_global_bindings(base, b))


class MenuShortcut(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = audit['load_base']()

    def test_real_delete_rejects_only_conflicting_layer(self):
        original = copy.deepcopy(self.base)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            for name, doc in [('studio', layer('F13')), ('user', layer('BACK_SPACE'))]:
                (path / (name + '.json')).write_text(json.dumps(doc), encoding='utf8')
            before = {file: file.read_bytes() for file in path.iterdir()}
            result = load_profiles(path, validate=lambda b: validate_global_bindings(self.base, b))
            self.assertEqual(before, {file: file.read_bytes() for file in path.iterdir()})
        self.assertEqual(result.bindings[CMD]['type'], 'F13')
        self.assertEqual(result.sources[CMD], 'studio')
        message, = result.diagnostics
        for token in ('user', CMD, 'BACK_SPACE', 'Object Mode/object.delete', 'previous valid layer'):
            self.assertIn(token, message)
        maps = generate_keymaps(self.base, result.bindings)
        view = next(c['items'] for n, _, c in maps if n == '3D View')
        self.assertTrue(any(op == 'wm.axismeld_menu_set' and e['type'] == 'F13' for op, e, _ in view))
        self.assertTrue(any(op == 'view3d.view_axis' and e == {'type': 'F3', 'value': 'PRESS'}
                            for op, e, _ in view))
        objects = next(c['items'] for n, _, c in maps if n == 'Object Mode')
        self.assertTrue(any(op == 'object.delete' and e == {'type': 'BACK_SPACE', 'value': 'PRESS'}
                            and ('confirm', False) in props['properties'] for op, e, props in objects))
        self.assertEqual(self.base, original)

    def test_other_mode_and_modifiers(self):
        for doc, peer in [(layer('BACK_SPACE', shift=True), 'Object Mode/object.delete'),
                          (layer('K'), 'Mesh/wm.tool_set_by_id')]:
            with self.subTest(peer=peer):
                result = resolve(self.base, doc)
                self.assertEqual(result.bindings[CMD]['type'], 'F3')
                self.assertIn(peer, result.diagnostics[0])

    def test_swapped_and_disabled_menu_sets(self):
        swap = layer('F2')
        swap['bindings']['view.menu_set_modeling'] = {'type': 'F3'}
        for doc in (swap, layer(None), layer('F15', shift=True)):
            self.assertFalse(resolve(self.base, doc).diagnostics)

    def test_only_live_earlier_press_in_window(self):
        press = {'type': 'F16', 'value': 'PRESS'}
        items = [('wm.empty', press, None)]
        base = [(name, args, {'items': items}) for name, args in (
            ('Mesh', {'modal': True}), ('Mesh', {'region_type': 'HEADER'}),
            ('Mesh', {'space_type': 'IMAGE_EDITOR'}), ('File Browser', {}),
            ('3D View', {'space_type': 'VIEW_3D'}))]
        base.append(('Mesh', {}, {'items': [
            ('wm.empty', press, {'active': False}),
            *(('wm.empty', dict(press, **extra), None) for extra in (
                {'shift': True}, {'value': 'RELEASE'}, {'key_modifier': 'G'}, {'hyper': True})),
        ]}))
        self.assertFalse(resolve(base, layer('F16')).diagnostics)
        base.append(('3D View Generic', {'space_type': 'VIEW_3D'}, {'items': [
            ('wm.catch', dict(press, value='ANY', any=True), None)]}))
        result = resolve(base, layer('F16', ctrl=True))
        self.assertIn('3D View Generic/wm.catch', ' '.join(result.diagnostics))

    def test_original_key_removed_by_generation_is_not_a_conflict(self):
        base = [('Mesh', {}, {'items': [('wm.original', {'type': 'W', 'value': 'PRESS'}, None)]})]
        doc = layer('W')
        doc['bindings']['transform.move'] = {'type': 'F18'}
        self.assertFalse(resolve(base, doc).diagnostics)


if __name__ == '__main__':
    unittest.main()
