# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
import copy
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts' / 'modules'))
from axismeld.commands import baseline_bindings, COMMANDS
from axismeld.profiles import resolve_profiles, load_profiles
from axismeld.keymap import generate_keymaps
from axismeld.keymap import validate_global_bindings
from axismeld.keymap import addon_conflicts, live_conflicts
from axismeld.modeling_registry import SPECS as MODELING_SPECS


def profile(**bindings):
    return {'schema_version': 1, 'bindings': bindings}


class ProfilesTest(unittest.TestCase):
    def test_panel_shortcuts_do_not_take_the_plain_hotbox_key(self):
        bindings = baseline_bindings()
        for command, ctrl, shift in (('hotbox.open', False, False), ('view.maximize_panel', False, True),
                                     ('view.focus_panel', True, False)):
            self.assertEqual(bindings[command], {'type': 'SPACE', 'value': 'PRESS', 'ctrl': ctrl, 'shift': shift,
                                                  'alt': False, 'oskey': False})
        resolved = resolve_profiles([('user', profile(**{'view.focus_panel': {'type': 'SPACE'}}))])
        self.assertEqual(resolved.bindings, bindings)
        self.assertIn('hotbox.open', resolved.diagnostics[0])

    def test_attribute_channel_input_uses_its_own_modifier_combination(self):
        bindings = baseline_bindings()
        for command, ctrl, shift in (('view.frame_all', False, False), ('display.frame_all_panes', False, True),
                                     ('view.swap_attribute_channel', True, False), ('selection.select_all', True, True)):
            self.assertEqual(bindings[command], {'type': 'A', 'value': 'PRESS', 'ctrl': ctrl, 'shift': shift,
                                                  'alt': False, 'oskey': False})
        resolved = resolve_profiles([('user', profile(**{'view.swap_attribute_channel': bindings['selection.select_all']}))])
        self.assertEqual(resolved.bindings, bindings)
        self.assertIn('conflict', resolved.diagnostics[0])

    def test_menu_sets_are_named_semantic_commands_with_normal_profile_conflicts(self):
        from axismeld.commands import MENU_SET_COMMANDS
        names = ('Modeling', 'Rigging', 'Animation', 'FX', 'Rendering')
        self.assertEqual(dict(MENU_SET_COMMANDS), {
            'view.menu_set_' + name.lower(): name.upper() for name in names})
        bindings = baseline_bindings()
        for number, name in enumerate(names, 2):
            command = 'view.menu_set_' + name.lower()
            self.assertEqual(COMMANDS[command].label, name + ' Menu Set')
            self.assertEqual(bindings[command], {'type': f'F{number}', 'value': 'PRESS',
                                                'ctrl': False, 'alt': False, 'shift': False, 'oskey': False})
        resolved = resolve_profiles([
            ('studio', profile(**{'view.menu_set_animation': {'type': 'F15'}})),
            ('user', profile(**{'view.menu_set_fx': {'type': 'F15'}})),
        ])
        self.assertIn('conflict', resolved.diagnostics[0])
        self.assertEqual(resolved.bindings['view.menu_set_animation']['type'], 'F15')
        self.assertEqual(resolved.bindings['view.menu_set_fx']['type'], 'F5')

    def test_maya_baseline(self):
        expected = {'tool.select': 'Q', 'transform.move': 'W', 'transform.rotate': 'E',
                    'transform.scale': 'R', 'selection.toggle_component': 'F8',
                    'selection.vertex_mode': 'F9', 'selection.edge_mode': 'F10',
                    'selection.face_mode': 'F11', 'view.focus_selected': 'F', 'view.frame_all': 'A'}
        self.assertEqual({key: baseline_bindings()[key]['type'] for key in expected}, expected)
        self.assertTrue(all(command.status in {'adapted', 'blender'} for command in COMMANDS.values()))

    def test_hotbox_is_bound_but_menu_view_commands_are_known_and_unbound(self):
        bindings = baseline_bindings()
        self.assertEqual(bindings['hotbox.open']['type'], 'SPACE')
        self.assertEqual(bindings['hotbox.open']['value'], 'PRESS')
        self.assertTrue({'object.modeling_sculpt', 'object.modeling_sculpt_options'}.isdisjoint(COMMANDS))
        self.assertEqual(bindings['view.create_camera_from_view'], dict(
            type='C', value='PRESS', alt=False, ctrl=True, shift=True, oskey=False))
        from axismeld.viewport_hud import COMMANDS as HUD_COMMANDS
        self.assertEqual(set(COMMANDS) - set(bindings) - set(MODELING_SPECS), {
            *HUD_COMMANDS,
            *('playblast.' + key for key in (
                'override', 'hud', 'handles', 'plugins', 'plugin_shapes', 'all', 'none',
                'geometry', 'effects', 'rigging', 'lighting', 'utilities',
                'mesh', 'curve', 'surf', 'meta', 'font', 'curves', 'volume', 'pointcloud',
                'armature', 'lattice', 'empty', 'camera', 'light', 'light_probe', 'speaker',
                'grease_pencil', 'image_planes', 'texture_placements', 'follicles', 'controllers',
                'construction_planes', 'subdiv_surfaces', 'hold_outs', 'dynamics', 'dynamic_constraints',
                'nparticles', 'fluids', 'ncloths', 'nrigids', 'particle_instancers', 'ik_handles',
                'grid', 'pivots', 'motion_trails', 'selection_highlighting', 'blue_pencil',
                'nurbs_cvs', 'nurbs_hulls', 'clip_ghosts', 'dimensions')),
            'view.selected_lights', 'view.no_scene_lights', 'view.scene_world', 'view.preview_material',
            'view.mesh_bounds', 'view.apply_shading', 'view.hardware_fog', 'view.hardware_fog.options',
            'view.hardware_texturing', 'view.shaded_selected', 'view.smooth_wireframe',
            'view.flat_shade_all', 'view.flat_shade_selected', 'view.two_sided_lighting',
            'view.x_ray_active_components', 'view.viewport_hud', 'view.pivot_pie', 'view.orientations_pie',
            'view.film_fit_vertical', 'view.film_fit_fill', 'view.film_fit_overscan', 'view.film_fit_horizontal',
            'view.film_gate', 'view.no_gate', 'view.resolution_gate', 'view.field_chart',
            'view.film_origin', 'view.film_pivot', 'view.camera_thirds', 'view.camera_frame_center',
            'view.camera_pan_zoom_values', 'view.ignore_2d_pan_zoom', 'view.clip_range', 'view.lock_camera',
            'view.undoable_movement', 'view.sequence_time', 'view.find_perspective_camera',
            'view.find_orthographic_camera', 'view.find_camera_cut', 'view.next_camera_cut',
            'view.previous_camera_cut', 'panel.previous_arrangement', 'panel.next_arrangement',
            'display.isolation_previous', 'file.import_svg',
            'hotbox.personal_1', 'hotbox.personal_2', 'hotbox.personal_3', 'hotbox.personal_4',
            'transform.move.options', 'transform.scale.options', 'transform.rotate.options',
            'orientation.move.parent', 'orientation.scale.parent', 'orientation.move.gimbal',
            'orientation.scale.gimbal', 'tool.empty_poly_build', 'tool.empty_poly_build.options',
            'tool.object_mesh_append',
            'object.modeling_fill_holes', 'object.modeling_edge_display', 'object.modeling_extrude',
            'object.modeling_edge_angle', 'object.modeling_edge_angle_options',
            'object.modeling_soften_edges', 'object.modeling_harden_edges',
            'object.modeling_triangulate', 'object.modeling_quadrangulate',
            'object.modeling_quadrangulate_options',
            'view.default_lighting', 'view.flat_lighting', 'view.shadows', 'view.select_camera',
            'view.gate_mask', 'view.safe_areas', 'view.center_selected', 'view.frame_children',
            'view.cycle_through_cameras', 'view.look_at_selection',
            'view.align_camera_to_polygon', 'view.along_pos_x', 'view.along_pos_y',
            'view.along_pos_z', 'view.along_neg_x', 'view.along_neg_y', 'view.along_neg_z',
            'view.x_ray_joints', 'view.depth_of_field',
            'display.isolation_bookmark', 'display.isolate_auto_new', 'display.isolate_auto_selected',
            'display.preset_save', 'display.preset_reset', 'display.preset_delete',
            'file.open', 'file.save_as',
            'tool.object_mesh_poly_build', 'tool.object_mesh_loopcut', 'tool.object_mesh_knife',
            'tool.object_mesh_offset_loop', 'object.modeling_smooth', 'object.modeling_smooth_options',
            'object.modeling_mirror', 'object.modeling_mirror_options', 'object.modeling_reduce',
            'object.modeling_reduce_options', 'object.modeling_remesh', 'object.modeling_remesh_options',
            'mesh.create_disc', 'mesh.create_sphere', 'mesh.create_torus', 'mesh.create_cube',
            'mesh.create_cone', 'mesh.create_cylinder', 'mesh.create_plane',
            'mode.object', 'view.toggle_quad', 'view.tool_settings', 'view.perspective',
            'view.side', 'view.front', 'view.top',
            'view.left', 'view.back', 'view.bottom', 'selection.marquee',
            'selection.lasso', 'selection.paint', 'orientation.move.world',
            'orientation.move.object', 'orientation.move.normal', 'orientation.move.view',
            'orientation.rotate.world', 'orientation.rotate.object', 'orientation.rotate.normal',
            'orientation.rotate.view', 'orientation.rotate.gimbal', 'orientation.scale.world',
            'orientation.scale.object', 'orientation.scale.normal', 'orientation.scale.view'})

    def test_unbound_menu_command_can_be_remapped_and_hotbox_disabled(self):
        result = resolve_profiles([('user', profile(**{
            'view.front': {'type': 'K'},
            'hotbox.open': None,
        }))])
        self.assertEqual(result.bindings['view.front']['type'], 'K')
        self.assertIsNone(result.bindings['hotbox.open'])
        self.assertEqual(result.sources['view.front'], 'user')
        self.assertEqual(result.diagnostics, [])

    def test_mouse_hotbox_override_rolls_back_only_invalid_layer(self):
        result = resolve_profiles([
            ('studio', profile(**{'hotbox.open': {'type': 'F13'}})),
            ('user', profile(**{
                'hotbox.open': {'type': 'LEFTMOUSE'},
                'transform.move': {'type': 'T'},
            })),
        ])
        self.assertEqual(result.bindings['hotbox.open']['type'], 'F13')
        self.assertEqual(result.bindings['transform.move']['type'], 'W')
        self.assertEqual(result.sources['hotbox.open'], 'studio')
        self.assertEqual(len(result.diagnostics), 1)
        self.assertIn('keyboard', result.diagnostics[0])

    def test_new_panel_defaults_yield_to_explicit_profile_bindings(self):
        for key, digit in (('display.viewport_mesh', 'TWO'), ('display.wire_overlay', 'FIVE'), ('view.persportho', 'P')):
            event = {'type': digit, 'alt': True}
            old = profile(**{'selection.edge_mode': event, 'transform.rotate': {'type': 'F14'}})
            personal = ('personal', old)
            saved = copy.deepcopy(old)
            result = resolve_profiles([personal])
            self.assertEqual(result.diagnostics, [])
            self.assertIsNone(result.bindings[key])
            self.assertEqual(result.bindings['selection.edge_mode'], baseline_bindings()[key])
            self.assertEqual(result.bindings['transform.rotate']['type'], 'F14')
            self.assertEqual(saved, old)
            released = ('session', profile(**{'selection.edge_mode': None}))
            restored = resolve_profiles([personal, released])
            self.assertEqual(restored.bindings[key], baseline_bindings()[key])
            disabled = resolve_profiles([('site', profile(**{key: None})), personal, released])
            self.assertIsNone(disabled.bindings[key])
            explicit = resolve_profiles([('site', profile(**{key: event})), personal])
            self.assertEqual(len(explicit.diagnostics), 1)
            self.assertEqual(explicit.bindings['transform.rotate']['type'], 'E')
            clash = resolve_profiles([personal, ('invalid', profile(**{key: event})), released])
            self.assertEqual(len(clash.diagnostics), 1)
            self.assertEqual(clash.bindings[key], baseline_bindings()[key])

    def test_precedence_disable_and_no_mutation(self):
        baseline = baseline_bindings()
        layers = [('studio', profile(**{'transform.move': {'type': 'T'}})),
                  ('user', profile(**{'transform.move': {'type': 'Y'}, 'transform.rotate': None})),
                  ('session', profile(**{'transform.move': {'type': 'U'}}))]
        original = copy.deepcopy(layers)
        result = resolve_profiles(layers)
        self.assertEqual(result.bindings['transform.move']['type'], 'U')
        self.assertIsNone(result.bindings['transform.rotate'])
        self.assertEqual(result.sources['transform.move'], 'session')
        self.assertEqual(layers, original)
        self.assertEqual(baseline_bindings(), baseline)

    def test_invalid_layer_rolls_back_atomically(self):
        result = resolve_profiles([
            ('studio', profile(**{'transform.move': {'type': 'T'}})),
            ('user', profile(**{'transform.move': {'type': 'R'}, 'tool.select': None})),
        ])
        self.assertEqual(result.bindings['transform.move']['type'], 'T')
        self.assertIsNotNone(result.bindings['tool.select'])
        self.assertIn('user', result.diagnostics[0])
        self.assertIn('conflict', result.diagnostics[0])

    def test_bad_schema_unknown_command_and_event(self):
        bad_profiles = [None, {'schema_version': 2, 'bindings': {}},
                        {'schema_version': True, 'bindings': {}},
                        profile(**{'uv.unknown': {'type': 'U'}}),
                        profile(**{'transform.move': {'type': 'TEXTINPUT'}}),
                        profile(**{'transform.move': {'type': 'T', 'ctrl': 'false'}}),
                        profile(**{'transform.move': {'type': 'T', 'value': 'RELEASE'}}),
                        profile(**{'transform.move': {'type': 'T', 'any': True}})]
        for value in bad_profiles:
            with self.subTest(value=value):
                result = resolve_profiles([('user', value)])
                self.assertEqual(result.bindings, baseline_bindings())
                self.assertEqual(len(result.diagnostics), 1)

    def test_file_recovery_and_session(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'studio.json').write_text(json.dumps(profile(**{'transform.move': {'type': 'T'}})))
            (root / 'user.json').write_text('{broken')
            result = load_profiles(root)
            self.assertEqual(result.bindings['transform.move']['type'], 'T')
            self.assertTrue(result.diagnostics)
            self.assertEqual((root / 'user.json').read_text(), '{broken')
            result = load_profiles(root, session=profile(**{'transform.move': {'type': 'U'}}))
            self.assertEqual(result.sources['transform.move'], 'session')
            (root / 'user.json').write_text(' ' * 65537)
            self.assertTrue(load_profiles(root).diagnostics)


class KeymapTest(unittest.TestCase):
    def test_drag_defaults_are_local_to_the_viewport_selection_tools(self):
        for tool, operator in (('Select Box', 'view3d.select_box'), ('Select Lasso', 'view3d.select_lasso')):
            with self.subTest(tool=tool):
                self.check_drag_defaults('3D View Tool: ' + tool, operator)

    def check_drag_defaults(self, name, operator):
        drag = {'type': 'LEFTMOUSE', 'value': 'CLICK_DRAG'}
        other = 'view3d.select_lasso' if operator == 'view3d.select_box' else 'view3d.select_box'
        items = [
            (operator, drag, None),
            (operator, dict(drag, shift=True), {'properties': [('mode', 'ADD')]}),
            (operator, dict(drag, ctrl=True), {'properties': [('mode', 'SUB')]}),
            (operator, dict(drag, ctrl=True, shift=True), {'properties': [('mode', 'AND')]}),
            (operator, dict(drag, shift=True), {'properties': [('mode', 'AND')]}),
            (operator, dict(drag, alt=True, shift=True), {'properties': [('mode', 'ADD')]}),
            (operator, dict(drag, shift=True), {'properties': [('mode', 'ADD'), ('wait_for_input', False)]}),
            (other, dict(drag, shift=True), {'properties': [('mode', 'ADD')]}),
        ]
        base = [(entry, {'space_type': 'VIEW_3D'}, {'items': copy.deepcopy(items)})
                for entry in (name, name + ' (fallback)', '3D View Tool: Select Circle', name + ' Custom')]
        base.append((base[0][0], {'space_type': 'IMAGE_EDITOR'}, {'items': copy.deepcopy(items)}))
        base.append((base[0][0], {'space_type': 'VIEW_3D', 'region_type': 'UI'}, {'items': copy.deepcopy(items)}))
        base.append((name, {'space_type': 'VIEW_3D', 'modal': True}, {'items': copy.deepcopy(items)}))
        data = generate_keymaps(base, baseline_bindings())
        for entry, _, content in data[:2]:
            expected = copy.deepcopy(items)
            expected[1][2]['properties'] = [('mode', 'XOR')]
            expected[3][2]['properties'] = [('mode', 'ADD')]
            if operator == 'view3d.select_box':
                if entry == name:
                    expected.insert(0, ('mesh.axismeld_connect_drag', dict(drag, type='MIDDLEMOUSE'), None))
                expected.append(('screen.axismeld_tab_stroke', {'type': 'TAB', 'value': 'PRESS'}, None))
            self.assertEqual(content['items'], expected)
        self.assertEqual(data[2:len(base)], base[2:])
        self.assertTrue(all(km[2]['items'] == items for km in base))
        self.assertEqual(generate_keymaps(data, baseline_bindings()), data)

    def test_panel_rebinds_and_disables_keep_the_generic_asset_shelf_fallback(self):
        shelf = ('wm.context_toggle', {'type': 'SPACE', 'value': 'PRESS', 'shift': True},
                 {'properties': [('data_path', 'space_data.show_region_asset_shelf')]})
        base = [('3D View Generic', {'space_type': 'VIEW_3D', 'region_type': 'WINDOW'}, {'items': [shelf]})]
        original = generate_keymaps(base, baseline_bindings())
        self.assertEqual(original[0][2]['items'][2:], [shelf])
        rebound = resolve_profiles([('user', profile(**{
            'view.maximize_panel': {'type': 'F14'}, 'view.focus_panel': None}))])
        self.assertEqual(rebound.diagnostics, [])
        for data in (base, original):
            updated = generate_keymaps(data, rebound.bindings)
            self.assertEqual(updated[0][2]['items'], [
                ('view3d.axismeld_panel_display', rebound.bindings['view.maximize_panel'],
                 {'properties': [('command', 'view.maximize_panel')]}), shelf])
            self.assertEqual(updated[1], original[1])
        self.assertEqual(base[0][2]['items'], [shelf])

    def test_view_steps_only_retire_occupied_industry_brackets(self):
        previous, following = 'view.undo_view_change', 'view.redo_view_change'
        keys = ('LEFT_BRACKET', 'RIGHT_BRACKET')
        parents = [('object.select_hierarchy',
                    dict({'type': key, 'value': 'PRESS', 'repeat': True}, **({'shift': True} if shift else {})),
                    {'properties': [('direction', direction), ('extend', shift)]})
                   for shift in (False, True) for key, direction in zip(keys, ('PARENT', 'CHILD'))]
        base = [('Object Mode', {'space_type': 'EMPTY'}, {'items': parents}),
                ('3D View', {'space_type': 'VIEW_3D'}, {'items': []}),
                ('Armature', {'space_type': 'EMPTY'}, {'items': [
                    ('armature.select_hierarchy', event, data) for op, event, data in parents]}),
                ('Sculpt', {'space_type': 'EMPTY'}, {'items': [
                    ('brush.scale_size', parents[0][1], None)]})]

        def assert_defaults(profile_bindings, active, aliases=()):
            result = resolve_profiles([('user', profile(**profile_bindings))])
            self.assertFalse(result.diagnostics)
            maps = generate_keymaps(base, result.bindings)
            kept = [i for i in maps[0][2]['items'] if i[0] == 'object.select_hierarchy']
            self.assertEqual(kept, [i for i in parents if i[1].get('shift') or i[1]['type'] not in active])
            events = {evt['type'] for op, evt, data in maps[1][2]['items'] if op == 'wm.axismeld_command'
                      and any(name == 'command' and key in (previous, following) for name, key in data['properties'])}
            self.assertEqual(events, set(active) | set(aliases))
            for old, new in zip(base[2:], maps[2:]):
                for item in old[2]['items']:
                    self.assertIn(item, new[2]['items'])

        assert_defaults({}, keys, ('Z', 'Y'))
        assert_defaults({'selection.edge_mode': {'type': 'Z', 'alt': True}}, keys, ('Y',))
        assert_defaults({previous: None}, keys[1:], ('Y',))
        assert_defaults({previous: {'type': 'F14'}, following: None}, ['F14'])
        saved = resolve_profiles([('user', profile(**{'selection.edge_mode': {'type': keys[0]}}))])
        self.assertFalse(saved.diagnostics)
        self.assertIsNone(saved.bindings[previous])
        self.assertEqual(saved.bindings['selection.edge_mode']['type'], keys[0])

    def test_shading_keys_leave_other_editors_and_native_bindings_in_place(self):
        expected = {'view.material_preview': 'SIX', 'view.scene_lights': 'SEVEN'}
        native = ('wm.example', {'type': 'SIX', 'value': 'PRESS'}, None)
        base = [(name, {'space_type': space, 'region_type': region}, {'items': [native]})
                for name, space, region in [('3D View', 'VIEW_3D', 'WINDOW'), ('3D View', 'VIEW_3D', 'HEADER'),
                                            ('Object Mode', 'EMPTY', 'WINDOW'), ('Mesh', 'EMPTY', 'WINDOW'),
                                            ('Sequencer', 'SEQUENCE_EDITOR', 'WINDOW')]]

        def assert_keys(result, commands):
            for i, (name, args, items) in enumerate(result[:len(base)]):
                self.assertIn(native, items['items'], (name, args))
                found = [(key, event['type']) for op, event, props in items['items']
                         if op == 'wm.axismeld_command' for prop, key in props['properties']
                         if prop == 'command' and key in expected]
                self.assertCountEqual(found, list(commands.items()) if i == 0 else [])
            self.assertEqual(result[4], base[4])

        initial = generate_keymaps(base, baseline_bindings())
        assert_keys(initial, expected)
        update = dict(baseline_bindings())
        update['view.material_preview'] = dict(update['view.material_preview'], type='EIGHT')
        update['view.scene_lights'] = None
        assert_keys(generate_keymaps(initial, update), {'view.material_preview': 'EIGHT'})

    def test_menu_set_ownership_stays_in_the_view_window(self):
        native = ('wm.example', {'type': 'F2', 'value': 'PRESS'}, None)
        base = [(name, {'space_type': space, 'region_type': region}, {'items': [native]})
                for name, space, region in [('3D View', 'VIEW_3D', 'WINDOW'), ('3D View', 'VIEW_3D', 'HEADER'),
                                            ('Mesh', 'EMPTY', 'WINDOW'), ('3D View Generic', 'VIEW_3D', 'WINDOW')]]
        result = generate_keymaps(base, baseline_bindings())
        self.assertNotIn(native, result[0][2]['items'])
        for name, args, content in result[1:len(base)]:
            self.assertIn(native, content['items'], (name, args))
            self.assertNotIn('wm.axismeld_menu_set', [op for op, *_ in content['items']], (name, args))

    def test_axis_events_precede_fallback_without_touching_navigation(self):
        items = [('transform.translate', {'type': 'MIDDLEMOUSE', 'value': 'PRESS'}, None),
                 ('view3d.move', {'type': 'MIDDLEMOUSE', 'value': 'PRESS', 'alt': True}, None)]
        base = [('3D View Tool: Move', {'space_type': 'VIEW_3D'}, {'items': items}),
                ('Generic Gizmo Maybe Drag', {'space_type': 'EMPTY'}, {'items': [
                    ('gizmogroup.gizmo_tweak', {'type': 'LEFTMOUSE', 'value': 'CLICK_DRAG'}, None)]}),
                ('UV Editor', {'space_type': 'EMPTY'}, {'items': items}),
                ('3D View', {'space_type': 'VIEW_3D'}, {'items': []})]
        original = copy.deepcopy(base)
        result = generate_keymaps(base, baseline_bindings())
        self.assertEqual(result[0][2]['items'][0],
                         ('transform.axismeld_axis_drag', {'type': 'MIDDLEMOUSE', 'value': 'PRESS'}, None))
        self.assertTrue(any(op == 'wm.axismeld_command' and event['type'] == 'MIDDLEMOUSE'
                            and event.get('alt') and data['properties'] == [('command', 'view.pan')]
                            for op, event, data in result[3][2]['items']))
        self.assertEqual(result[1][2]['items'][0],
                         ('transform.axismeld_axis_select', {'type': 'LEFTMOUSE', 'value': 'CLICK'}, None))
        self.assertIn(original[1][2]['items'][0], result[1][2]['items'])
        self.assertEqual(result[2], original[2])
        self.assertEqual(base, original)

    def test_global_shortcut_collision_rejects_only_bad_layer(self):
        base = [('Window', {'space_type': 'EMPTY'}, {'items': [
            ('wm.quit_blender', {'type': 'Q', 'value': 'PRESS', 'ctrl': True}, None)]})]
        result = resolve_profiles([
            ('studio', profile(**{'transform.move': {'type': 'T'}})),
            ('user', profile(**{'transform.move': {'type': 'Q', 'ctrl': True}})),
        ], validate=lambda candidate: validate_global_bindings(base, candidate))
        self.assertEqual(result.bindings['transform.move']['type'], 'T')
        self.assertIn('wm.quit_blender', result.diagnostics[0])

    def test_pencil_shelf_yields_only_the_stock_key_to_default_hotbox(self):
        event = {'type': 'SPACE', 'value': 'PRESS'}
        prop = {'properties': [('name', 'VIEW3D_AST_brush_gpencil_paint')]}
        op = 'wm.call_asset_shelf_popover'
        native = (op, event, prop)
        toggle = (op, dict(event, shift=True), prop)
        other = (op, event, {'properties': [('name', 'CUSTOM_AST_brush')]})
        name = 'Grease Pencil Draw Mode'
        base = [(name, {'space_type': 'EMPTY', 'region_type': 'WINDOW'}, {'items': [native, toggle, other]})]
        bindings = baseline_bindings()
        default = bindings['hotbox.open']
        for trigger in (default, dict(default, type='F20'), None):
            bindings['hotbox.open'] = trigger
            maps = generate_keymaps(base, bindings)
            items, = [data['items'] for km, _, data in maps if km == name]
            expected = (op, event, dict(prop, active=False)) if trigger == default else native
            self.assertEqual([x for x in items if x[0] == op], [expected, toggle, other])
            self.assertNotIn('active', prop)

    def test_default_playback_space_is_inactive_even_without_hotbox(self):
        native = ('screen.animation_play', {'type': 'SPACE', 'value': 'PRESS'}, None)
        others = [('screen.animation_play', {'type': 'SPACE', 'value': 'PRESS', 'ctrl': True}, None),
                  ('screen.animation_play', {'type': 'F20', 'value': 'PRESS'}, None)]
        base = [('Frames', {'space_type': 'EMPTY', 'region_type': 'WINDOW'},
                 {'items': [others[0], native, others[1]]})]
        original = copy.deepcopy(base)
        bindings = baseline_bindings()
        for trigger in (bindings['hotbox.open'], None):
            bindings['hotbox.open'] = trigger
            frames, = [data['items'] for name, _, data in generate_keymaps(base, bindings) if name == 'Frames']
            self.assertEqual(frames, [others[0], (*native[:2], {'active': False}), others[1]])
            self.assertEqual(base, original)

    def test_timeline_respects_playback_remap_disable_and_existing_owner(self):
        bindings = baseline_bindings()
        stock = bindings['time.play_pause']
        self.assertEqual((stock['type'], stock['alt'], stock['value']), ('V', True, 'PRESS'))
        remap = dict(stock, type='F19', alt=False)
        owner = ('wm.search_menu', remap, None)
        for key, existing, expected in ((stock, [], [stock]), (remap, [], [remap]),
                                        (None, [], []), (remap, [owner], [])):
            with self.subTest(key=key, existing=existing):
                bindings['time.play_pause'] = key
                base = [('Dopesheet', dict(space_type='DOPESHEET_EDITOR', region_type='WINDOW'),
                         {'items': existing})]
                items = generate_keymaps(base, bindings)[0][2]['items']
                playback = [event for op, event, props in items if op == 'action.axismeld_time_navigation'
                            and props['properties'] == [('command', 'PLAY')]]
                # Native timeline rows omit false modifiers. Compare the full effective chord.
                self.assertEqual([dict.fromkeys(('alt', 'ctrl', 'shift', 'oskey'), False) | event
                                  for event in playback], expected)
                if existing:
                    self.assertIn(owner, items)

    def test_only_original_frames_space_play_may_overlap_hotbox(self):
        frames = [('Frames', {'space_type': 'EMPTY', 'region_type': 'WINDOW'}, {'items': [
            ('screen.animation_play', {'type': 'SPACE', 'value': 'PRESS'}, None)]})]
        validate_global_bindings(frames, baseline_bindings())
        for changed, shifted in (
                ([('Frames', {'space_type': 'EMPTY', 'region_type': 'WINDOW'}, {'items': [
                    ('screen.animation_cancel', {'type': 'SPACE', 'value': 'PRESS'}, None)]})], False),
                ([('Screen', {'space_type': 'EMPTY', 'region_type': 'WINDOW'}, {'items': [
                    ('screen.animation_play', {'type': 'SPACE', 'value': 'PRESS'}, None)]})], False),
                ([('Frames', {'space_type': 'EMPTY', 'region_type': 'WINDOW'}, {'items': [
                    ('screen.animation_play', {'type': 'SPACE', 'value': 'PRESS', 'shift': True}, None)]})], True),
        ):
            with self.subTest(changed=changed):
                bindings = baseline_bindings()
                bindings['hotbox.open'] = {
                    'type': 'SPACE', 'value': 'PRESS', 'ctrl': False,
                    'shift': shifted, 'alt': False, 'oskey': False}
                with self.assertRaisesRegex(ValueError, 'global input conflict'):
                    validate_global_bindings(changed, bindings)

    def test_duplicate_json_key_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / 'user.json').write_text(
                '{"schema_version":1,"bindings":{"tool.select":null,"tool.select":{"type":"U"}}}')
            result = load_profiles(directory)
            self.assertEqual(result.bindings, baseline_bindings())
            self.assertIn('duplicate JSON key', result.diagnostics[0])

    def test_replaces_modeling_keys_but_preserves_other_editors_and_modal_maps(self):
        def km(name, space, items, **extra):
            return (name, {'space_type': space, 'region_type': 'WINDOW', **extra}, {'items': items})
        old = [('mesh.old', {'type': 'W', 'value': 'PRESS'}, None),
               ('mesh.wild', {'type': 'W', 'value': 'CLICK', 'any': True}, None),
               ('mesh.shift_w', {'type': 'W', 'value': 'PRESS', 'shift': True}, None),
               ('mesh.old_space', {'type': 'SPACE', 'value': 'PRESS'}, None)]
        base = [km('Mesh', 'EMPTY', old), km('Object Mode', 'EMPTY', []),
                km('3D View', 'VIEW_3D', []), km('Text', 'TEXT_EDITOR', old),
                km('Transform Modal Map', 'EMPTY', old, modal=True)]
        original = copy.deepcopy(base)
        bindings = resolve_profiles([('user', profile(**{'transform.move': {'type': 'T'}}))]).bindings
        generated = generate_keymaps(base, bindings)
        self.assertEqual(base, original)
        generated_by_name = {entry[0]: entry for entry in generated}
        self.assertEqual(generated_by_name['Text'], base[3])
        self.assertEqual(generated_by_name['Transform Modal Map'], base[4])
        hotbox = [entry for entry in generated if entry[0] == 'AxisMeld Hotbox']
        self.assertEqual(len(hotbox), 1)
        self.assertEqual(hotbox[0][1], {'space_type': 'VIEW_3D', 'region_type': 'WINDOW'})
        self.assertEqual(hotbox[0][2]['items'], [
            ('wm.axismeld_command', baseline_bindings()['hotbox.open'],
             {'properties': [('command', 'hotbox.open')]})])
        items = generated[0][2]['items']
        self.assertNotIn('mesh.old', [item[0] for item in items])
        self.assertNotIn('mesh.wild', [item[0] for item in items])
        self.assertNotIn('mesh.old_space', [item[0] for item in items])
        self.assertIn('mesh.shift_w', [item[0] for item in items])
        events = [event for op, event, data in items if op == 'wm.axismeld_command']
        self.assertTrue(any(event['type'] == 'T' for event in events))
        self.assertFalse(any(event['type'] == 'W' for event in events))

    def test_hotbox_map_is_not_duplicated_when_regenerating_generated_data(self):
        base = [('3D View', {'space_type': 'VIEW_3D', 'region_type': 'WINDOW'}, {'items': []})]
        once = generate_keymaps(base, baseline_bindings())
        twice = generate_keymaps(once, baseline_bindings())
        self.assertEqual(sum(name == 'AxisMeld Hotbox' for name, _args, _content in twice), 1)


class AddonConflictTest(unittest.TestCase):
    def test_view_wide_menu_and_panel_shortcuts_reach_sculpt_and_paint(self):
        for name in ('Sculpt', 'Sculpt Curves', 'Image Paint', 'Vertex Paint', 'Weight Paint',
                     'Paint Curve', 'Grease Pencil Sculpt Mode', '3D View Tool: Sculpt, Box Mask',
                     '3D View Tool: Paint Grease Pencil, Draw', 'Pose', 'Armature', 'Curve', 'Lattice'):
            for event, command in (({'type': 'F3'}, 'view.menu_set_rigging'),
                                   ({'type': 'SPACE', 'shift': True}, 'view.maximize_panel')):
                with self.subTest(name=name, event=event):
                    self.assertEqual(addon_conflicts(self.addon(name, event), baseline_bindings()),
                                     [f'Addon {name}: addon.example overlaps {command}'])

    def test_mode_and_tool_maps_do_not_gain_unrelated_commands(self):
        for name in ('Sculpt', 'Weight Paint', '3D View Tool: Sculpt, Box Mask',
                     '3D View Tool: Edit Armature, Roll', 'Grease Pencil Draw Mode', 'Grease Pencil Edit Mode'):
            for key in ('W', 'A', 'SPACE', 'F'):
                with self.subTest(name=name, key=key):
                    expected = []
                    if key == 'SPACE' and name in {
                            'Sculpt', '3D View Tool: Sculpt, Box Mask',
                            'Grease Pencil Draw Mode', 'Grease Pencil Edit Mode'}:
                        expected.append(f'Addon {name}: addon.example overlaps hotbox.open')
                    self.assertEqual(addon_conflicts(self.addon(name, {'type': key}), baseline_bindings()), expected)
        for name in ('Grease Pencil Draw Mode', 'Grease Pencil Edit Mode'):
            for event in (None, {'type': 'F20', 'value': 'PRESS'}):
                changed = {**baseline_bindings(), 'hotbox.open': event}
                for key in ('SPACE', 'F20'):
                    self.assertFalse(addon_conflicts(self.addon(name, {'type': key}), changed))
        for name in ('Curve', 'Lattice'):
            self.assertEqual(addon_conflicts(self.addon(name, {'type': 'SPACE'}), baseline_bindings()),
                             [f'Addon {name}: addon.example overlaps hotbox.open'])
        self.assertFalse(addon_conflicts(self.addon('3D View Tool: Edit Mesh, Bevel', {'type': 'P'}),
                                         baseline_bindings()))

    def test_conflicts_follow_the_actual_event_and_content_region(self):
        for attrs in ({'region_type': 'HEADER'}, {'space_type': 'IMAGE_EDITOR'}, {'is_modal': True}):
            addon = self.addon('3D View', {'type': 'F3'})
            vars(addon.keymaps[0]).update(attrs)
            self.assertFalse(addon_conflicts(addon, baseline_bindings()))
        for event in ({'type': 'F3', 'value': 'RELEASE'}, {'type': 'F3', 'hyper': True}):
            self.assertFalse(addon_conflicts(self.addon('Object Mode', event), baseline_bindings()))
        addon = self.addon('Sculpt', {'type': 'F16', 'value': 'ANY'})
        bindings = dict(baseline_bindings(), **{'view.menu_set_rigging': {'type': 'F16', 'value': 'PRESS'}})
        self.assertEqual(addon_conflicts(addon, bindings),
                         ['Addon Sculpt: addon.example overlaps view.menu_set_rigging'])
        addon.keymaps[0].keymap_items[0].active = False
        self.assertFalse(addon_conflicts(addon, bindings))

    def test_panel_shortcuts_report_overlapping_view_maps_only(self):
        for name in ('3D View Generic', '3D View', 'Object Mode', 'Mesh', 'Armature', 'Pose', 'Curve', 'Lattice'):
            item = self.addon(name, {'type': 'SPACE', 'shift': True})
            self.assertEqual(addon_conflicts(item, baseline_bindings()),
                             [f'Addon {name}: addon.example overlaps view.maximize_panel'])
        self.assertEqual(addon_conflicts(self.addon('Text', {'type': 'SPACE', 'ctrl': True}), baseline_bindings()), [])

    def test_armature_profiles_share_only_the_two_targeted_chords(self):
        for keymap in ('Armature', 'Pose', 'Mesh', 'Object Mode'):
            for shift, command in ((False, 'view.swap_attribute_channel'), (True, 'selection.select_all')):
                addon = self.addon(keymap, {'type': 'A', 'ctrl': True, 'shift': shift})
                self.assertEqual(addon_conflicts(addon, baseline_bindings()),
                                 [f'Addon {keymap}: addon.example overlaps {command}'])
        for keymap in ('Curve', 'Lattice', 'Weight Paint', 'Text'):
            self.assertFalse(addon_conflicts(self.addon(keymap, {'type': 'A', 'ctrl': True}), baseline_bindings()))
        self.assertFalse(addon_conflicts(self.addon('Pose', {'type': 'W'}), baseline_bindings()))

    def test_menu_set_reports_view_addons_without_changing_other_editors(self):
        addon = self.addon('3D View', {'type': 'F3'})
        before = copy.deepcopy(addon)
        self.assertEqual(addon_conflicts(addon, baseline_bindings()),
                         ['Addon 3D View: addon.example overlaps view.menu_set_rigging'])
        self.assertEqual(addon, before)
        for name in ('Image', 'File Browser'):
            self.assertEqual(addon_conflicts(self.addon(name, {'type': 'F2'}), baseline_bindings()), [])

    def addon(self, name, event):
        item = SimpleNamespace(idname='addon.example', active=True, any=False,
                               **{'ctrl': False, 'shift': False, 'alt': False, 'oskey': False,
                                  'value': 'PRESS', **event})
        return SimpleNamespace(keymaps=[SimpleNamespace(name=name, is_modal=False,
                                                       keymap_items=[item])])

    def test_pose_space_only_for_original_hotbox_profile(self):
        bindings = baseline_bindings()
        for name in ('Pose', '3D View Tool: Pose, Breakdowner'):
            addon = self.addon(name, {'type': 'SPACE'})
            self.assertEqual(addon_conflicts(addon, bindings),
                             [f'Addon {name}: addon.example overlaps hotbox.open'])
            for key in (None, {'type': 'F20', 'value': 'PRESS'}):
                changed = {**bindings, 'hotbox.open': key}
                self.assertFalse(addon_conflicts(addon, changed))
                self.assertFalse(addon_conflicts(self.addon(name, {'type': 'F20'}), changed))
        self.assertFalse(addon_conflicts(self.addon('Armature', {'type': 'SPACE'}), bindings))

    def test_component_conversion_does_not_conflict_in_object_mode(self):
        event = {'type': 'F9', 'ctrl': True}
        self.assertEqual(addon_conflicts(self.addon('Object Mode', event), baseline_bindings()), [])
        self.assertEqual(len(addon_conflicts(self.addon('Mesh', event), baseline_bindings())), 1)

    def test_object_parent_does_not_conflict_in_mesh_edit(self):
        event = {'type': 'P'}
        self.assertEqual(addon_conflicts(self.addon('Mesh', event), baseline_bindings()), [])
        self.assertEqual(len(addon_conflicts(self.addon('Object Mode', event), baseline_bindings())), 1)

    def test_shared_view_and_tool_maps_still_report_potential_overlap(self):
        for name in ('3D View', '3D View Generic', '3D View Tool: Select Box'):
            with self.subTest(name=name):
                self.assertTrue(addon_conflicts(self.addon(name, {'type': 'F9', 'ctrl': True}),
                                                baseline_bindings()))
        self.assertTrue(addon_conflicts(self.addon('Object Mode', {'type': 'F'}), baseline_bindings()))
        self.assertTrue(addon_conflicts(self.addon('Mesh', {'type': 'SPACE'}), baseline_bindings()))

    def test_alias_rebinding_and_addon_state_stay_intact(self):
        addon = self.addon('Mesh', {'type': 'Y', 'ctrl': True})
        before = copy.deepcopy(addon)
        self.assertTrue(addon_conflicts(addon, baseline_bindings()))
        bindings = dict(baseline_bindings(), **{'edit.redo': {'type': 'F20', 'value': 'PRESS'}})
        self.assertEqual(addon_conflicts(addon, bindings), [])
        self.assertEqual(addon, before)


class PoseSpaceDiagnosticsTest(unittest.TestCase):
    class Props(SimpleNamespace):
        def items(self):
            return vars(self).items()

    class Key(SimpleNamespace):
        def compare(self, other):
            return self.type == other.type and self.value == other.value and self.ctrl == other.ctrl

        def to_string(self):
            return self.type

    def setUp(self):
        def item(number, operator, **properties):
            return self.Key(id=number, idname=operator, properties=self.Props(**properties),
                            type='SPACE', value='PRESS', map_type='KEYBOARD', key_modifier='NONE',
                            any=False, ctrl=False, alt=False, shift=False, oskey=False, hyper=False,
                            active=True, repeat=False, is_user_defined=False, is_user_modified=False)

        def mapping(name, entry):
            return SimpleNamespace(name=name, keymap_items=[entry], is_modal=False,
                                   space_type='VIEW_3D' if name == 'AxisMeld Hotbox' else 'EMPTY',
                                   region_type='WINDOW', is_user_modified=False)

        self.play = item(17, 'screen.animation_play')
        self.play.active = False
        self.hotbox = item(6, 'wm.axismeld_command', command='hotbox.open')
        self.peer = item(42, 'wm.search_menu')
        self.frames = mapping('Frames', self.play)
        self.hotkeys = mapping('AxisMeld Hotbox', self.hotbox)
        self.pose = mapping('Pose', self.peer)
        self.configs = SimpleNamespace(
            active=SimpleNamespace(name='AxisMeld_Maya_2026', keymaps=copy.deepcopy([self.frames, self.hotkeys])),
            user=SimpleNamespace(keymaps=[self.frames, self.hotkeys, self.pose]),
            addon=SimpleNamespace(keymaps=[copy.deepcopy(self.pose)]))

    def conflicts(self):
        return [row for row in live_conflicts(self.configs) if row[2] == 'Pose']

    def test_live_pose_plugin_and_user_priority(self):
        original = copy.deepcopy(self.configs)
        for _ in range(2):
            self.assertEqual(self.conflicts(), [('SPACE', 'hotbox.open', 'Pose', 'wm.search_menu', True, False)])
        self.assertEqual(self.configs, original)
        self.configs.addon.keymaps.clear()
        self.assertEqual(self.conflicts(), [])
        self.pose.is_user_modified = self.peer.is_user_defined = True
        self.assertEqual(self.conflicts(), [('SPACE', 'hotbox.open', 'Pose', 'wm.search_menu', False, False)])
        self.peer.active = False
        self.assertEqual(self.conflicts(), [])

    def test_modified_or_missing_native_route(self):
        for index in (0, 1):
            for side in ('active', 'user'):
                for field, value in (('id', 93), ('active', index == 0), ('value', 'ANY'),
                                     ('ctrl', True), ('hyper', True), ('any', True),
                                     ('key_modifier', 'A'), ('repeat', True), ('type', 'F20')):
                    with self.subTest(index=index, side=side, field=field):
                        configs = copy.deepcopy(self.configs)
                        setattr(getattr(configs, side).keymaps[index].keymap_items[0], field, value)
                        self.assertFalse([row for row in live_conflicts(configs) if row[2] == 'Pose'])
            configs = copy.deepcopy(self.configs)
            configs.active.keymaps.pop(index)
            self.assertFalse(live_conflicts(configs))
        self.play.is_user_modified = True
        self.assertFalse(self.conflicts())
        self.play.is_user_modified = False
        self.hotbox.type = self.peer.type = self.configs.addon.keymaps[0].keymap_items[0].type = 'F20'
        self.assertFalse(self.conflicts())

    def test_nested_playback_properties_and_earlier_hotbox_match(self):
        for attr in ('reverse', 'sync'):
            for value in (True, False):
                setattr(self.play.properties, attr, value)
                self.assertFalse(self.conflicts())
                delattr(self.play.properties, attr)
                self.assertTrue(self.conflicts())
        other = copy.deepcopy(self.peer)
        self.hotkeys.keymap_items.insert(0, other)
        self.assertFalse(self.conflicts())
        other.ctrl = True
        self.assertTrue(self.conflicts())
        self.frames.region_type = 'HEADER'
        self.assertFalse(self.conflicts())


if __name__ == '__main__':
    unittest.main()
