# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent binding decisions from the Maya menu review, plus whole-tree contracts."""
from collections import defaultdict
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / 'scripts/modules'))
from axismeld.maya_menu_catalog import _binding
from axismeld.modeling_registry import SPECS
from axismeld_expected_hotbox import CREATE_OPTIONS, HOTBOX_LABELS, UV, WINDOWS
from axismeld_expected_modeling_labels import ADAPTED_ROWS

# Deliberately independent of the binder's preferred/unavailable constants.
EXPECTED_PREFERRED = {
    'SelectSimilar': 'selection.similar',
    'SearchAndReplaceNames': 'modify.search_replace_names',
    'PrefixHierarchyNames': 'modify.prefix_hierarchy_names',
    'PolyRemesh': 'mesh.remesh_surface',
    'FlipTriangleEdge': 'mesh.flip_triangle_edge',
    'DetachComponent': 'mesh.detach_components',
    'DeletePolyElements': 'mesh.delete_edge_vertex',
    'SeparatePolygon': 'mesh.separate_shells',
    'OpenCloseSurfaces': 'surface.choose_open_close',
    'FillHole': 'mesh.fill_holes',
    'ReducePolygon': 'mesh.reduce_modifier',
    'SmoothPolygon': 'mesh.subdivision_modifier',
    'PolyExtrude': 'mesh.extrude_region',
    'PolyMerge': 'mesh.merge_distance',
    'ConnectComponents': 'mesh.connect_path',
    'AveragePolygonNormals': 'normals.average_custom',
    'PolygonNormalEditTool': 'normals.rotate',
    'SetVertexNormal': 'normals.set_vector',
    'TransferAttributes': 'mesh.transfer_attributes',
    'CleanupPolygon': 'mesh.cleanup_selection',
    'SplitMeshWithProjectedCurve': 'mesh.split_projected_copy',
    'EnterConnectTool': 'tool.mesh_connect',
    'PolyCreaseTool': 'tool.mesh_crease',
    'UnsmoothPolygon': 'mesh.object_unsmooth',
}
EXPECTED_CONTEXT_OPTIONS = {'PolyRemeshOptions'}
EXPECTED_SINGLETONS = {
    'ReorderRotationDialog': 'transform.reorder_rotation',
    'PolygonSelectionConstraints': 'select.polygon_filter',
    'EditMembershipTool': 'deform.edit_members',
    'DuplicateCurve': 'curve.duplicate_surface_curves',
}
EXPECTED_CORE_SELECTION = {
    'SelectNone': 'selection.clear', 'SelectToggleMode': 'selection.toggle_component',
    'GrowPolygonSelectionRegion': 'selection.grow',
    'ShrinkPolygonSelectionRegion': 'selection.shrink',
}
EXPECTED_ROOTS = (
    'common.file', 'common.edit', 'common.create', 'common.select', 'common.modify',
    'common.display', 'common.windows', 'pane.view', 'pane.shading', 'pane.lighting',
    'pane.show', 'pane.renderer', 'pane.panels', 'modeling.mesh', 'modeling.edit_mesh',
    'modeling.mesh_tools', 'modeling.mesh_display', 'modeling.curves',
    'modeling.surfaces', 'modeling.deform', 'modeling.uv', 'modeling.generate',
)


def candidates():
    result = defaultdict(list)
    for spec in SPECS.values():
        for rtc in spec.maya:
            result[rtc].append(spec.id)
    return result


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node['children'])


class BindingDecisionTest(unittest.TestCase):
    def test_scene_assembly_populates_the_empty_capture_with_distinct_options(self):
        from axismeld import hotbox_catalog, hotbox_runtime
        snapshot = hotbox_runtime.make_snapshot(generation=1)
        roots = list(walk(hotbox_catalog.default_catalog()))
        branch, = (row for row in roots if row['id'] == 'maya.common.create.scene_assembly')
        self.assertTrue(branch['enabled'])
        instance, definition = branch['children']
        self.assertEqual((instance['command'], definition['command']),
                         ('object.assembly_reference', 'object.assembly_definition'))
        self.assertEqual(instance['children'], [])
        options, = definition['children']
        self.assertEqual(options['command'], 'object.assembly_definition.options')
        self.assertEqual(options['id'], definition['id'] + '.options')
        self.assertIn(options['id'], hotbox_runtime.serialize_snapshot(snapshot))

    def test_review_explicitly_covers_all_current_ambiguities(self):
        ambiguous = {rtc for rtc, commands in candidates().items() if len(commands) > 1}
        self.assertEqual(len(EXPECTED_PREFERRED), 24)
        self.assertEqual(len(EXPECTED_CONTEXT_OPTIONS), 1)
        self.assertEqual(ambiguous, set(EXPECTED_PREFERRED) | EXPECTED_CONTEXT_OPTIONS)

    def test_preferred_binding_is_independent_of_candidate_order(self):
        original = candidates()
        reversed_candidates = {rtc: list(reversed(ids)) for rtc, ids in original.items()}
        for rtc, expected in EXPECTED_PREFERRED.items():
            for ordering in (original, reversed_candidates):
                with self.subTest(rtc=rtc, ordering=ordering[rtc]):
                    actual, reason = _binding({'maya_command': rtc}, 'modeling.mesh', ordering)
                    self.assertEqual(actual, expected)
                    self.assertTrue(reason, 'An adapted Maya label needs an honest difference')

    def test_context_options_require_their_body_to_resolve_ambiguity(self):
        rtc = 'PolyRemeshOptions'
        expected = ['mesh.remesh_faces.options', 'mesh.remesh_surface.options']
        self.assertCountEqual(candidates()[rtc], expected)
        for ids in (expected, expected[::-1], []):
            with self.subTest(ids=ids):
                command, reason = _binding({'maya_command': rtc}, 'modeling.mesh', {rtc: ids})
                self.assertEqual(command, '')
                self.assertTrue(reason)

    def test_single_candidate_is_not_permission_to_replace_a_different_dialog(self):
        for rtc, wrong in (('SnapPointToPoint', 'snap.two_points'), ('DuplicateSpecial', 'mesh.combine')):
            command, reason = _binding({'maya_command': rtc}, 'common.modify', {rtc: [wrong]})
            self.assertEqual(command, '')
            self.assertTrue(reason)

    def test_reviewed_singletons_keep_the_exact_adapter(self):
        declared = candidates()
        for rtc, expected in EXPECTED_SINGLETONS.items():
            with self.subTest(rtc=rtc):
                self.assertEqual(declared[rtc], [expected])
                command, reason = _binding({'maya_command': rtc}, 'common.modify', declared)
                self.assertEqual(command, expected)
                self.assertTrue(reason)

    def test_existing_core_selection_actions_keep_their_exact_maya_entry(self):
        for rtc, expected in EXPECTED_CORE_SELECTION.items():
            with self.subTest(rtc=rtc):
                self.assertEqual(_binding({'maya_command': rtc}, 'common.select', candidates())[0],
                                 expected)

    def test_similar_uses_native_picker_and_keeps_vertex_filter(self):
        spec = SPECS['selection.similar']
        call, objects = spec.calls
        self.assertEqual((objects.operator, objects.modes, objects.kwargs),
                         ('object.axismeld_similar_objects', ('OBJECT',), ()))
        self.assertTrue(objects.invoke and objects.undo)
        self.assertEqual(call.modes, ('EDIT_MESH',))
        self.assertEqual(call.operator, 'wm.call_menu')
        self.assertEqual(dict(call.kwargs), {'name': 'VIEW3D_MT_edit_mesh_select_similar'})
        self.assertTrue(call.invoke)
        self.assertFalse(call.undo or spec.replayable)
        self.assertEqual(spec.requires, 'selection')
        vertex, = SPECS['selection.similar_vert_normal'].calls
        self.assertEqual(vertex.operator, 'mesh.select_similar')
        self.assertEqual(dict(vertex.kwargs), {'type': 'VERT_NORMAL'})

    def test_unknown_and_unreviewed_ambiguity_do_not_pick_first(self):
        for reference, declared in (
                ({'maya_command': 'UnknownMayaRTC'}, candidates()),
                ({'maya_command': ''}, candidates()),
                ({'maya_command': 'FutureAmbiguousRTC'},
                 {'FutureAmbiguousRTC': ['mesh.fill', 'mesh.fill_holes']}),
                ({'maya_command': 'FutureAmbiguousRTC'},
                 {'FutureAmbiguousRTC': ['mesh.fill_holes', 'mesh.fill']})):
            with self.subTest(reference=reference, declared=declared.get('FutureAmbiguousRTC')):
                command, reason = _binding(reference, 'modeling.mesh', declared)
                self.assertEqual(command, '')
                self.assertTrue(reason)

    def test_reference_command_text_is_inert_and_rtc_is_an_exact_identity(self):
        payload = "__import__('builtins').print('MUST_NOT_EXECUTE')"
        references = (
            {'maya_command': payload, 'command': payload, 'sourceType': 'python'},
            {'maya_command': 'FillHole; ' + payload, 'command': 'FillHole'},
            {'command': 'FillHole', 'runtimeCommand': 'FillHole', 'sourceType': 'mel'},
        )
        with patch('builtins.eval', side_effect=AssertionError('reference eval')), \
                patch('builtins.exec', side_effect=AssertionError('reference exec')):
            for reference in references:
                self.assertEqual(_binding(reference, 'modeling.mesh', candidates())[0], '')
            # Even an executable-looking source field cannot alter a trusted exact identity.
            self.assertEqual(_binding({'maya_command': 'FillHole', 'command': payload},
                                      'modeling.mesh', candidates())[0], 'mesh.fill_holes')


class FinalCatalogBindingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from axismeld.hotbox_catalog import default_catalog
        from axismeld.maya_menu_reference import REFERENCE_MENUS
        cls.roots = default_catalog()
        cls.entries = list(walk(cls.roots))
        cls.by_id = {entry['id']: entry for entry in cls.entries}
        cls.reference = REFERENCE_MENUS

    def test_all_specs_remain_reachable_from_maya_or_blender_extensions(self):
        self.assertEqual(len(SPECS), 1454, 'Re-audit a deliberate capability inventory change')
        self.assertIn('internal.blender', self.by_id, 'Maya hierarchy has not been wired yet')
        extension = self.by_id['internal.blender']
        self.assertEqual(extension['kind'], 'menu')
        self.assertTrue(extension['enabled'])
        allowed = [self.by_id[identifier] for identifier in EXPECTED_ROOTS] + [extension]
        reachable = {entry['command'] for entry in walk(allowed) if entry['kind'] == 'command' and entry['enabled']}
        self.assertEqual(set(SPECS) - reachable, set())
        nested = {command: key for key, command in CREATE_OPTIONS.items()}
        nested.update({
            'modify.paint_color_attribute': 'maya.common.modify.paint_attributes_tool',
            'modify.paint_color_attribute.options': 'maya.common.modify.paint_attributes_tool.options',
            'display.handle_visibility': 'maya.pane.show.viewport.handles',
            'color.prelight_options': 'm3.color.prelight.options',
        })
        nested['curve.extrude.options'] = 'maya.modeling.curves.extend.extend_curve.options'
        nested['display.hud_poly_count.options'] = 'maya.common.display.heads_up_display.poly_count.options'
        for primitive in ('sphere', 'cube', 'plane', 'cylinder', 'cone', 'torus', 'disc'):
            stem = 'polygon_disc' if primitive == 'disc' else primitive
            nested['mesh.create_' + primitive + '.options'] = 'maya.common.create.polygon_primitives.' + stem + '.options'
        for command in SPECS:
            key = nested.get(command, 'm3.' + command)
            self.assertEqual(self.by_id[key]['command'], command)

    def test_blender_only_specs_keep_their_category_and_section_groups(self):
        extension = self.by_id['internal.blender']
        remaining = {entry['command'] for entry in walk((extension,)) if entry['kind'] == 'command'}
        for command in remaining & set(SPECS):
            # A paired cell lives under its parent command, not in a second section.
            spec = SPECS.get(command.removesuffix('.options'), SPECS[command])
            parent = extension
            with self.subTest(command=command):
                for label in (spec.category, *spec.section):
                    matches = [child for child in parent['children']
                               if child['kind'] == 'menu' and child['label'] == label]
                    self.assertEqual(len(matches), 1, (command, label))
                    parent = matches[0]
                body = 'm3.' + command.removesuffix('.options')
                if command.endswith('.options') and body in self.by_id:
                    self.assertIn(self.by_id[body], parent['children'])
                    self.assertEqual([item['id'] for item in self.by_id[body]['children']], ['m3.' + command])
                else:
                    self.assertIn('m3.' + command, {child['id'] for child in parent['children']})

    def test_internal_extensions_do_not_recreate_large_flat_operation_lists(self):
        for entry in walk((self.by_id['internal.blender'],)):
            if entry['kind'] == 'menu':
                body = [child for child in entry['children'] if child['kind'] != 'separator']
                self.assertLessEqual(len(body), 40, entry['id'])

    def test_real_create_primitive_bodies_pair_with_independent_options(self):
        expected = {
            'CreatePolygonSphere': 'mesh.create_sphere',
            'CreatePolygonCube': 'mesh.create_cube',
            'CreatePolygonCylinder': 'mesh.create_cylinder',
            'CreatePolygonCone': 'mesh.create_cone',
            'CreatePolygonTorus': 'mesh.create_torus',
            'CreatePolygonPlane': 'mesh.create_plane',
            'CreatePolygonDisc': 'mesh.create_disc',
        }
        reference = next(root for root in self.reference if root['id'] == 'common.create')
        matched = {}
        for row in walk((reference,)):
            identity = row.get('maya_command')
            if identity not in expected:
                continue
            actual = self.by_id[row['id']]
            matched[identity] = actual['command']
            with self.subTest(identity=identity):
                self.assertEqual(actual['kind'], 'command')
                self.assertTrue(actual['enabled'])
                self.assertEqual(actual['command'], expected[identity])
                self.assertTrue(row.get('options'))
                self.assertEqual(len(actual['children']), 1)
                option = actual['children'][0]
                self.assertEqual(option['kind'], 'command')
                self.assertTrue(option['enabled'])
                self.assertEqual(option['id'], actual['id'] + '.options')
                self.assertEqual(option['command'], expected[identity] + '.options')
        self.assertEqual(matched, expected)

    def test_existing_core_operations_remain_reachable_including_quad_view(self):
        expected = {
            'selection.select_all', 'selection.clear', 'selection.toggle_component',
            'selection.grow', 'selection.shrink', 'selection.vertex_mode',
            'selection.edge_mode', 'selection.face_mode', 'mode.object',
            'transform.move', 'transform.rotate', 'transform.scale', 'tool.select',
            'view.wireframe', 'view.shaded', 'view.frame_all', 'view.focus_selected',
            'view.toggle_quad', 'mesh.create_sphere', 'mesh.create_cube',
            'mesh.create_cylinder', 'mesh.create_cone', 'mesh.create_torus',
            'mesh.create_plane', 'mesh.create_disc',
        }
        reachable = {row['command'] for row in self.entries if row['kind'] == 'command'}
        self.assertEqual(expected - reachable, set())
        quad = self.by_id['pane.panels.toggle_quad']
        self.assertEqual(quad['command'], 'view.toggle_quad')
        self.assertIn(quad, list(walk((self.by_id['internal.blender'],))))

    def test_no_two_nodes_or_different_commands_share_an_id(self):
        identifiers = [entry['id'] for entry in self.entries]
        self.assertEqual(len(identifiers), len(set(identifiers)))
        assigned = {}
        for entry in self.entries:
            if entry['command']:
                self.assertEqual(assigned.setdefault(entry['id'], entry['command']), entry['command'])

    def test_merged_aliases_and_dynamic_additions_keep_their_commands(self):
        aliases = {
            'selection.rigid_constraints': ('SelectAllRigidConstraints', 'SelectAllDynamicConstraints'),
            'selection.particle_emitters': ('SelectAllParticles', 'SelectAllNParticles'),
            'display.transform_center': ('ToggleRotationPivots', 'ToggleScalePivots'),
        }
        for command, identities in aliases.items():
            self.assertEqual(SPECS[command].maya, identities)
            self.assertEqual(self.by_id['m3.' + command]['command'], command)
        for key, command in {
                'maya.common.display.heads_up_display.xgen_info': 'display.hud_xgen_info',
                'axismeld.pane.view.camera_settings.thirds': 'view.camera_thirds',
                'axismeld.pane.view.camera_settings.frame_center': 'view.camera_frame_center',
                'maya.pane.panels.stereo.axismeld_eye_preview': 'panel.stereo_eye_preview',
        }.items():
            row = self.by_id[key]
            self.assertEqual((row['command'], row['enabled'], row['kind']), (command, True, 'command'))

    def reference_children(self, actual, expected):
        # Check reviewed additions in place before pairing every remaining source row.
        inserts = {
            'common.create': (8, ['m3.curve.sweep_copy']),
            'maya.common.create.scene_assembly': (0, ['m3.object.assembly_reference', 'm3.object.assembly_definition']),
            'maya.common.modify.asset': (4, ['m3.asset.controls']),
            'maya.common.modify.asset.advanced_assets.set_current_asset': (1, ['m3.asset.choose_current']),
            'maya.common.display.heads_up_display': (21, ['maya.common.display.heads_up_display.xgen_info']),
            'maya.pane.view.camera_settings': (21, ['axismeld.pane.view.camera_settings.thirds',
                                                     'axismeld.pane.view.camera_settings.frame_center']),
            'maya.pane.panels.stereo': (4, ['maya.pane.panels.stereo.axismeld_eye_preview']),
            'maya.modeling.mesh_display.assign_existing_set': (0, ['m3.color.bake_set_assign']),
            'maya.modeling.mesh_display.color_material_channel': (6, ['m3.color.lighting_diffuse']),
            'modeling.deform': (3, ['m3.deform.curve_warp']),
            'common.display': (15, ['axismeld.common.display.subdivision_preview']),
            'maya.common.display.hide': (12, ['m3.display.hide_subdiv_previews']),
            'maya.common.display.show': (13, ['m3.display.show_subdiv_previews']),
            'maya.modeling.mesh.smooth_proxy': (6, [
                'm3.mesh.preview_base', 'm3.mesh.preview_both',
                'm3.mesh.preview_smooth', 'm3.mesh.mirror_smooth_proxy']),
            'modeling.edit_mesh': (35, [
                'm3.mesh.create_crease_set', 'm3.mesh.smart_bevel', 'm3.mesh.smart_bevel_sharp',
                'm3.mesh.smart_bevel_angle', 'm3.mesh.arrange_vertices', 'm3.mesh.match_vertex_pairs']),
        }
        children = list(actual['children'])
        if expected['id'] == 'maya.common.display.heads_up_display':
            self.assertEqual(children.pop(17)['id'], 'axismeld.display.hud_pick_order')
        if expected['id'] == 'modeling.deform':
            branch = children.pop(16)
            self.assertEqual(branch['id'], 'maya.modeling.deform.muscle')
            commands = [row for row in walk((branch,)) if row['kind'] == 'command']
            self.assertEqual(len(commands), 66)
            for row in commands:
                self.assertTrue(row['enabled'])
                self.assertEqual(row['id'], 'm3.' + row['command'])
                self.assertEqual(row['label'], SPECS[row['command']].label)
        if expected['id'] in inserts:
            offset, ids = inserts[expected['id']]
            self.assertEqual([x['id'] for x in children[offset:offset + len(ids)]], ids)
            del children[offset:offset + len(ids)]
        omitted = {
            'maya.modeling.mesh_tools.sculpting_tools',
            'maya.common.display.transform_display.scale_pivots',
            'maya.common.select.all_by_type.dynamic_constraints',
            'maya.common.select.all_by_type.nparticles',
            'maya.modeling.generate.cloud_services',
            'maya.modeling.generate.character_generator',
            'maya.modeling.generate.recap',
        }
        if expected['id'] == 'common.file':
            omitted.update('maya.common.file.' + suffix for suffix in (
                'send_to_3ds_max', 'adobe_r_after_effects_r_live_link', 'export_to_offline_file',
                'assign_offline_file', 'atom', 'separator_77b24b96d8', 'separator_99147d7272',
                'separator_f3a43216bd'))
        original = [n for n in expected.get('children', ()) if n['id'] not in omitted]
        self.assertEqual(len(children), len(original), expected['id'])
        return zip(children, original, strict=True)

    def test_maya_main_trees_have_exact_reference_structure_without_blender_sections(self):
        from axismeld.maya_menu_catalog import ADAPTED_LABELS, MAYA_SOURCE_ROWS
        self.assertNotIn('maya.common.display.transform_display.scale_pivots', self.by_id)
        self.assertEqual(self.by_id['m3.display.transform_center']['command'], 'display.transform_center')
        self.assertEqual(tuple(node['id'] for node in self.reference), EXPECTED_ROOTS)
        seen_preferred = set()
        reviewed = set()
        def compare(actual, expected):
            with self.subTest(path=expected.get('path', expected['id'])):
                self.assertEqual(MAYA_SOURCE_ROWS.get(actual['id'], actual['id']), expected['id'])
                cmd = actual['command']
                label = SPECS[cmd].label if cmd in ADAPTED_LABELS else HOTBOX_LABELS.get(cmd, expected['label'])
                if expected['id'] in ADAPTED_ROWS:
                    reviewed.add(expected['id'])
                    command, label = ADAPTED_ROWS[expected['id']]
                    self.assertEqual(cmd, command)
                self.assertEqual(actual['label'], label)
                self.assertFalse(actual['id'].startswith('internal.'))
                kind = expected.get('kind', 'menu')
                dynamic = {
                    'maya.common.file.recent_files': 'file.recent',
                    'maya.common.file.recent_increments': 'file.recent_increments',
                    'maya.common.file.recent_projects': 'file.recent_projects',
                    'maya.pane.view.image_plane.image_plane_attributes': 'view.image_plane_attributes',
                }
                if expected['id'] in dynamic:
                    self.assertEqual((kind, list(expected['children'])), ('menu', []))
                    self.assertEqual((actual['id'], actual['kind'], actual['enabled'], actual['command']),
                                     (expected['id'], 'command', True, dynamic[expected['id']]))
                    self.assertEqual(actual['children'], [])
                elif kind == 'menu':
                    self.assertEqual(actual['kind'], 'menu')
                    for child, reference in self.reference_children(actual, expected):
                        compare(child, reference)
                elif kind == 'separator':
                    self.assertEqual(actual['kind'], 'separator')
                    self.assertFalse(actual['enabled'])
                    self.assertEqual(actual['command'], '')
                    self.assertEqual(actual['children'], [])
                else:
                    self.assertIn(actual['kind'], ('command', 'disabled'))
                    self.assertEqual(len(actual['children']), int(bool(expected.get('options'))))
                    rtc = expected.get('maya_command')
                    if rtc in EXPECTED_CORE_SELECTION:
                        self.assertEqual(actual['command'], EXPECTED_CORE_SELECTION[rtc])
                    if rtc in EXPECTED_PREFERRED:
                        seen_preferred.add(rtc)
                        self.assertEqual(actual['command'], EXPECTED_PREFERRED[rtc])
                    if rtc in EXPECTED_SINGLETONS:
                        self.assertEqual(actual['command'], EXPECTED_SINGLETONS[rtc])
                        self.assertTrue(actual['enabled'])
        for expected in self.reference:
            compare(self.by_id[expected['id']], expected)
        self.assertEqual(seen_preferred, set(EXPECTED_PREFERRED))
        self.assertEqual(reviewed, set(ADAPTED_ROWS))

    def test_real_options_are_independent_cells_never_reexecuting_main(self):
        from axismeld.maya_options import OPTION_COMMANDS
        pane = {'view.tumble', 'view.track', 'view.dolly', 'view.zoom_box', 'view.roll',
                'view.azimuth_elevation', 'view.yaw_pitch', 'view.walk', 'display.isolation_bookmark',
                'view.renderer_menu', 'view.look_through_selected', 'view.hardware_fog'}
        special = {'view.camera_pan_zoom': 'view.camera_pan_zoom_values',
                   'display.viewport_grid': 'display.grid.options', 'color.prelight': 'color.prelight_options'}
        generate = {'generate.' + name for name in (
            'paint_effects_tool', 'brush_animation.loop_brush_animation', 'brush_animation.make_brush_spring',
            'brush_animation.bake_spring_animation', 'curve_utilities.make_pressure_curve',
            'auto_paint.paint_grid', 'auto_paint.paint_random', 'preset_blending')}
        disabled = set()
        found = enabled = 0

        def compare_options(actual, expected):
            nonlocal found, enabled
            if expected.get('options'):
                found += 1
                self.assertEqual(len(actual['children']), 1)
                option = actual['children'][0]
                self.assertEqual(option['id'], actual['id'] + '.options')
                self.assertEqual(option['label'], 'Options')
                cmd = actual['command']
                target = (CREATE_OPTIONS.get(option['id']) or special.get(cmd) or
                          UV.get(option['id']) or WINDOWS.get(option['id']))
                if cmd in pane or cmd in generate or cmd + '.options' in OPTION_COMMANDS:
                    target = cmd + '.options'
                if target:
                    self.assertEqual((option['kind'], option['enabled'], option['command']),
                                     ('command', True, target), actual['id'])
                    self.assertNotEqual(cmd, target)
                    enabled += 1
                    if cmd == 'edit.duplicate_special':
                        self.assertTrue(SPECS[target].calls[0].invoke)
                else:
                    disabled.add(option['id'])
                    self.assertEqual((option['kind'], option['enabled'], option['command']),
                                     ('disabled', False, ''), actual['id'])
                self.assertEqual(option['children'], [])
            if expected.get('kind', 'menu') == 'menu':
                for child, reference in self.reference_children(actual, expected):
                    compare_options(child, reference)
        for expected in self.reference:
            compare_options(self.by_id[expected['id']], expected)
        # Independently counted from the captured Maya 2026 reference, not the binder.
        sweep = self.by_id['m3.curve.sweep_copy']
        self.assertEqual(sweep['command'], 'curve.sweep_copy')
        self.assertEqual([(row['command'], row['enabled']) for row in sweep['children']],
                         [('curve.sweep_copy.options', True)])
        # R4 paired the two stroke conversions and four curve/surface commands.
        # R5 added the two sculpt target options. Sweep above is a top-bar insertion.
        # R8 uses the Solidify options cell for the strength of the existing group copy.
        # R9 adds an explicit binding choice to the three session wire operations.
        # R10 adapts Amplify to the native Enhance Details filter with independent options.
        # R11 selects two explicit targets in the same relative shape-key block.
        # R14 adds independent stroke options for Spray, Repeat and Imprint.
        # R15 adds Graph snap settings and two Edit Mode shape-key blend dialogs.
        self.assertEqual(disabled, {'maya.common.modify.asset.export_proxy_asset.options'})
        # Retiring Sculpting Tools removes 22 paired options, no unrelated cells.
        self.assertEqual(enabled, 344)
        # Two unbound Offline File option boxes retired with their parent entries.
        self.assertEqual(found, 345, 'Review a deliberate reference Options inventory change')


if __name__ == '__main__':
    unittest.main()
