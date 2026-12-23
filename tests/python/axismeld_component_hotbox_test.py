# SPDX-License-Identifier: GPL-2.0-or-later
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts' / 'modules'))
from axismeld import hotbox_catalog, hotbox_runtime
from axismeld.commands import COMMANDS, baseline_bindings
from axismeld.keymap import generate_keymaps, overlaps, validate_global_bindings
from axismeld.profiles import resolve_profiles


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node['children'])


class ComponentHotboxTest(unittest.TestCase):
    def test_empty_ring_is_exclusive_to_native_pointer_snapshots(self):
        for choices in (hotbox_catalog.center_menu_choices(), hotbox_catalog.registered_menu_choices()):
            self.assertNotIn('context.empty', dict(choices))
        self.assertNotIn('context.empty', hotbox_runtime.MENU_IDS)
        self.assertNotIn('context.empty', COMMANDS)
        self.assertNotIn('context.empty.complete_tool', hotbox_runtime.SUPPORTED_COMMANDS)
        for button in hotbox_runtime.MOUSE_BUTTONS:
            self.assertNotIn('context.empty', hotbox_runtime.SETTING_VALUES['center.' + button])
            layer = {'schema_version': 1, 'settings': {'center_buttons': {button: 'context.empty'}}}
            _, errors = hotbox_runtime.resolve_hotbox([('user', layer)])
            self.assertTrue(errors)

        # Existing custom mappings to the parent menus stay valid. A pointer
        # snapshot must not mutate the shared catalog for subsequent Space use.
        settings = hotbox_runtime.current_settings()
        settings['center_buttons'].update(LEFTMOUSE='internal', RIGHTMOUSE='internal.marking')
        original = deepcopy(settings)
        # The Edit popup provider polls live bpy operators, independent of pointer selection.
        with (patch.object(hotbox_runtime, '_settings', settings),
              patch.object(hotbox_runtime.hotbox_edit, 'insert'),
              patch.object(hotbox_runtime, '_apply_runtime_capabilities', side_effect=lambda _, menus, **kw: menus)):
            for pointer in (False, True, False):
                data = json.loads(hotbox_runtime.snapshot(None, include_empty_rmb=pointer,
                                                          include_workflows=not pointer, component_actions=pointer))
                expected = deepcopy(original)
                del expected['marking_menus']
                if pointer:
                    del expected['zone_buttons']
                self.assertEqual(data['settings'], expected)
                self.assertEqual(settings, original)
                ids = {item['id'] for item in walk(data['menus'])}
                self.assertEqual('context.empty' in ids, pointer)
        self.assertNotIn('context.empty', {item['id'] for item in walk(hotbox_catalog.default_catalog())})

    def test_component_ring_and_disabled_slots(self):
        nodes = {n['id']: n for n in walk(hotbox_catalog.default_catalog())}
        self.assertIn('context.components', nodes)
        ring = {n['direction']: n for n in nodes['context.components']['children']}
        self.assertEqual({d: ring[d]['command'] for d in ('N', 'W', 'S', 'NE')},
                         {'N': 'selection.edge_mode', 'W': 'selection.vertex_mode',
                          'S': 'selection.face_mode', 'NE': 'mode.object'})
        self.assertEqual(ring['E']['kind'], 'menu')
        self.assertEqual([n['label'] for n in ring['E']['children']], ['UV', 'UV Shell'])
        self.assertEqual(ring['E']['presentation'], 'radial')
        self.assertEqual([(n['direction'], n['command']) for n in ring['E']['children']],
                         [('E', 'context.components.uv.uv'), ('S', 'context.components.uv.shell')])
        self.assertTrue(all(n['enabled'] and n['kind'] == 'command' for n in ring['E']['children']))
        self.assertEqual(len(nodes['context.components']['children']), 7)
        self.assertEqual(ring['SW']['label'], 'Vertex Face')
        from axismeld.translations import ZH_HANS
        self.assertEqual(ZH_HANS[ring['SW']['label']], '顶点面')
        for direction, suffix, command in (('SW', 'vertex_face', 'selection.vertex_face_pick'),
                                            ('SE', 'multi', 'selection.multi_component')):
            row = ring[direction]
            self.assertEqual((row['id'], row['kind'], row['enabled'], row['command']),
                             ('context.components.' + suffix, 'command', True, command))
            self.assertIn(command, hotbox_runtime.SUPPORTED_COMMANDS)
        self.assertIn('mode.object', hotbox_runtime.SUPPORTED_COMMANDS)
        self.assertEqual(hotbox_catalog.command_policy('mode.object'), (True, True))
        hotbox_runtime.serialize_snapshot(hotbox_runtime.make_snapshot(generation=1))

    def test_component_profile_rejects_modifiers_and_release(self):
        for changes in ({'alt': True}, {'ctrl': True}, {'shift': True}, {'oskey': True}, {'value': 'RELEASE'}):
            profile = {'schema_version': 1, 'bindings': {'context.component_hotbox': {'type': 'F13', **changes}}}
            resolved = resolve_profiles([('user', profile)])
            self.assertTrue(resolved.diagnostics, changes)
            self.assertEqual(resolved.bindings['context.component_hotbox']['type'], 'RIGHTMOUSE')

    def test_native_area_edge_binding_is_preserved_but_real_global_conflicts_fail(self):
        args = {'space_type': 'EMPTY', 'region_type': 'WINDOW'}
        event = {'type': 'RIGHTMOUSE', 'value': 'PRESS'}
        base = [('Screen Editing', args, {'items': [('screen.area_options', event, None)]})]
        validate_global_bindings(base, baseline_bindings())
        self.assertEqual(generate_keymaps(base, baseline_bindings())[0], base[0])
        for name, operator in [('Screen', 'screen.area_options'), ('Screen Editing', 'wm.call_menu')]:
            with self.assertRaises(ValueError):
                validate_global_bindings([(name, args, {'items': [(operator, event, None)]})], baseline_bindings())

    def test_binding_preserves_native_fallback_and_reconfiguration(self):
        native = ('wm.call_menu', {'type': 'RIGHTMOUSE', 'value': 'PRESS'}, None)
        base = [('Object Mode', {}, {'items': [native]}), ('Mesh', {}, {'items': [native]})]
        bindings = baseline_bindings()
        self.assertIn('context.component_hotbox', bindings)
        active = generate_keymaps(base, bindings)

        def plain_right_click(items):
            return [item for item in items if overlaps(item[1], native[1]) and item[1]['value'] in {'PRESS', 'ANY'}]

        component = ('wm.axismeld_command', bindings['context.component_hotbox'],
                     {'properties': [('command', 'context.component_hotbox')]})
        maps = {name: content['items'] for name, _, content in active}
        for name in ('Object Mode', 'Mesh'):
            self.assertEqual(plain_right_click(maps[name]), [component, native])
        self.assertEqual(generate_keymaps(active, bindings), active)
        for event in (None, {'type': 'F13', 'value': 'PRESS'}):
            changed = generate_keymaps(active, {**bindings, 'context.component_hotbox': event})
            maps = {name: content['items'] for name, _, content in changed}
            for name in ('Object Mode', 'Mesh'):
                self.assertEqual(plain_right_click(maps[name]), [native])
                owned = [item for item in maps[name] if item[0] == component[0] and item[2] == component[2]]
                self.assertEqual(owned, [(component[0], event, component[2])] if event else [])

if __name__ == '__main__':
    unittest.main()
