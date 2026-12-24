# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Keyboard ownership and strict component menu placement without a window."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts' / 'modules'))
from axismeld import hotbox_runtime, mask_menu
from axismeld.commands import baseline_bindings
from axismeld.keymap import generate_keymaps
from axismeld.profiles import resolve_profiles


def _map(name, space='EMPTY', *items):
    return name, {'space_type': space, 'region_type': 'WINDOW'}, {'items': list(items)}


def _bound(items):
    return {dict(props['properties'])['command']: event for op, event, props in items
            if op in {'wm.axismeld_command', 'pose.axismeld_bone_command'}}


def _flatten(rows):
    for row in rows:
        yield row
        yield from _flatten(row['children'])


class NavigationTest(unittest.TestCase):
    def test_face_shell_precedes_only_the_plain_industry_double_click(self):
        event = {'type': 'LEFTMOUSE', 'value': 'DOUBLE_CLICK'}
        native = ('mesh.loop_select', event, {'properties': [('extend', False), ('deselect', False),
                                                             ('toggle', False)]})
        shifted = ('mesh.loop_select', dict(event, shift=True), {'properties': [('extend', True)]})
        shell = ('mesh.axismeld_select_face_shell', event, None)

        def clicks(maps):
            return [row for row in maps[0][2]['items'] if row[1].get('value') == 'DOUBLE_CLICK']

        alt = ('mesh.edgering_select', dict(event, alt=True), None)
        ctrl = ('mesh.loop_select', dict(event, ctrl=True), {'properties': [('deselect', True)]})
        generated = generate_keymaps([_map('Mesh', 'EMPTY', native, shifted, alt, ctrl)], baseline_bindings())
        expected = [shell, native, shifted, ctrl]
        self.assertEqual(clicks(generated), expected)
        self.assertEqual(clicks(generate_keymaps(generated, baseline_bindings())), expected)
        for name, rows in (('Object Mode', [native]), ('Mesh', [shifted]),
                           ('Mesh', [('mesh.loop_select', event, None)]),
                           ('Mesh', [('wm.custom', event, None), native]),
                           ('Mesh', [('wm.custom', dict(event, any=True), None), native])):
            with self.subTest(name=name, rows=rows):
                self.assertEqual(clicks(generate_keymaps([_map(name, 'EMPTY', *rows)], baseline_bindings())), rows)

    def test_default_view_keys_preserve_other_editors_and_native_menus(self):
        pies = [('wm.call_menu_pie', dict(type=event, value='PRESS'),
                 {'properties': [('name', 'VIEW3D_MT_' + menu + '_pie')]})
                for event, menu in [('COMMA', 'orientations'), ('PERIOD', 'pivot')]]
        maps = [_map('3D View', 'VIEW_3D', *pies), _map('Pose'), _map('Object Mode'), _map('Mesh'),
                _map('UV Editor'), _map('Dopesheet', 'DOPESHEET_EDITOR'), _map('Curve'), _map('Lattice')]
        generated = generate_keymaps(maps, baseline_bindings())
        actual = {name: data['items'] for name, _, data in generated}
        for item in pies:
            self.assertIn(item, actual['3D View'])
        for name in ('3D View', 'Pose'):
            commands = _bound(actual[name])
            for direction, event in [('prev', 'COMMA'), ('next', 'PERIOD')]:
                for suffix, alt in [('key', False), ('frame', True)]:
                    command = commands['time.' + direction + '_' + suffix]
                    self.assertEqual((command['type'], command['alt'], command['repeat']), (event, alt, True))
            self.assertFalse(commands['time.play_pause'].get('repeat'))
            self.assertFalse(commands['time.start'].get('repeat'))
            self.assertNotIn('view.pivot_pie', commands)
            self.assertNotIn('view.orientations_pie', commands)
        self.assertEqual(actual['UV Editor'], [])
        self.assertFalse(_bound(actual['Dopesheet']))
        self.assertIn('action.axismeld_reset_playback_range', {x[0] for x in actual['Dopesheet']})
        for name in ('Object Mode', 'Mesh', 'Curve', 'Lattice'):
            commands = _bound(actual[name])
            self.assertEqual('tool.component_mask' in commands, name != 'Lattice')
            self.assertEqual('tool.polygon_mask' in commands, name in {'Object Mode', 'Mesh'})
            for d in ('left', 'right', 'up', 'down'):
                self.assertEqual('selection.walk_' + d in commands, name == 'Object Mode')
                self.assertEqual('transform.pixel_' + d in commands, name in {'Object Mode', 'Mesh'})
        self.assertEqual({e['type'] for op, e, _ in actual['Mesh'] if op == 'mesh.axismeld_pick_walk_loop'},
                         {'LEFT_ARROW', 'RIGHT_ARROW'})

    def test_custom_keys_release_defaults_and_do_not_claim_other_modes(self):
        bindings = {'view.pivot_pie': {'type': 'PERIOD'}, 'view.orientations_pie': {'type': 'COMMA'},
                    'tool.component_mask': {'type': 'F20'}, 'selection.walk_up': None,
                    'selection.grow': {'type': 'UP_ARROW'}}
        profile = resolve_profiles([('user', {'schema_version': 1, 'bindings': bindings})])
        self.assertFalse(profile.diagnostics, profile.diagnostics)
        for key in ('time.prev_key', 'time.next_key', 'selection.walk_up'):
            self.assertIsNone(profile.bindings[key])
        for key in ('time.prev_frame', 'time.next_frame'):
            self.assertTrue(profile.bindings[key]['alt'])
        for name, _, data in generate_keymaps([_map('3D View', 'VIEW_3D'), _map('Object Mode')], profile.bindings):
            commands = _bound(data['items'])
            if name == '3D View':
                self.assertEqual(commands['view.orientations_pie']['type'], 'COMMA')
                self.assertEqual(commands['view.pivot_pie']['type'], 'PERIOD')
                self.assertNotIn('time.next_key', commands)
            if name == 'Object Mode':
                self.assertEqual(commands['tool.component_mask']['type'], 'F20')
                self.assertNotIn('selection.walk_up', commands)

    def test_mask_actions_are_restricted_to_named_slots(self):
        doc = hotbox_runtime.make_snapshot(generation=9)
        rows = {item['id']: item for item in _flatten(doc['menus'])}
        root = 'tools.component_mask'
        other = 'tools.polygon_mask'
        self.assertEqual(len(tuple(mask_menu.slots())), 37)
        self.assertEqual({key: rows[key]['command'] for key in mask_menu.ROWS}, mask_menu.ROWS)
        self.assertEqual([x['direction'] for x in rows[other]['children']], ['N', 'E', 'S', 'W'])
        for key, change in ((other + '.edges', {'command': 'selection.mask_faces'}),
                            (root + '.lines.edges', {'direction': 'NW'}),
                            (other + '.uvs', {'enabled': True}),
                            (root, {'presentation': 'list'}),
                            (root + '.points', {'children': []})):
            original = dict(rows[key])
            rows[key].update(change)
            with self.assertRaises(ValueError, msg=key):
                hotbox_runtime.validate_snapshot(doc)
            rows[key].clear()
            rows[key].update(original)
        doc['menus'][0]['children'].append(rows[other]['children'].pop())
        with self.assertRaises(ValueError):
            hotbox_runtime.validate_snapshot(doc)


if __name__ == '__main__':
    unittest.main()
