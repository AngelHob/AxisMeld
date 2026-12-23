# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts' / 'modules'))
from axismeld import hotbox_catalog, hotbox_runtime, tool_hotbox
from axismeld.commands import baseline_bindings
from axismeld.keymap import generate_keymaps


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node['children'])


class ContextEntriesTest(unittest.TestCase):
    def test_conversion_reference_directions_and_gaps(self):
        nodes = {n['id']: n for n in walk(hotbox_catalog.default_catalog())}
        root = nodes['context.convert']
        self.assertEqual({n['direction']: n['label'] for n in root['children']}, {
            'N': 'To Edges', 'NW': 'Shrink Selection', 'E': 'To UVs',
            'SE': 'Edge Loop Utilities', 'SW': 'Edge Ring Utilities',
            'S': 'To Faces', 'W': 'To Vertices', 'NE': 'Grow Selection'})
        self.assertEqual(nodes['context.convert.vertices.vertices']['command'], 'selection.convert_vert')
        self.assertEqual(nodes['context.convert.edges.edges']['command'], 'selection.convert_edge')
        self.assertEqual(nodes['context.convert.faces.faces']['command'], 'selection.convert_face')
        self.assertEqual(nodes['context.convert_menu.face_path']['command'], 'selection.face_path')
        self.assertIn('two preselected Blender faces', nodes['context.convert_menu.face_path']['reason'])
        for row in ('context.convert.uv.uv', 'context.convert.uv.perimeter', 'context.convert_menu.uv_shell'):
            self.assertTrue(nodes[row]['enabled'])
            self.assertEqual(nodes[row]['command'], row)
            self.assertEqual(hotbox_runtime.dispatch(None, row), {'CANCELLED'})
        self.assertEqual(len([n for n in nodes['context.convert_menu']['children'] if n['kind'] != 'separator']), 7)
        hotbox_runtime.serialize_snapshot(hotbox_runtime.make_snapshot(generation=1))

    def test_current_tool_resolution_is_read_only_and_has_no_guess(self):
        def resolve(identifier, mode, native, expected):
            calls = []

            def from_mode(mode, *, create):
                calls.append((mode, create))
                return SimpleNamespace(idname=identifier)

            context = SimpleNamespace(mode=mode, workspace=SimpleNamespace(
                tools=SimpleNamespace(from_space_view3d_mode=from_mode)),
                preferences=SimpleNamespace(view=SimpleNamespace(use_axismeld_blender_ui=native)))
            with self.subTest(identifier=identifier, mode=mode, native=native):
                self.assertEqual(tool_hotbox.current_tool_root(context), expected)
                self.assertEqual(calls, [(mode, False)])

        for identifier, root in [('builtin.select_box', 'tools.select'), ('builtin.select_lasso', 'tools.select'),
                                 ('builtin.move', 'tools.move'), ('builtin.rotate', 'tools.rotate'),
                                 ('builtin.scale', 'tools.scale'), ('unknown.tool', None)]:
            for native in (False, True):
                resolve(identifier, 'EDIT_MESH', native, root)
        for identifier, root in [('builtin.knife', 'tools.knife'), ('builtin.loop_cut', 'tools.loopcut'),
                                 ('builtin.edge_slide', 'tools.edge_slide'),
                                 ('builtin.bevel', 'tools.bevel'), ('builtin.inset_faces', 'tools.inset'),
                                 ('builtin.axismeld_append', 'tools.append'),
                                 *[('builtin.extrude_' + variant, 'tools.extrude') for variant in
                                   ('region', 'manifold', 'along_normals', 'individual', 'to_cursor')]]:
            resolve(identifier, 'EDIT_MESH', False, root)
            resolve(identifier, 'EDIT_MESH', True, None)
            resolve(identifier, 'OBJECT', False, None)
            resolve(identifier, 'EDIT_CURVE', False, None)
        resolve('builtin.poly_build', 'EDIT_MESH', False, None)

    def test_bindings_and_native_fallback(self):
        bindings = baseline_bindings()
        for command, shift in [('context.conversion_hotbox', False), ('context.tool_hotbox', True)]:
            self.assertEqual(bindings[command], dict(type='RIGHTMOUSE', value='PRESS', ctrl=True,
                                                    shift=shift, alt=False, oskey=False))
        native = ('wm.call_menu', {'type': 'RIGHTMOUSE', 'value': 'PRESS', 'ctrl': True}, None)
        base = [(name, {}, {'items': [native]}) for name in ('Object Mode', 'Mesh', 'Curve', 'Lattice', 'Armature')]
        generated = generate_keymaps(base, bindings)
        originals = {name for name, _, _ in base}
        self.assertTrue(originals.issubset({name for name, _, _ in generated}))
        for name, _, content in generated:
            commands = [dict(item[2]['properties'])['command'] for item in content['items']
                        if item[0] == 'wm.axismeld_command']
            self.assertEqual('context.conversion_hotbox' in commands, name in {'Object Mode', 'Mesh'})
            self.assertEqual('context.tool_hotbox' in commands, name in {'Object Mode', 'Mesh', 'Curve', 'Lattice'})
            if name in originals:
                self.assertIn(native, content['items'])
        self.assertEqual(generate_keymaps(generated, bindings), generated)

    def test_tool_gestures_regenerate_without_displacing_custom_or_native_rows(self):
        custom = ('transform.axismeld_axis_drag', {'type': 'F', 'value': 'PRESS'}, {'active': False})
        native = ('object.transfer_mode', {'type': 'ACCENT_GRAVE', 'value': 'PRESS'}, None)
        base = [('3D View Tool: ' + name, {'space_type': 'VIEW_3D'}, {'items': [custom]})
                for name in ('Move', 'Rotate', 'Scale')]
        base.extend([('Generic Gizmo Maybe Drag', {}, {'items': []}),
                     ('Object Non-modal', {}, {'items': [native]})])
        first = generate_keymaps(base, baseline_bindings())
        for _, _, content in first[:3]:
            self.assertEqual(content['items'][-1], custom)
            self.assertEqual([item[0] for item in content['items'][:-1]],
                             ['transform.axismeld_axis_drag', 'transform.axismeld_edge_drag', 'transform.axismeld_axis_clear'])
        self.assertEqual([item[0] for item in first[3][2]['items']],
                         ['transform.axismeld_axis_select', 'transform.axismeld_shift_drag',
                          'transform.axismeld_move_surface_slide', 'transform.axismeld_move_surface_slide'])
        self.assertEqual(first[4][2]['items'][-1], native)
        self.assertEqual([item[0] for item in first[4][2]['items'][:-1]],
                         ['transform.axismeld_tweak_hold', 'transform.axismeld_tweak_move'])
        self.assertEqual(generate_keymaps(first, baseline_bindings()), first)

    def test_non_modeling_paint_maps_are_preserved(self):
        native = ('grease_pencil.brush_stroke', {'type': 'LEFTMOUSE', 'value': 'PRESS', 'alt': True}, None)
        base = [('3D View Tool: Paint Grease Pencil, Draw', {}, {'items': [native]})]
        self.assertEqual(generate_keymaps(base, baseline_bindings())[0], base[0])


if __name__ == '__main__':
    unittest.main()
