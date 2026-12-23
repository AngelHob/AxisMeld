# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test audit failures against the real bundled keymap, not a miniature fixture."""
import ast
import copy
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / 'tools/utils/axismeld_input_audit.py'
sys.path.insert(0, str(ROOT / 'tests/python'))


class InputAuditTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not TOOL.exists():
            return
        spec = importlib.util.spec_from_file_location('axismeld_input_audit', TOOL)
        cls.audit = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.audit)

    def setUp(self):
        self.assertTrue(TOOL.is_file(), 'The current-input audit tool must exist')
        self.base = self.audit.load_base()
        self.generated = self.audit.generate_keymaps(self.base, self.audit.baseline_bindings())

    def report(self):
        return self.audit.build_report(base=self.base, generated=self.generated)

    def test_panel_shortcuts_match_source_and_keep_every_other_space_event(self):
        report = self.report()
        expected = {'view.maximize_panel': ('Shift+Space', 'ToggleZoomInMode'),
                    'view.focus_panel': ('Ctrl+Space', 'ToggleFullScreenMode')}
        for command, (label, identity) in expected.items():
            row, = [r for r in report['bindings'] if r['command'] == command]
            self.assertEqual(row['input'], label)
            self.assertEqual(row['reference_comparison'], 'same_event_definition')
            self.assertEqual(row['references'][0]['identity'], identity)
            self.assertEqual(row['placements'], ['3D View Generic'])
            self.assertEqual(row['placement_details'][0]['operator'], 'view3d.axismeld_panel_display')
        def native_space(maps):
            return [(name, args, item) for name, args, content in maps for item in content['items']
                    if item[1]['type'] == 'SPACE' and '.axismeld_' not in item[0]]
        # These two plain-Space actions keep their row and properties for user overrides.
        # The hotbox owns the default press. All other Space bindings must be identical.
        original = native_space(self.base)
        window = {'space_type': 'EMPTY', 'region_type': 'WINDOW'}
        press = {'type': 'SPACE', 'value': 'PRESS'}
        for name, operator, properties in (
                ('Frames', 'screen.animation_play', None),
                ('Grease Pencil Draw Mode', 'wm.call_asset_shelf_popover',
                 {'properties': [('name', 'VIEW3D_AST_brush_gpencil_paint')]})):
            row = (name, window, (operator, press, properties))
            self.assertEqual(original.count(row), 1)
            original[original.index(row)] = (name, window, (operator, press, dict(properties or {}, active=False)))
        self.assertEqual(original, native_space(self.generated))
        generic = next(c['items'] for n, _, c in self.generated if n == '3D View Generic')
        self.assertEqual({self.audit.command_id(i) for i in generic[:2]}, set(expected))
        self.assertEqual(generic[2:], next(c['items'] for n, _, c in self.base if n == '3D View Generic'))
        hotbox = next(c['items'] for n, _, c in self.generated if n == 'AxisMeld Hotbox')
        self.assertEqual([self.audit.command_id(i) for i in hotbox], ['hotbox.open'])
        source = (ROOT / 'scripts/startup/bl_ui/space_view3d.py').read_text(encoding='utf-8')
        view = next(c for c in ast.parse(source).body if isinstance(c, ast.ClassDef) and c.name == 'VIEW3D_MT_view')
        self.assertIn("layout.prop(view, 'show_region_asset_shelf')", ast.unparse(view))

    def test_early_asset_shelf_or_wrong_panel_operator_fails_audit(self):
        generic = next(c['items'] for n, _, c in self.generated if n == '3D View Generic')
        generic.insert(0, generic.pop(next(i for i, item in enumerate(generic)
                                          if item[0] == 'wm.context_toggle' and item[1]['type'] == 'SPACE')))
        self.assertTrue(any('3D View Generic' in e for e in self.report()['errors']))
        index = next(i for i, item in enumerate(generic) if self.audit.command_id(item) == 'view.focus_panel')
        generic[index] = ('wm.axismeld_command', *generic[index][1:])
        self.assertTrue(any('operator' in e and 'view.focus_panel' in e for e in self.report()['errors']))

    def test_attribute_and_select_chords_are_confined_to_supported_mode_maps(self):
        targets = ['Armature', 'Mesh', 'Object Mode', 'Pose']
        controls = ['Curve', 'Lattice']
        report = self.report()
        for command, label in (('view.swap_attribute_channel', 'Ctrl+A'), ('selection.select_all', 'Ctrl+Shift+A')):
            row, = [r for r in report['bindings'] if r['command'] == command]
            self.assertEqual(row['input'], label)
            expected_maps = sorted(targets + controls) if command == 'selection.select_all' else targets
            self.assertEqual(row['placements'], expected_maps)
            self.assertEqual(row['reference_comparison'], 'same_event_definition')
            for item in row['placement_details']:
                expected = ('ui.axismeld_swap_attribute_channel' if command.startswith('view.') else
                            'view3d.axismeld_control_select' if item['map'] in controls else
                            'pose.axismeld_select_all_bones' if item['map'] in {'Armature', 'Pose'} else 'wm.axismeld_command')
                self.assertEqual(item['operator'], expected)
                self.assertEqual(item['context'], {'space_type': 'EMPTY', 'region_type': 'WINDOW'})
        def chords(data):
            return [(name, item) for name, _, content in data if name not in targets for item in content['items']
                    if item[1]['type'] == 'A' and item[1].get('ctrl') and item[0] != 'view3d.axismeld_control_select']
        self.assertEqual(chords(self.generated), chords(self.base))
        for name in controls:
            items = next(c['items'] for n, _, c in self.generated if n == name)
            index = next(i for i, item in enumerate(items) if self.audit.command_id(item) == 'selection.select_all')
            self.assertEqual(items[index + 1], (name.lower() + '.select_all',
                                               dict(type='A', value='PRESS', ctrl=True, shift=True),
                                               {'properties': [('action', 'DESELECT')]}))
        native_pose = next(c['items'] for n, _, c in self.base if n == 'Pose')
        pose = next(c['items'] for n, _, c in self.generated if n == 'Pose')
        self.assertEqual(pose[10:-1], native_pose)
        self.assertEqual(self.audit.command_id(pose[-1]), 'selection.invert')
        self.assertEqual({item[0] for item in pose[:2]}, {'ui.axismeld_swap_attribute_channel', 'pose.axismeld_select_all_bones'})

    def test_pose_fallback_order_and_extra_armature_changes_fail_audit(self):
        pose = next(c['items'] for n, _, c in self.generated if n == 'Pose')
        native = next(item for item in pose if item[0] == 'pose.select_all' and not item[1].get('shift'))
        pose.remove(native)
        pose.insert(0, native)
        armature = next(c['items'] for n, _, c in self.generated if n == 'Armature')
        armature.append(('wm.other', {'type': 'F21', 'value': 'PRESS'}, None))
        errors = self.report()['errors']
        self.assertTrue(any('Pose' in error for error in errors), errors)
        self.assertTrue(any('Armature' in error for error in errors), errors)

    def test_profile_releases_both_original_inputs_when_rebound_or_disabled(self):
        bindings = self.audit.baseline_bindings()
        bindings['view.swap_attribute_channel'] = {'type': 'F13', 'value': 'PRESS'}
        bindings['selection.select_all'] = None
        generated = self.audit.generate_keymaps(self.base, bindings)
        for name in ('Object Mode', 'Mesh', 'Armature', 'Pose'):
            original = next(c['items'] for n, _, c in self.base if n == name)
            original = [item for item in original if item[1]['type'] == 'A' and item[1].get('ctrl')]
            self.assertEqual(len(original), 2)
            for maps in (generated, self.audit.generate_keymaps(generated, bindings)):
                items = next(c['items'] for n, _, c in maps if n == name)
                self.assertEqual([item for item in items if item[1]['type'] == 'A' and item[1].get('ctrl')], original)
                self.assertEqual([item[1] for item in items if self.audit.command_id(item) == 'view.swap_attribute_channel'],
                                 [bindings['view.swap_attribute_channel']])
                self.assertFalse(any(self.audit.command_id(item) == 'selection.select_all' for item in items))

    def test_menu_sets_replace_only_the_four_old_views_and_have_vendor_evidence(self):
        report = self.report()
        rows = [r for r in report['bindings'] if r['command'].startswith('view.menu_set_')]
        self.assertEqual(len(rows), 5)
        for n, action in enumerate(('Modeling', 'Rigging', 'Animation', 'Dynamics', 'Rendering'), 2):
            row = next(r for r in rows if r['input'] == f'F{n}')
            self.assertEqual(row['placements'], ['3D View'])
            item, = row['placement_details']
            self.assertEqual(item['operator'], 'wm.axismeld_menu_set')
            self.assertEqual(item['context'], {'space_type': 'VIEW_3D', 'region_type': 'WINDOW'})
            self.assertEqual(row['reference_comparison'], 'same_event_definition')
            reference, = row['references']
            self.assertEqual(reference['identity'], 'Show' + action + 'UI')
            self.assertTrue(any(s.startswith('hotkeys:') for s in reference['inputs'][0]['source']))
        def function_keys(data):
            return [(name, item) for name, _, content in data for item in content['items']
                    if item[1]['type'] in {'F1', 'F2', 'F3', 'F4', 'F5', 'F6'} and '.axismeld_' not in item[0]]
        displaced = [(name, item) for name, item in function_keys(self.base)
                     if name == '3D View' and item[1] in ({'type': f'F{n}', 'value': 'PRESS'} for n in range(2, 7))]
        self.assertEqual({item[1]['type'] for _, item in displaced}, {'F2', 'F3', 'F4', 'F5'})
        self.assertEqual(function_keys(self.generated), [row for row in function_keys(self.base) if row not in displaced])

    def test_menu_set_rebind_and_disable_return_the_original_view_inputs(self):
        bindings = self.audit.baseline_bindings()
        bindings['view.menu_set_modeling'] = {'type': 'F13', 'value': 'PRESS', 'shift': True}
        bindings['view.menu_set_rigging'] = None
        generated = self.audit.generate_keymaps(self.base, bindings)
        for data in (generated, self.audit.generate_keymaps(generated, bindings)):
            items = next(c['items'] for name, _, c in data if name == '3D View')
            self.assertEqual([item[1] for item in items if self.audit.command_id(item) == 'view.menu_set_modeling'],
                             [bindings['view.menu_set_modeling']])
            self.assertFalse(any(self.audit.command_id(item) == 'view.menu_set_rigging' for item in items))
            for key, axis in (('F2', 'RIGHT'), ('F3', 'TOP')):
                self.assertIn(('view3d.view_axis', {'type': key, 'value': 'PRESS'},
                               {'properties': [('type', axis)]}), items)

    def test_menu_set_wrong_operator_or_surviving_view_collision_is_an_error(self):
        items = next(c['items'] for name, _, c in self.generated if name == '3D View')
        rigging = next(i for i in items if self.audit.command_id(i) == 'view.menu_set_rigging')
        items[items.index(rigging)] = ('wm.axismeld_command', *rigging[1:])
        self.assertTrue(any('operator' in error and 'view.menu_set_rigging' in error for error in self.report()['errors']))
        items.append(('view3d.view_camera', {'type': 'F4', 'value': 'PRESS'}, None))
        self.assertTrue(any('view3d.view_camera' in error and 'F4' in error for error in self.report()['errors']))

    def test_native_view_menu_entries_remain_reachable_with_original_parameters(self):
        from axismeld_native_modeling_groups_test import Layout
        source = (ROOT / 'scripts/startup/bl_ui/space_view3d.py').read_text(encoding='utf-8')
        classes = {c.name: c for c in ast.parse(source).body if isinstance(c, ast.ClassDef)}
        view = classes['VIEW3D_MT_view']
        for host, expected in (
                ('VIEW3D_MT_view_viewpoint', [('view3d.view_axis', {'type': 'RIGHT'}),
                                             ('view3d.view_axis', {'type': 'TOP'}), ('view3d.view_camera', {})]),
                ('VIEW3D_MT_view_navigation', [('view3d.view_orbit', {'type': 'ORBITRIGHT', 'angle': 3.141592653589793})])):
            self.assertTrue(any(isinstance(n, ast.Call) and ast.unparse(n.func) == 'layout.menu'
                                and n.args and ast.unparse(n.args[0]) == repr(host) for n in ast.walk(view)))
            fn = next(n for n in classes[host].body if isinstance(n, ast.FunctionDef) and n.name == 'draw')
            env = dict(i18n_contexts=SimpleNamespace(editor_view3d='View3D'))
            exec(compile(ast.Module([fn], []), host, 'exec'), env)
            layout = Layout()
            env['draw'](SimpleNamespace(layout=layout), None)
            calls = [(row[1], row[3]) for row in layout.log if row[0] == 'operator']
            for item in expected:
                self.assertIn(item, calls)

    def test_real_generation_preserves_source_and_has_all_aliases(self):
        before = copy.deepcopy(self.base)
        report = self.report()
        self.assertEqual(report['errors'], [])
        self.assertEqual(self.base, before)
        rows = report['bindings']
        self.assertEqual(len(rows), len(list(self.audit.binding_events(self.audit.baseline_bindings()))))
        redo = [r for r in rows if r['command'] == 'edit.redo']
        self.assertEqual({r['input'] for r in redo}, {'Shift+Z', 'Ctrl+Y'})
        self.assertTrue(all(r['placements'] and r['references'] for r in rows))
        self.assertEqual(report['verification']['manual'], 'not_reassessed')

    def test_reapplying_preset_does_not_grow_or_reorder_keymaps(self):
        current = self.generated
        for _ in range(2):
            current = self.audit.generate_keymaps(current, self.audit.baseline_bindings())
            self.assertEqual(current, self.generated)

    def test_existing_duplicate_cut_templates_are_repaired_in_one_pass(self):
        previous = copy.deepcopy(self.generated)
        for name, _, content in previous:
            if name in {'3D View', 'Dopesheet'}:
                cuts = [item for item in content['items'] if item[0].endswith('_camera_cut')]
                self.assertEqual(len(cuts), 2)
                content['items'].extend(cuts * 3)
        self.assertEqual(self.audit.generate_keymaps(previous, self.audit.baseline_bindings()), self.generated)

    def test_reapplication_preserves_camera_cut_overrides(self):
        for name in ('Dopesheet', '3D View'):
            items = next(c['items'] for n, _, c in self.generated if n == name)
            for i, (operator, event, data) in enumerate(items):
                if operator == 'anim.axismeld_next_camera_cut':
                    items[i] = (operator, dict(event, type='F19'), data)
                elif operator == 'anim.axismeld_previous_camera_cut':
                    items[i] = (operator, event, {'active': True})
        result = self.audit.generate_keymaps(self.generated, self.audit.baseline_bindings())
        for name in ('Dopesheet', '3D View'):
            def cuts(maps):
                return [r for n, _, c in maps if n == name for r in c['items'] if r[0].endswith('_camera_cut')]
            self.assertEqual(len(cuts(result)), 2)
            self.assertEqual(cuts(result), cuts(self.generated))

    def test_component_pivot_preserves_annotations_rebinds_and_conflicts(self):
        command = 'transform.edit_pivot'
        annotation = ('wm.tool_set_by_id', {'type': 'D', 'value': 'PRESS'},
                      {'properties': [('name', 'builtin.annotate'), ('cycle', True)]})
        bindings = self.audit.baseline_bindings()
        original = bindings[command]
        mesh = next(c['items'] for n, _, c in self.base if n == 'Mesh')

        def check(expected):
            result = self.audit.generate_keymaps(self.base, bindings)
            items = next(c['items'] for n, _, c in result if n == 'Mesh')
            actions = [row for row in items if self.audit.command_id(row) == command]
            self.assertEqual(actions, [('view3d.axismeld_component_pivot', expected, None)] if expected else [])
            self.assertEqual(items.count(annotation), int(annotation in mesh))
            if expected == original and annotation in mesh:
                self.assertLess(items.index(actions[0]), items.index(annotation))
            self.assertEqual(sum(self.audit.command_id(row) == 'transform.toggle_pivot' for row in items), 1)

        self.assertIn(annotation, mesh)
        check(original)
        bindings[command] = None
        check(None)
        bindings[command] = {'type': 'F19', 'value': 'PRESS'}
        check(bindings[command])
        bindings[command] = original
        mesh.append(('wm.custom', {'type': 'D', 'value': 'PRESS'}, None))
        check(None)
        mesh.pop()
        mesh.remove(annotation)
        check(original)
        mesh.append((*annotation[:2], {'properties': [('name', 'builtin.annotate')]}))
        check(None)

    def test_held_options_repeat_and_inactive_slots_are_checked(self):
        rows = {n: c['items'] for n, _, c in self.generated}
        mesh_k = next(row for row in rows['Mesh'] if row[0] == 'anim.axismeld_virtual_time')
        mesh_k[2]['properties'][0] = ('fallback', 'NONE')
        held = next(row for row in rows['Object Mode'] if row[0] == 'anim.axismeld_camera_frame_drag')
        held[2]['properties'][0] = ('held', False)
        step = next(row for row in rows['3D View'] if self.audit.command_id(row) == 'time.next_key')
        del step[1]['repeat']
        inactive = next(row for row in rows['Object Mode'] if self.audit.command_id(row) == 'view.select_camera')
        inactive[2]['active'] = True
        rows['Dopesheet'].pop()
        errors = self.report()['errors']
        for fragment in ('time.virtual_slider', 'view.camera_pan_zoom', 'time.next_key', 'view.select_camera', 'Dopesheet'):
            self.assertTrue(any(fragment in msg for msg in errors), errors)

    def test_native_sculpt_only_adds_guarded_return_from_surface_conversion(self):
        native = next(c['items'] for name, _, c in self.base if name == 'Sculpt')
        sculpt = next(c['items'] for name, _, c in self.generated if name == 'Sculpt')
        self.assertEqual([item for item in sculpt if item[0] != 'view3d.axismeld_return_tool'], native)
        self.assertEqual([e['type'] for op, e, _ in sculpt if op == 'view3d.axismeld_return_tool'], list('QWER'))

    def test_adjacent_editor_native_actions_and_map_identities_are_protected(self):
        for name in ('Outliner', 'Sculpt', 'Image', 'Graph Editor', 'Node Editor'):
            items = next(c['items'] for n, _, c in self.generated if n == name)
            items[0], items[1] = items[1], items[0]
        self.generated.append(copy.deepcopy(next(row for row in self.generated if row[0] == 'Frames')))
        self.generated.append(('Other', {'space_type': 'EMPTY', 'region_type': 'WINDOW'}, {'items': []}))
        errors = self.report()['errors']
        for name in ('Outliner', 'Sculpt', 'Image', 'Graph Editor', 'Node Editor', 'Frames', 'Other'):
            self.assertTrue(any(name in msg for msg in errors), errors)

    def test_conditional_brush_binding_is_not_an_unconditional_match(self):
        report = self.report()
        soft, = [row for row in report['bindings'] if row['command'] == 'selection.soft']
        self.assertEqual(soft['reference_comparison'], 'conditional_binding')
        reference, = soft['references']
        self.assertEqual({branch['PRESS'] for branch in reference['branches']},
                         {'dR_softSelStickyPress', 'ModifyUpperRadiusPress'})
        self.assertTrue(all(branch['RELEASE'] for branch in reference['branches']))
        proxy, = [row for row in report['bindings'] if row['command'] == 'mesh.smooth_proxy.options']
        self.assertEqual(proxy['references'][0]['identity'], 'SmoothProxy')
        self.assertIn('SmoothProxyOptions', proxy['references'][0]['notes'])
        for row in report['inactive']:
            self.assertIs(row['properties']['active'], False)
        self.assertEqual(len(report['inactive']), 17)

    def test_missing_binding_is_an_error(self):
        mesh = next(c for n, a, c in self.generated if n == 'Mesh')
        mesh['items'] = [i for i in mesh['items'] if self.audit.command_id(i) != 'transform.move']
        self.assertTrue(any('transform.move' in e and 'Mesh' in e for e in self.report()['errors']))

    def test_duplicate_binding_is_an_error(self):
        mesh = next(c for n, a, c in self.generated if n == 'Mesh')
        mesh['items'].append(copy.deepcopy(next(i for i in mesh['items']
                                             if self.audit.command_id(i) == 'transform.move')))
        self.assertTrue(any('transform.move' in e and 'duplicate' in e for e in self.report()['errors']))

    def test_wrong_editor_is_not_reported_as_success(self):
        mesh = next(c for n, a, c in self.generated if n == 'Mesh')
        item = copy.deepcopy(next(i for i in mesh['items'] if self.audit.command_id(i) == 'transform.move'))
        text = next(c for n, a, c in self.generated if n == 'Text')
        text['items'].append(item)
        errors = self.report()['errors']
        self.assertTrue(any('unexpected' in e and 'Text' in e for e in errors))
        self.assertTrue(any('protected' in e and 'Text' in e for e in errors))

    def test_reserved_keys_and_inherited_items_remain_separate(self):
        report = self.report()
        self.assertEqual({r['key'] for r in report['reserved']}, set(self.audit.RESERVED_KEYS))
        self.assertTrue(all(r['status'] in {'reserved_not_implemented', 'native_modal_owned_not_global_binding'}
                            for r in report['reserved']))
        self.assertEqual({r['input'] for r in report['native_modal_inputs']}, {'X', 'V', 'J'})
        self.assertTrue(report['inherited'])
        self.assertTrue(all(r['status'] == 'native_inherited_not_maya_verified'
                            for r in report['inherited']))

    def test_manipulator_inputs_are_owned_not_native_inheritance(self):
        report = self.report()
        self.assertFalse(any('.axismeld_' in r['operator'] for r in report['inherited']))
        self.assertIn('owned_auxiliary', report)
        items = [row for row in report['owned_auxiliary'] if row['operator'].startswith('transform.axismeld_axis_')]
        self.assertEqual({row['map'] for row in report['owned_auxiliary'] if row['operator'] == 'transform.axismeld_edge_drag'},
                         {'3D View Tool: ' + tool for tool in ('Move', 'Rotate', 'Scale')})
        self.assertEqual(len(items), 7)
        self.assertEqual({r['operator'] for r in items},
                         {'transform.axismeld_axis_select', 'transform.axismeld_axis_drag', 'transform.axismeld_axis_clear'})
        self.assertTrue(any(r['map'] == 'Generic Gizmo Maybe Drag' for r in items))

    def test_timeline_native_order_and_all_operator_parameters_are_protected(self):
        report = self.report()
        self.assertEqual(report['errors'], [])
        rows = [row for row in report['owned_auxiliary'] if row['operator'].startswith('action.axismeld_')]
        self.assertEqual([row['map'] for row in rows].count('Time Scrub'), 3)
        self.assertEqual([row['map'] for row in rows].count('Dopesheet'), 14)
        self.assertEqual([r['operator'] for r in report['inactive'] if r['map'] == 'Dopesheet'],
                         ['anim.axismeld_previous_camera_cut', 'anim.axismeld_next_camera_cut'])
        scrub = next(km[2]['items'] for km in self.generated if km[0] == 'Time Scrub')
        self.assertEqual(scrub[1][0], 'anim.change_frame')
        scrub[1], scrub[0] = scrub[0], scrub[1]
        sheet = next(km[2]['items'] for km in self.generated if km[0] == 'Dopesheet')
        start = next(item for item in sheet if item[0] == 'action.axismeld_time_navigation' and
                     item[2]['properties'] == [('command', 'START')])
        start[2]['properties'] = [('command', 'PLAY')]
        errors = self.report()['errors']
        for name in ('Time Scrub', 'Dopesheet'):
            self.assertTrue(any('timeline map' in e and name in e for e in errors))

    def test_wrong_region_changes_report_and_is_an_error(self):
        before = self.report()
        _name, args, _content = next(km for km in self.generated if km[0] == 'AxisMeld Hotbox')
        args['region_type'] = 'HEADER'
        report = self.report()
        self.assertTrue(before != report, 'Region changes must alter the audit snapshot')
        self.assertTrue(any('context' in e and 'AxisMeld Hotbox' in e for e in report['errors']))

    def test_execution_property_change_is_not_invisible(self):
        before = self.report()
        mesh = next(c for n, a, c in self.generated if n == 'Mesh')
        item = next(i for i in mesh['items'] if self.audit.command_id(i) == 'transform.move')
        item[2]['properties'].append(('unexpected', True))
        report = self.report()
        self.assertTrue(before != report, 'Operator property changes must alter the audit snapshot')
        self.assertTrue(any('properties' in e for e in report['errors']))

    def test_reference_default_change_remains_visible(self):
        references = copy.deepcopy(self.audit.load_reference())
        item = next(r for r in references['maya_actions'] if 'selection.invert' in r.get('commands', ()))
        item['maya_default_inputs'] = [{'input': 'Ctrl+Shift+F12', 'source': 'test-reference'}]
        report = self.audit.build_report(base=self.base, generated=self.generated, reference=references)
        row = next(r for r in report['bindings'] if r['command'] == 'selection.invert')
        self.assertIn('Ctrl+Shift+F12', str(row['references']))
        self.assertNotEqual(row['reference_comparison'], 'same_notation')

    def test_prose_references_and_punctuation_have_structured_sources(self):
        report = self.report()
        self.assertFalse(any(row['reference_comparison'] in {
            'prose_reference_review', 'review_notation_or_difference'} for row in report['bindings']))
        grow = next(row for row in report['bindings'] if row['command'] == 'selection.grow')
        self.assertEqual(grow['reference_comparison'], 'same_event_definition')
        self.assertIn('hotkeys:300', str(grow['references']))
        frame = next(row for row in report['bindings'] if row['command'] == 'view.frame_all')
        self.assertIn('History Operations', str(frame['references']))
        self.assertEqual(report['verification']['manual'], 'not_reassessed')

    def test_structured_reference_checks_event_value_and_modifiers(self):
        self.assertTrue(hasattr(self.audit, 'load_input_reference'))
        reference = self.audit.load_input_reference()
        grow = next(row for row in reference['maya_actions'] if 'selection.grow' in row['commands'])
        grow['inputs'][0]['event']['value'] = 'RELEASE'
        report = self.audit.build_report(base=self.base, generated=self.generated, input_reference=reference)
        row = next(row for row in report['bindings'] if row['command'] == 'selection.grow')
        self.assertEqual(row['reference_comparison'], 'event_definition_difference')
        grow['inputs'][0]['event'].update(value='PRESS', ctrl=True)
        report = self.audit.build_report(base=self.base, generated=self.generated, input_reference=reference)
        row = next(row for row in report['bindings'] if row['command'] == 'selection.grow')
        self.assertEqual(row['reference_comparison'], 'event_definition_difference')

    def test_reserved_reasons_and_native_ownership_are_explicit(self):
        report = self.report()
        self.assertTrue(all(row.get('reason') and row.get('scope') for row in report['reserved']))
        curve = next(row for row in report['reserved'] if row['key'] == 'C')
        self.assertEqual(curve['scope'], 'deferred_capability')
        self.assertTrue(all('ownership' in row for row in report['removed']))
        self.assertIn('native_boundaries', report)

    def test_deterministic_output_and_no_fake_human_result(self):
        first, second = self.report(), self.report()
        self.assertEqual(first, second)
        md = self.audit.render_markdown(first)
        self.assertIn('not_reassessed', md)
        self.assertIn('Ctrl+Y', md)
        self.assertNotIn(str(ROOT), md)
        self.assertNotIn('C:/Program Files', str(first))

    def test_full_native_properties_are_json_serializable(self):
        report = self.report()
        encoded = json.dumps(report, ensure_ascii=False, sort_keys=True)
        self.assertEqual(json.loads(encoded), report)
        # Native enum-flag properties must keep their values, not stringify a set.
        item = ('mesh.test_enum_flags', {'type': 'F20', 'value': 'PRESS'},
                {'properties': [('flags', {'FACE', 'EDGE'})]})
        mesh = next(c for n, a, c in self.generated if n == 'Mesh')
        mesh['items'].append(item)
        record = next(r for r in self.report()['inherited'] if r['operator'] == item[0])
        self.assertEqual(record['properties'], {'properties': [['flags', ['EDGE', 'FACE']]]})

    def test_python_loader_does_not_leave_fake_bpy_modules(self):
        before = {k: v for k, v in sys.modules.items() if k in {'bpy', 'bpy.utils'}}
        self.audit.load_base()
        after = {k: v for k, v in sys.modules.items() if k in {'bpy', 'bpy.utils'}}
        self.assertEqual(before, after)


if __name__ == '__main__':
    unittest.main()
