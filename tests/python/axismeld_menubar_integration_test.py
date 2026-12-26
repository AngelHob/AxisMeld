# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Cross-boundary contracts: new application menus cannot widen the old hotbox."""
from copy import deepcopy
import hashlib
import json
import re
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node.get('children', ()))
        if isinstance(node.get('options'), dict):
            yield from walk((node['options'],))


# Only the following formerly inactive rows are enabled for Maya panel menus.
PANEL_ROWS = {
    'isolate_load': 'isolate_select.load_selected_objects',
    'isolate_add': 'isolate_select.add_selected_objects',
    'isolate_subtract': 'isolate_select.remove_selected_objects',
    'viewport_mesh': 'viewport.polygons',
    'viewport_camera': 'viewport.cameras',
    'viewport_light': 'viewport.lights',
    'viewport_surf': 'viewport.nurbs_surfaces',
    'viewport_joints': 'viewport.joints',
    'viewport_motion_trails': 'viewport.motion_trails',
    'viewport_grid': 'viewport.grid',
    'viewport_gizmo': 'viewport.manipulators',
    'viewport_outline': 'viewport.selection_highlighting',
    'viewport_all': 'all',
    'viewport_none': 'none',
}
PANEL_ACTIONS = {
    'isolate_select.bookmarks.bookmark_current_objects': 'display.isolation_bookmark',
    'isolate_select.auto_load_new_objects': 'display.isolate_auto_new',
    'isolate_select.auto_load_selected_objects': 'display.isolate_auto_selected',
    'save_current_selection': 'display.preset_save',
    'reset_current_preset': 'display.preset_reset',
    'delete_current_preset': 'display.preset_delete',
}
HUD_ROWS = ('camera_names', 'current_frame', 'evaluation', 'frame_rate', 'object_details',
            'origin_axis', 'poly_count', 'view_axis', 'viewcube', 'in_view_editors',
            'animation_details', 'focal_length', 'scene_timecode', 'select_details', 'symmetry', 'viewport_renderer')


class MenubarIsolationTests(unittest.TestCase):
    def _before_017_shortcuts(self):
        """Check #93 explicitly, then restore only those chords for the earlier digests."""
        from dataclasses import replace

        before = self.historical_commands
        updated = {
            'view.walk': ('X', False, True, False),
            'edit.duplicate_linked': (None, False, False, False),
            'edit.duplicate_special': ('D', True, False, True),
            'panel.previous_arrangement': ('LEFT_BRACKET', False, False, True),
            'panel.next_arrangement': ('RIGHT_BRACKET', False, False, True),
            'surface.subdiv_copy': ('ACCENT_GRAVE', False, True, False),
            'surface.subdiv_copy.options': ('ACCENT_GRAVE', False, True, True),
        }
        for key, binding in updated.items():
            item = before[key]
            self.assertEqual((item.key, item.ctrl, item.alt, item.shift), binding, key)
            linked = key == 'edit.duplicate_linked'
            before[key] = replace(item, key='D' if linked else None, ctrl=linked, shift=linked, alt=False)
        del before['view.walk']
        return set(before)

    def _before_file_cleanup(self, tree):
        """Only restore the removed 0.1.6 transfer placeholders for the historical digest."""
        old = json.loads(Path(__file__).with_name('axismeld_hotbox_retired_transfers.json').read_text('utf8'))
        index = {node['id']: node for node in walk(tree)}
        # #86 keeps the menu geometry. Verify all newly bound rows before replaying 0.1.11.
        from axismeld.context_face_mapping import ALL_ROWS
        previous = {}
        for key, command in ALL_ROWS.items():
            suffix = key.partition('_menu.')[2]
            if command.startswith('mapping.face.'):
                if not command.startswith('mapping.face.planar_'):
                    continue
                reason = 'This 3D projection uses the selection normal. Fixed axes are unavailable'
            elif command == 'mapping.edge.texture_border':
                reason = 'Maya component semantics not safely adapted; retained placeholder'
            elif command == 'mapping.all.texture_border':
                reason = 'M2c-P03.' + suffix + ': Maya creation workflow not implemented'
            elif command.startswith('mapping.object.planar_'):
                reason = 'M2d-UV.Planar' + command[-1].upper() + ': UV work is postponed'
            elif command.endswith('.options'):
                reason = 'M2d-P02.' + suffix[:-8] + '.Options: Dedicated parameters not implemented'
            else:
                reason = 'M2d-P02.' + suffix + ': Object adaptation not implemented'
            item = index[key]
            self.assertEqual((item['kind'], item['enabled'], item['command']), ('command', True, command))
            previous[key] = reason
        self.assertEqual(len(previous), 21)
        for key, reason in previous.items():
            index[key].update(kind='disabled', enabled=False, command='', reason=reason)
        # #96 changes only the drawing hint. Assert it before comparing older snapshots.
        polygon = index['context.create.polygon']
        self.assertEqual(polygon['reason'],
                         'Click to place corners. Alt-drag to navigate. Right-click or Enter to create, Esc to cancel.')
        polygon['reason'] = 'Click corners on the view plane at the 3D cursor, Enter to create, Esc to cancel'
        self.assertTrue(all(not entry['command'] and entry['id'] not in index for entry in walk(old)))
        # The immediate command no longer opens a dialog. Keep the historical
        # punctuation for the frozen 0.1.6 tree only.
        cage = index['m3.surface.subdiv_copy']
        self.assertEqual(cage['label'], 'NURBS to Subdivision Cage Copy')
        cage['label'] += '...'
        rows = index['common.file']['children']
        names = [row['id'] for row in rows]
        at = names.index('maya.common.file.import')
        self.assertEqual(names[at + 1:at + 4], ['maya.common.file.export_all',
                                                'maya.common.file.export_selection',
                                                'maya.common.file.references'])
        rows[at + 3:at + 3] = old[1:]
        rows.insert(at + 1, old[0])
        return tree

    def _before_015_catalog(self, tree):
        """Check fd677ec7c43 rows before replaying the a5cbe2cd30c fingerprints."""
        index = {node['id']: node for node in walk(tree)}
        for key in ('m3.selection.vertex_face_pick', 'context.components.vertex_face'):
            self.assertEqual(index[key]['label'], 'Vertex Face')
            index[key]['label'] = 'Pick Face Corners\u2026'
        for key in ('m3.selection.vertex_face_pick', 'm3.selection.vertex_face_convert'):
            self.assertEqual(index[key]['reason'], 'Pick corners per face. Shift toggles, Ctrl removes')
            index[key]['reason'] = ('Temporary corner selection on one visible edit mesh. Return vertices, '
                                    'edges or faces with 1/2/3 or copy colors on an existing corner layer.')
        sharp = index['m3.display.sharp_edges']
        self.assertEqual(sharp.pop('indicator'), 'checkbox')
        self.assertIs(sharp.pop('checked'), False)
        center = index['tools.move.snap_menu.view_center']
        prefix = ('Move in Object or Mesh Edit Mode to the midpoint between the front and back surfaces '
                  'of the nearest mesh under the pointer. Single sheets are not targets. ')
        self.assertEqual(center['reason'], prefix + 'Hold X/C/V to override. Takes priority over J and Live. '
                         'Click again to clear.')
        center['reason'] = prefix + 'Overrides X/C/V/J and Live. Click again to clear.'
        for key, directions in (
                ('context.components.uv', {'uv': 'E', 'shell': 'S'}),
                ('context.modeling_object.normals', {'display': 'S', 'harden': 'SE', 'angle': 'E', 'soften': 'NE'})):
            self.assertEqual(index[key]['presentation'], 'radial')
            index[key]['presentation'] = 'list'
            for suffix, direction in directions.items():
                self.assertEqual(index[key + '.' + suffix].pop('direction'), direction)
        for key in ('context.components.uv.uv', 'context.components.uv.shell',
                    'context.convert_menu.uv_shell', 'context.convert.uv.uv', 'context.convert.uv.perimeter'):
            node = index[key]
            self.assertEqual((node['kind'], node['command'], node['reason']), ('command', key, ''))
            self.assertIs(node['enabled'], True)
            node.update(kind='disabled', command='', enabled=False,
                        reason=('Target-bound UV selection adapter not implemented' if key.startswith('context.components.')
                                else 'Maya selection operation is not adapted'))
        return tree

    def _before_sculpt_retirement(self, tree):
        """Reinsert just the two removed branches in a test copy for the old fingerprints."""
        from axismeld.commands import COMMANDS
        from axismeld.hotbox_runtime import SUPPORTED_COMMANDS
        from axismeld.modeling_registry import SPECS

        fixture = json.loads(Path(__file__).with_name('axismeld_hotbox_retired_sculpt.json').read_text('utf8'))
        self.assertEqual(fixture['base'], '4fdefa296a7b61b934dde97bdb37095cb7e1cdca')
        self.assertEqual([(r['parent'], r['offset'], r['entry']['id']) for r in fixture['rows']], [
            ('modeling.mesh_tools', 13, 'maya.modeling.mesh_tools.sculpting_tools'),
            ('context.modeling_object', 7, 'context.modeling_object.sculpt')])
        coverage = json.loads((ROOT / 'docs/maya-mapping/2026-09-14-m3-modeling-coverage.json').read_text('utf8'))
        records = {row['id']: SimpleNamespace(**row) for row in coverage['retired_native_commands']}
        retired = set(records) | {'object.modeling_sculpt', 'object.modeling_sculpt_options'}
        self.assertEqual(len(retired), 46)
        self.assertTrue(retired.isdisjoint(COMMANDS))
        self.assertTrue(retired.isdisjoint(SUPPORTED_COMMANDS))
        self.assertTrue(all(r.key is None and not r.default_bindings for r in records.values()))
        index = {n['id']: n for n in walk(tree)}
        self.assertTrue(retired.isdisjoint(n['command'] for n in index.values()))
        removed = list(walk([r['entry'] for r in fixture['rows']]))
        self.assertCountEqual([n['command'] for n in removed if n['command']], retired)
        self.assertTrue(set(index).isdisjoint(n['id'] for n in removed))
        for row in fixture['rows']:
            index[row['parent']]['children'].insert(row['offset'], row['entry'])
        self.historical_specs = {**SPECS, **records}
        self.historical_commands = {**COMMANDS, **dict.fromkeys(retired, SimpleNamespace(key=None))}
        return tree

    def _restore_interaction_catalog(self, tree, command_ids, added_commands):
        """Keep all preview actions reachable, and remove only the reviewed differences."""
        COMMANDS = self.historical_commands
        delta = json.loads(Path(__file__).with_name('axismeld_hotbox_interactions.json').read_text('utf-8'))
        self.assertEqual(delta['versions'], ['821b6e67037', '9c45fc6915e'])
        additions = set(delta['new_commands'])
        self.assertTrue(additions <= command_ids)
        added_commands.update(additions)
        self.assertEqual({k: (COMMANDS[k].key, COMMANDS[k].ctrl, COMMANDS[k].alt, COMMANDS[k].shift)
                          for k in additions if COMMANDS[k].key}, {
            'file.create_reference': ('R', True, False, False),
            'window.main_menubar': ('M', True, False, False),
            'window.pane_menubars': ('M', False, False, True),
            'window.model_bars': ('M', True, False, True),
            'hotbox.display_rows': ('M', False, True, False),
            'mesh.smooth_proxy.options': ('ACCENT_GRAVE', True, False, True),  # R277
        })

        def digest(value):
            return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

        def enabled():
            return [n for n in walk(tree) if n['enabled'] and n['kind'] == 'command']

        rows = list(walk(tree))
        index = {n['id']: n for n in rows}
        self.assertEqual(len(index), len(rows))
        # Only the captions are limited to 128 characters. Until 9c45fc6915e
        # these four tooltip strings also lost the last two characters.
        note = ('One regular quad strip on a fully visible single-user mesh. '
                'Duplicate inserts two adjacent loops. Split inserts one midpoint loop.')
        for suffix in ('loop.delete', 'loop.duplicate', 'ring.split', 'ring.collapse'):
            row = index['context.convert.' + suffix]
            self.assertEqual(row['reason'], note)
            row['reason'] = note[:128]
        for key, expected in delta['roots']:
            self.assertEqual(digest(index[key]), expected, key)
        live = enabled()
        current = {n['command'] for n in live}
        for key, command in (
                ('m3.object.convert_mesh', 'object.convert_mesh'),
                ('m3.object.smooth_preview_mesh', 'object.smooth_preview_mesh'),
                ('m3.mesh.subdivision_modifier', 'mesh.subdivision_modifier'),
                ('maya.modeling.mesh.smooth', 'mesh.subdivision_modifier'),
                ('maya.pane.show.isolate_select.bookmarks.bookmark_current_objects', 'display.isolation_bookmark'),
                ('maya.pane.renderer.viewport_2_0', 'view.renderer_menu'),
                ('maya.pane.view.camera_tools.yaw_pitch_tool', 'view.yaw_pitch'),
                ('maya.pane.view.camera_tools.azimuth_elevation_tool', 'view.azimuth_elevation')):
            self.assertEqual((index[key]['command'], index[key]['enabled']), (command, True))
        self.assertEqual([c['id'] for c in index['maya.common.modify.convert']['children']].count(
            'm3.mesh.subdivision_modifier'), 1)
        self.assertIn('maya.modeling.mesh.smooth', [c['id'] for c in index['modeling.mesh']['children']])
        self._reverse_rows(delta, index, rows)
        self.assertEqual(digest(tree), delta['prior_tree'])
        previous = enabled()
        self.assertEqual(len(live) - len(previous), 178)
        self.assertFalse({n['command'] for n in previous} - current)
        return command_ids - additions

    def _reverse_rows(self, delta, index, rows):
        moves = list(delta['moves'])
        detach = set(delta['new_rows']) | {key for _, _, key in moves}
        self.assertTrue(detach <= index.keys())
        for row in rows:
            row['children'] = [c for c in row['children'] if c['id'] not in detach]
        for parent, position, item in delta['previous_rows']:
            key = item['id']
            self.assertNotIn(key, index)
            index[key] = dict(item, children=[])
            moves.append([parent, position, key])
        for parent, position, key in sorted(moves):
            index[parent]['children'].insert(position, index[key])
        for fields, keys in delta['restore']:
            for key in keys:
                for field, value in fields.items():
                    if value is None:
                        del index[key][field]
                    else:
                        index[key][field] = value

    def _restore_viewport_catalog(self, tree, command_ids, added_commands):
        """Keep the earlier complete-tree fingerprints, including every active R2 command."""
        COMMANDS = self.historical_commands

        delta = json.loads(Path(__file__).with_name('axismeld_hotbox_viewport_modeling.json').read_text('utf-8'))
        self.assertEqual(delta['versions'], ['258762e603c', 'a9a5a693cd9'])
        additions = set(delta['new_commands'])
        self.assertTrue(additions <= command_ids)
        added_commands.update(additions)
        self.assertEqual({k: (COMMANDS[k].key, COMMANDS[k].ctrl, COMMANDS[k].alt, COMMANDS[k].shift)
                          for k in additions | {'transform.show_manipulator'} if COMMANDS[k].key}, {
            'view.cycle_rig_display': ('A', False, True, False),
            'display.isolate_selected': ('I', False, False, True),
            'view.cycle_background': ('B', False, True, False),
            'tool.recent': ('Y', False, False, False),
            'transform.show_manipulator': ('T', False, False, False),
            'transform.toggle_pivot': ('INSERT', False, False, False),
            'view.manipulator_larger': ('EQUAL', False, False, False),
            'view.manipulator_smaller': ('MINUS', False, False, False),
            'time.prev_key': ('COMMA', False, False, False),
            'time.next_key': ('PERIOD', False, False, False),
            'time.prev_frame': ('COMMA', False, True, False),
            'time.next_frame': ('PERIOD', False, True, False),
            'time.play_pause': ('V', False, True, False),
            'time.start': ('V', False, True, True),
            'tool.component_mask': ('Q', False, False, True),
            'tool.polygon_mask': ('Q', False, True, False),
            **{'selection.walk_' + d: (d.upper() + '_ARROW', False, False, False)
               for d in ('up', 'down', 'left', 'right')},
            **{'transform.pixel_' + d: (d.upper() + '_ARROW', False, True, False)
               for d in ('up', 'down', 'left', 'right')},
        })

        self._restore_added_rows(tree, delta, 135)
        return command_ids - additions

    def _restore_command_delta(self, tree, command_ids, added_commands, file, versions, count, bindings=None):
        """Verify menu and default-key changes before reversing one reviewed delta."""
        COMMANDS = self.historical_commands

        delta = json.loads(Path(__file__).with_name(file).read_text('utf-8'))
        self.assertEqual(delta['versions'], versions)
        additions = set(delta['new_commands'])
        self.assertTrue(additions <= command_ids)
        self.assertEqual({k: (COMMANDS[k].key, COMMANDS[k].ctrl, COMMANDS[k].shift, COMMANDS[k].alt)
                          for k in additions if COMMANDS[k].key}, bindings or {})
        added_commands.update(additions)
        self._restore_added_rows(tree, delta, count)
        return command_ids - additions

    def _restore_layers_keys_catalog(self, tree, command_ids, added_commands):
        """Check R5 native routes, then replay the entire previously delivered menu."""
        COMMANDS = self.historical_commands

        delta = json.loads(Path(__file__).with_name('axismeld_hotbox_layers_keys.json').read_text('utf-8'))
        self.assertEqual(delta['versions'], ['5cb16515a5d', 'b46d74af317'])
        additions = set(delta['new_commands'])
        self.assertTrue(additions <= command_ids)
        self.assertFalse([k for k in additions if COMMANDS[k].key])
        added_commands.update(additions)
        self._restore_added_rows(tree, delta, 14)
        return command_ids - additions

    def _restore_workspace_time_catalog(self, tree, command_ids, added_commands):
        """Check the R4 aliases, options and time slider before replaying the R3 boundary."""
        COMMANDS = self.historical_commands

        delta = json.loads(Path(__file__).with_name('axismeld_hotbox_workspace_time.json').read_text('utf-8'))
        self.assertEqual(delta['versions'], ['7458fe12b16', 'f7d3ac195a8'])
        additions = set(delta['new_commands'])
        self.assertTrue(additions <= command_ids)
        added_commands.update(additions)
        self.assertEqual({k: (COMMANDS[k].key, COMMANDS[k].ctrl, COMMANDS[k].alt, COMMANDS[k].shift)
                          for k in additions if COMMANDS[k].key}, {'time.virtual_slider': ('K', False, False, False)})
        self._restore_added_rows(tree, delta, 13)
        return command_ids - additions

    def _restore_added_rows(self, tree, delta, count):
        def digest(value):
            return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

        def enabled(rows):
            return [n['command'] for n in rows if n['enabled'] and n['kind'] == 'command']

        rows = list(walk(tree))
        index = {n['id']: n for n in rows}
        self.assertEqual(len(index), len(rows))
        for key, expected in delta['roots']:
            self.assertEqual(digest(index[key]), expected, key)
        before = enabled(rows)
        self.assertFalse(delta['moves'])
        self.assertTrue(all(item['kind'] == 'disabled' for _, _, item in delta['previous_rows']))
        self._reverse_rows(delta, index, rows)
        self.assertEqual(digest(tree), delta['prior_tree'])
        previous = enabled(walk(tree))
        self.assertEqual(len(before) - len(previous), count)
        self.assertFalse(set(previous) - set(before))

    def _restore_rc6_catalog(self, tree, command_ids, added_commands):
        """Reverse only reviewed ID/field changes from the two committed catalogs."""
        COMMANDS = self.historical_commands

        def digest(data):
            return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

        rows = list(walk(tree))
        index = {n['id']: n for n in rows}
        self.assertEqual(len(rows), len(index))
        # Independent toolbox and Outliner reuse change these four help strings only.
        reasons = {
            'm3.display.toolbox': (
                'Toggle the tool box in the left Outliner of this Maya workspace.',
                'Toggle the independent tool box at the left edge of the Maya window.'),
            'm3.display.modeling_toolbar': (
                'Toggle the native Blender toolbar on the left of the current 3D View.',
                'Toggle the window tool box in Maya layouts or the local toolbar in Blender views.'),
            'maya.common.windows.outliner': (
                'Open a new Blender editor window; existing layouts stay unchanged',
                'Focus the existing Outliner or open one if none exists'),
            'maya.pane.panels.panel.reference_editor': (
                'Open linked libraries in a new Outliner window.',
                'Show linked libraries in a dedicated Outliner.'),
        }
        for key, (old, live) in reasons.items():
            self.assertEqual(index[key]['reason'], live, key)
            index[key]['reason'] = old

        delta = json.loads(Path(__file__).with_name('axismeld_hotbox_rc6_delta.json').read_text('utf-8'))
        self.assertEqual(delta['versions'], ['d133e7ae7b0', 'a5ce5c3671b'])
        additions = set(delta['new_commands'])
        self.assertEqual((len(additions), len(set(delta['new_rows'])), len(delta['previous_rows']),
                          len(delta['moves']), len(delta['roots'])), (355, 291, 179, 5, 17))
        self.assertTrue(additions <= command_ids)
        added_commands.update(additions)
        self.assertEqual({k: (COMMANDS[k].key, COMMANDS[k].ctrl, COMMANDS[k].alt, COMMANDS[k].shift)
                          for k in additions if COMMANDS[k].key}, {
            'create.repeat_under_mouse': ('G', False, False, True),
            'time.select_prev_key': ('COMMA', True, True, False),
            'time.select_next_key': ('PERIOD', True, True, False),
            'material.assign_new': ('T', False, False, True),
            'display.viewport_image_planes': ('FOUR', False, True, False),
            'display.preview_level_up': ('PAGE_UP', False, False, False),
            'display.preview_level_down': ('PAGE_DOWN', False, False, False),
            'display.displacement_preview': ('THREE', False, True, False),
        })
        for key, expected in delta['roots']:
            self.assertEqual(digest(index[key]), expected, key)
        enabled = [n['command'] for n in rows if n['enabled'] and n['kind'] == 'command']
        self._reverse_rows(delta, index, rows)
        self.assertEqual(digest(tree), delta['prior_tree'])
        prior = [n['command'] for n in walk(tree) if n['enabled'] and n['kind'] == 'command']
        self.assertEqual((len(prior), len(enabled)), (2089, 2572))
        self.assertFalse(set(prior) - set(enabled))
        return command_ids - additions

    def _restore_december_catalog(self, tree, command_ids, added_commands):
        """Check live routes before reversing the reviewed changes on a fresh tree."""
        COMMANDS = self.historical_commands

        def digest(data):
            return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

        command_ids = self._restore_rc6_catalog(tree, command_ids, added_commands)
        command_ids = self._restore_command_delta(
            tree, command_ids, added_commands, 'axismeld_hotbox_paste_single_channel.json',
            ['d68c934200e', 'd133e7ae7b0'], 1)
        command_ids = self._restore_command_delta(
            tree, command_ids, added_commands, 'axismeld_hotbox_sphere_controller.json',
            ['aace4505f11', '03de8afbb5c'], 1)
        command_ids = self._restore_command_delta(
            tree, command_ids, added_commands, 'axismeld_hotbox_snap_target_vertices.json',
            ['84d69a78890', 'ec9767a81d7'], 5)
        command_ids = self._restore_command_delta(
            tree, command_ids, added_commands, 'axismeld_hotbox_mask_sculpt_strokes.json',
            ['35aedae3983', '84f804d008c'], 7)
        command_ids = self._restore_command_delta(
            tree, command_ids, added_commands, 'axismeld_hotbox_curve_values.json',
            ['64c5e1b2590', '1650bb65bcd'], 2)
        command_ids = self._restore_command_delta(
            tree, command_ids, added_commands, 'axismeld_hotbox_sculpt_geometry.json',
            ['0ca32519800', 'bdbac00410f'], 3)
        command_ids = self._restore_command_delta(
            tree, command_ids, added_commands, 'axismeld_hotbox_layer_masks.json',
            ['13624f7106a', '33143fe6a6b'], 3)
        command_ids = self._restore_command_delta(
            tree, command_ids, added_commands, 'axismeld_hotbox_preview_guides.json',
            ['18be9589332', 'bf9f5a65ceb'], 3)
        command_ids = self._restore_command_delta(
            tree, command_ids, added_commands, 'axismeld_hotbox_wire_panels.json',
            ['8b259c421b2', '5152b881edc'], 4)
        command_ids = self._restore_command_delta(
            tree, command_ids, added_commands, 'axismeld_hotbox_handles_search.json',
            ['2622653dc6f', '81bed4a7d03'], 2, {'view.search_commands': ('F', True, False, False)})
        command_ids = self._restore_command_delta(
            tree, command_ids, added_commands, 'axismeld_hotbox_hud_border.json',
            ['ff06e810b4b', '9801847e6be'], 3)
        command_ids = self._restore_command_delta(
            tree, command_ids, added_commands, 'axismeld_hotbox_channel_controls.json',
            ['c96201acedf', '1fa6c26a9e8'], 4)
        command_ids = self._restore_layers_keys_catalog(tree, command_ids, added_commands)
        command_ids = self._restore_workspace_time_catalog(tree, command_ids, added_commands)
        command_ids = self._restore_viewport_catalog(tree, command_ids, added_commands)
        command_ids = self._restore_interaction_catalog(tree, command_ids, added_commands)
        delta = json.loads(Path(__file__).with_name('axismeld_hotbox_delta.json').read_text(encoding='utf-8'))
        self.assertEqual(delta['versions'], ['69586316307', 'e60f822b8b4'])
        new_commands = set(delta['new_commands'])
        self.assertFalse(new_commands - command_ids)
        self.assertEqual(hashlib.sha256('\n'.join(sorted(command_ids - new_commands)).encode()).hexdigest(),
                         delta['old_commands'])
        added_commands.update(new_commands)
        self.assertEqual({key: (COMMANDS[key].key, COMMANDS[key].ctrl, COMMANDS[key].shift, COMMANDS[key].alt)
                          for key in new_commands if COMMANDS[key].key}, {
            'view.default_view': ('HOME', False, False, False),
            'view.camera_pan_zoom': ('BACK_SLASH', False, False, False),  # R273
            'mesh.toggle_smooth_proxy': ('ACCENT_GRAVE', True, False, False),  # R277
            'mesh.show_smooth_proxy': ('ACCENT_GRAVE', False, True, False),
            'display.viewport_curve': ('ONE', False, False, True),
            'mesh.preview_base': ('ONE', False, False, False),
            'mesh.preview_both': ('TWO', False, False, False),
            'mesh.preview_smooth': ('THREE', False, False, False),
            'selection.vertex_face_pick': ('F9', False, False, True),
            'selection.soft': ('B', False, False, False),
            'transform.edit_pivot': ('D', False, False, False),
            'transform.show_manipulator': ('T', False, False, False),
        })
        rows = list(walk(tree))
        index = {row['id']: row for row in rows}
        self.assertEqual(len(index), len(rows))
        parents = {child['id']: row['id'] for row in rows for child in row['children']}

        def route(key, command):
            row = index[key]
            self.assertEqual((row['kind'], row['enabled'], row['command']), ('command', True, command), key)

        # Interactive Connect, its own settings, and one-shot component operations coexist.
        for key in ('m3.tool.mesh_connect', 'context.modeling_object_menu.connect',
                    'context.modeling_vertex_menu.connect_tool', 'context.modeling_edge_menu.connect_tool',
                    'context.modeling_face_menu.connect_tool'):
            route(key, 'tool.mesh_connect')
            self.assertEqual([child['id'] for child in index[key]['children']], [key + '.options'])
            route(key + '.options', 'tool.mesh_connect.options')
        for domain in ('vertex', 'edge', 'face'):
            route('context.modeling_' + domain + '_menu.connect_components',
                  'mesh.connect_path' if domain == 'vertex' else 'mesh.connect_components')
        for key, command in (
                ('maya.modeling.mesh_tools.crease_tool', 'tool.mesh_crease'),
                ('context.create_menu.platonic', 'mesh.create_platonic'),
                ('context.modeling_edge_menu.polygon_display.soft_edges', 'display.soft_hard_edges'),
                ('context.modeling_edge.normals.display', 'display.soft_hard_edges'),
                ('m3.display.sharp_edges', 'display.sharp_edges')):
            route(key, command)
        for command, group in (
                ('display.hide_other_components', 'display'), ('mesh.create_icosphere', 'create'),
                ('mesh.unsubdivide', 'mesh'), ('mesh.quad_remesh', 'mesh'),
                ('mesh.spin', 'edit_mesh'), ('mesh.project_cut', 'edit_mesh'),
                ('mesh.connect_edges', 'mesh_tools'), ('mesh.interactive_crease_edges', 'mesh_tools')):
            route('m3.' + command, command)
            self.assertTrue(parents['m3.' + command].startswith('internal.blender.' + group + '.section.'), command)

        # Only this fixed File row changed after the pinned e60f822b8b4 snapshot.
        # Check the live command, then restore the original fields for both historical digests.
        export_row = 'maya.common.file.export_selection'
        route(export_row, 'file.export_selection')
        self.assertEqual(parents[export_row], 'common.file')
        index[export_row].update(kind='disabled', command='', enabled=False,
                                 reason='Maya command adapter not implemented')
        self.assertEqual([row['id'] for row in tree], [key for key, _ in delta['current_roots']])
        for key, expected in delta['current_roots']:
            self.assertEqual(digest(index[key]), expected, key)
        live = {row['command'] for row in rows if row['kind'] == 'command' and row['enabled']}
        # Keep every unchanged row. Move surviving children out of new parents before
        # rebuilding disabled placeholders, including nested option cells, by old index.
        placements = list(delta['moves'])
        detach = set(delta['new_rows']) | {key for _, _, key in placements}
        self.assertFalse(detach - index.keys())
        for row in rows:
            row['children'] = [child for child in row['children'] if child['id'] not in detach]
        for key, parent, position, label, reason, extra in delta['disabled']:
            self.assertNotIn(key, index)
            index[key] = dict(id=key, kind='disabled', enabled=False, label=label, command='',
                              reason=delta['reasons'][reason], children=[], **extra)
            placements.append([parent, position, key])
        for parent, position, key in sorted(placements):
            index[parent]['children'].insert(position, index[key])
        for fields, keys in delta['restore']:
            for key in keys:
                for field, value in fields.items():
                    if value is None:
                        index[key].pop(field)
                    else:
                        index[key][field] = value
        self.assertEqual(digest(tree), delta['old_tree'])
        previous = {row['command'] for row in walk(tree) if row['kind'] == 'command' and row['enabled']}
        self.assertFalse(previous - live)
        return tree

    def _restore_legacy_modeling_rows(self, tree, added_commands, live):
        """Pin the original labels, positions, indicators and independent option cells."""
        SPECS = self.historical_specs
        COMMANDS = self.historical_commands
        edits = {
            'mesh.boolean_split_edges': ('mesh.booleans.split_edges', 'Maya command adapter not implemented'),
            **{'mesh.boolean_' + part: ('mesh.booleans.' + part, 'Maya command adapter not implemented')
               for part in ('slice', 'hole_punch', 'cut_out')},
            'mesh.remesh_surface': ('mesh.remesh_dd7546c78c_1',
                                    'Maya surface remesh is not equivalent to voxel-volume reconstruction'),
            'mesh.separate_shells': ('mesh.separate', 'Selected-shell separation transaction not implemented'),
            'mesh.detach_components': ('edit_mesh.detach', 'Component-domain detach dispatch not implemented'),
            'mesh.delete_edge_vertex': ('edit_mesh.delete_edge_vertex',
                                        'Maya edge and vertex deletion semantics not implemented'),
            'mesh.flip_triangle_edge': ('edit_mesh.flip_triangle_edge', 'Triangle-only edge flip eligibility not implemented'),
            'surface.choose_open_close': ('surfaces.open_close',
                                          'Surface direction and selected-boundary adaptation not implemented'),
            'surface.loft_linear': ('surfaces.loft', 'Maya command adapter not implemented'),
            'curve.even_anchor_tangents': ('curves.bezier_curves.tangent_options.even_anchor_tangents',
                                          'Maya command adapter not implemented'),
            'surface.planar_polygon': ('surfaces.planar', 'Maya command adapter not implemented'),
            'curve.nurbs_to_bezier': ('maya.common.modify.convert.nurbs_curve_to_bezier',
                                      'Maya command adapter not implemented'),
            'curve.bezier_to_nurbs': ('maya.common.modify.convert.bezier_curve_to_nurbs',
                                      'Maya command adapter not implemented'),
            **{'display.' + key: ('maya.common.windows.ui_elements.' + ('tool_box' if key == 'toolbox' else key),
                                  'Maya command adapter not implemented')
               for key in ('status_line', 'shelf', 'command_line', 'help_line', 'range_slider', 'toolbox')},
            **{'display.' + key: ('maya.common.windows.ui_elements.' + suffix, 'Maya command adapter not implemented')
               for key, suffix in (('time_slider', 'time_slider'), ('hide_ui', 'hide_all_ui_elements'),
                                   ('show_ui', 'show_all_ui_elements'), ('restore_ui', 'restore_ui_elements'))},
            'curve.smooth_span': ('curves.smooth', 'Maya command adapter not implemented'),
            'curve.straighten': ('curves.straighten', 'Maya command adapter not implemented'),
            'mesh.create_polygon': ('mesh_tools.create_polygon', 'Maya command adapter not implemented'),
            'mesh.connect_edges': ('mesh_tools.connect', 'Maya command adapter not implemented'),
            'curve.fillet_segments': ('curves.fillet', 'Maya command adapter not implemented'),
            'curve.fit_bspline': ('curves.fit_b_spline', 'Maya command adapter not implemented'),
            'selection.contiguous_edges': ('maya.common.select.contiguous_edges', 'Maya command adapter not implemented'),
            **{'mesh.create_' + kind: ('maya.common.create.polygon_primitives.' + kind,
                                       'Maya command adapter not implemented') for kind in ('pipe', 'helix', 'gear')},
            'snap.two_points': ('maya.common.modify.snap_align_objects.2_points_to_2_points',
                                'Maya command adapter not implemented'),
            'snap.three_points': ('maya.common.modify.snap_align_objects.3_points_to_3_points',
                                  'Maya command adapter not implemented'),
            'snap.point_to_point': ('maya.common.modify.snap_align_objects.point_to_point',
                                    'Whole-object translation between selected points is not implemented; Selection to Active snaps selected geometry instead'),
            'selection.grow_along_loop': ('maya.common.select.grow_along_loop', 'Maya command adapter not implemented'),
            'selection.shrink_along_loop': ('maya.common.select.shrink_along_loop', 'Maya command adapter not implemented'),
            'selection.similar': ('maya.common.select.similar',
                                  'Object/component similarity dispatch not implemented; vertex-normal filtering is only one criterion'),
            'edit.duplicate_special': ('maya.common.edit.duplicate_special',
                                       'Copy/instance choice and Duplicate Special transform settings are not implemented; Duplicate Linked always shares object data'),
            'modify.search_replace_names': ('maya.common.modify.search_and_replace_names',
                                            'Maya search/replace naming operation and target scope adaptation not implemented'),
            'mesh.cleanup_selection': ('mesh.cleanup', 'Complete cleanup selection and options not implemented'),
            'curve.move_seam': ('curves.move_seam', 'Maya command adapter not implemented'),
            'surface.move_seam': ('surfaces.move_seam', 'Maya command adapter not implemented'),
            'display.vertex_dots': ('maya.common.display.polygons.vertices', 'Maya command adapter not implemented'),
            'display.vertex_size': ('maya.common.display.polygons.vertex_size', 'Maya command adapter not implemented'),
            'modify.prefix_hierarchy_names': ('maya.common.modify.prefix_hierarchy_names',
                                              'Hierarchy prefix naming and target scope adaptation not implemented'),
            'display.show_modeling_toolkit': ('maya.common.windows.modeling_editors.modeling_toolkit',
                                              'Maya command adapter not implemented'),
            'mesh.transfer_attributes': ('mesh.transfer_attributes',
                                         'Attribute-set and source/target transfer adaptation not implemented'),
            'tool.mesh_target_weld': ('mesh_tools.target_weld', 'Maya command adapter not implemented'),
            'normals.set_vector': ('mesh_display.set_vertex_normal',
                                   'Absolute vertex-normal vector settings not implemented'),
            **{'sculpt.' + key: ('mesh_tools.sculpting_tools.' + key + '_tool', 'Maya command adapter not implemented')
               for key in ('sculpt', 'smooth', 'grab', 'pinch', 'flatten', 'scrape', 'bulge', 'freeze', 'fill')},
        }
        index = {node['id']: node for node in walk(tree)}
        current = {row['id']: row for row in walk(live)}
        for command, (old, reason) in edits.items():
            node = index['m3.' + command]
            active = current['m3.' + command]
            self.assertEqual((active['command'], active['kind'], active['enabled'], active['reason']),
                             (command, 'command', True, SPECS[command].difference))
            if command in {'selection.grow_along_loop', 'selection.shrink_along_loop'}:
                key = 'PERIOD' if command == 'selection.grow_along_loop' else 'COMMA'
                self.assertEqual((COMMANDS[command].key, COMMANDS[command].ctrl,
                                  COMMANDS[command].shift, COMMANDS[command].alt), (key, True, True, False))
            else:
                self.assertIsNone(COMMANDS[command].key)
            legacy_id = old if old.startswith('maya.') else 'maya.modeling.' + old
            node.update(id=legacy_id, kind='disabled', command='', enabled=False, reason=reason)
            for option in node['children']:
                self.assertEqual(option['id'], 'm3.' + command + '.options')
                option['id'] = node['id'] + '.options'
        hierarchy = index['m3.display.frame_children_all']
        self.assertEqual(hierarchy['command'], 'display.frame_children_all')
        added_commands.add(hierarchy['command'])
        hierarchy.update(id='maya.common.display.frame_selection_with_children_in_all_views',
                         command='display.frame_selected_all', reason=index['m3.display.frame_selected_all']['reason'])
        repeat = index['m3.edit.repeat_native']
        self.assertEqual((repeat['command'], repeat['kind'], repeat['label'], repeat['children']),
                         ('edit.repeat_native', 'command', 'Repeat', []))
        old_history = index['internal.blender.edit.section.f275669cbfdab6cb']['children']
        self.assertEqual([n['id'] for n in old_history], ['m3.edit.adjust_last_operation'])
        old_history.append(dict(repeat, label='Repeat Last Blender Operation'))
        repeat.update(id='maya.common.edit.repeat', kind='disabled', command='', enabled=False,
                      reason='Maya command adapter not implemented')
        option = index['m3.edit.duplicate_special.options']
        self.assertEqual((option['kind'], option['command'], option['enabled']),
                         ('command', 'edit.duplicate_special.options', True))
        added_commands.add(option['command'])
        option.update(kind='disabled', command='', enabled=False,
                      reason='Maya parameter adapter not implemented; main action is not invoked')
        border = index['m3.mesh.merge_border_edges']
        self.assertEqual((border['kind'], border['command'], border['enabled']),
                         ('command', 'mesh.merge_border_edges', True))
        parent, = (n for n in index.values() if border in n.get('children', ()))
        self.assertTrue(parent['id'].startswith('internal.blender.edit_mesh.'))
        parent['children'].remove(border)
        self.assertTrue(parent['children'])
        added_commands.add(border['command'])
        added_commands.update(edits)
        added_commands.add('display.modeling_toolkit')
        native = index['m3.display.modeling_toolbar']
        parent, = (n for n in index.values() if native in n.get('children', ()))
        self.assertTrue(parent['id'].startswith('internal.blender.mesh_tools.'))
        parent['children'].remove(native)
        toggle = index['m3.display.modeling_toolkit']
        self.assertEqual((toggle['command'], toggle['label']), ('display.modeling_toolkit', 'Hide Modeling Toolkit'))
        toggle.update(id=native['id'], command=native['command'],
                      reason='Toggle the current Blender 3D View toolbar; does not reproduce the Maya Modeling Toolkit panel.')
        for identifier, command, reason in (
                ('context.component_menu.select_similar', 'selection.similar',
                 'Target-bound Maya operation not implemented'),
                ('context.modeling_vertex.merge.target_weld', 'tool.mesh_target_weld',
                 'M2d-P04.TargetWeld / M3-P-TOOLS.MergeVertexTool: Target Weld and boundary pairing adapter not implemented'),
                *(('context.create_menu.' + kind, 'mesh.create_' + kind,
                   f'M2c-P03.{kind}: Maya creation workflow not implemented') for kind in ('pipe', 'helix', 'gear')),
                ('context.create.polygon', 'mesh.create_polygon',
                 'M2c-P01: Maya interactive polygon creation adapter not implemented'),
                ('context.modeling_edge_menu.connect_tool', 'mesh.connect_edges',
                 'Maya component semantics not safely adapted; retained placeholder'),
                ('context.modeling_edge.merge.target_weld', 'tool.mesh_target_weld',
                 'M2d-P04.TargetWeld / M3-P-TOOLS.MergeVertexTool: Target Weld and boundary pairing adapter not implemented'),
                ('context.modeling_edge.merge.border', 'mesh.merge_border_edges',
                 'M2d-P06.MergeBorderEdges: Maya boundary-edge pairing adapter not implemented; Merge by Distance is not equivalent'),
                ('context.modeling_object.weld', 'tool.mesh_target_weld',
                 'M2d-P04.TargetWeld: Full target weld tool deferred'),
                ('context.modeling_face_menu.target_weld', 'tool.mesh_target_weld',
                 'Maya component semantics not safely adapted; retained placeholder'),
                ('context.modeling_vertex.delete', 'mesh.delete_edge_vertex',
                 'M2d-P03.DeleteVertex: Maya vertex topology cleanup adapter not implemented'),
                ('context.modeling_edge.spin.flip', 'mesh.flip_triangle_edge',
                 'M2d-P03.FlipTriangleEdge: Dedicated triangle-edge eligibility adapter not implemented'),
                *(('context.modeling_object_menu.booleans.' + part, 'mesh.boolean_' + part,
                   'M3-P-MESH.' + part + ': Maya Boolean mode not implemented')
                  for part in ('slice', 'hole_punch', 'cut_out')),
                ('context.modeling_object_menu.booleans.split_edges', 'mesh.boolean_split_edges',
                 'M3-P-MESH.split_edges: Maya Boolean mode not implemented'),
                ('context.modeling_object_menu.separate', 'mesh.separate_shells',
                 'M2d-P02.separate: Object adaptation not implemented')):
            node = index[identifier]
            self.assertEqual((node['command'], node['kind'], node['enabled']), (command, 'command', True))
            node.update(kind='disabled', enabled=False, command='', reason=reason)

    def _restore_legacy_isolate_rows(self, tree):
        # Recreate only the verified earlier positions and disabled bodies.
        nodes = {node['id']: node for node in walk(tree)}
        for key, command in PANEL_ACTIONS.items():
            row = nodes['maya.pane.show.' + key]
            self.assertEqual((row['kind'], row['enabled'], row['command']), ('command', True, command))
            row.update(kind='disabled', enabled=False, command='', reason='Maya command adapter not implemented')
        attributes = nodes['maya.pane.view.image_plane.image_plane_attributes']
        self.assertEqual((attributes['kind'], attributes['command'], attributes['children']),
                         ('command', 'view.image_plane_attributes', []))
        attributes.update(kind='menu', presentation='list', command='', enabled=False,
                          reason='Image plane members require the live source camera')
        for suffix, command, indicator in (
                ('view.undo_view_change', 'view.undo_view_change', None),
                ('view.redo_view_change', 'view.redo_view_change', None),
                ('view.align_camera_to_polygon', 'view.align_camera_to_polygon', None),
                ('view.view_along_axis.x', 'view.along_pos_x', None),
                ('view.view_along_axis.y', 'view.along_pos_y', None),
                ('view.view_along_axis.z', 'view.along_pos_z', None),
                ('view.view_along_axis.x_5085433e20_2', 'view.along_neg_x', None),
                ('view.view_along_axis.y_00f71fe0b8_2', 'view.along_neg_y', None),
                ('view.view_along_axis.z_29d532c96c_2', 'view.along_neg_z', None),
                ('view.camera_tools.tumble_tool', 'view.tumble', None),
                ('view.camera_tools.track_tool', 'view.track', None),
                ('view.camera_tools.dolly_tool', 'view.dolly', None),
                ('view.camera_tools.zoom_tool', 'view.zoom_box', None),
                ('view.camera_tools.roll_tool', 'view.roll', None),
                ('view.camera_tools.fly_tool', 'view.fly', None),
                ('view.camera_tools.walk_tool', 'view.walk', None),
                ('view.select_camera', 'view.select_camera', None),
                ('view.camera_attribute_editor', 'view.camera_attribute_editor', None),
                ('view.image_plane.import_image', 'view.import_image', None),
                ('view.image_plane.import_movie', 'view.import_movie', None),
                ('view.look_at_selection', 'view.look_at_selection', None),
                ('view.create_camera_from_view', 'view.create_camera_from_view', None),
                ('view.cycle_through_cameras', 'view.cycle_through_cameras', None),
                ('shading.x_ray_joints', 'view.x_ray_joints', 'checkbox'),
                ('shading.depth_of_field', 'view.depth_of_field', 'checkbox'),
                ('shading.hardware_texturing', 'view.hardware_texturing', 'checkbox'),
                ('shading.use_default_material', 'view.use_default_material', 'checkbox'),
                ('view.center_view_of_selection', 'view.center_selected', None),
                ('view.frame_selection_with_children', 'view.frame_children', None),
                ('view.camera_settings.perspective_orthographic', 'view.persportho', 'checkbox'),
                ('view.camera_settings.gate_mask', 'view.gate_mask', 'checkbox'),
                *(('view.predefined_bookmarks.' + view, 'view.' + action, None)
                  for view, action in (('perspective', 'perspective'), ('front', 'front'), ('top', 'top'),
                                       ('right_side', 'side'), ('left_side', 'left'), ('back', 'back'),
                                       ('bottom', 'bottom'))),
                ('lighting.use_all_lights', 'view.scene_lights', 'radio'),
                ('lighting.use_default_lighting', 'view.default_lighting', 'radio'),
                ('lighting.use_flat_lighting', 'view.flat_lighting', 'radio'),
                ('lighting.shadows', 'view.shadows', 'checkbox'),
                ('shading.backface_culling', 'display.backface_culling', 'checkbox'),
                ('shading.wireframe_on_shaded', 'display.wire_overlay', 'checkbox')):
            row = nodes['maya.pane.' + suffix]
            self.assertEqual((row['kind'], row['command'], row.get('indicator')), ('command', command, indicator))
            row.update(kind='disabled', enabled=False, command='', reason='Maya command adapter not implemented')
        xray = nodes['m3.display.xray']
        self.assertEqual((xray['command'], xray['indicator']), ('display.xray', 'checkbox'))
        previous = dict(xray, reason='Uses the separate Blender solid/wireframe X-Ray setting in the current viewport.')
        del previous['indicator'], previous['checked']
        nodes['internal.blender.display.section.d4b8c85fb34d9152']['children'].insert(17, previous)
        xray.update(id='maya.pane.shading.x_ray', kind='disabled', enabled=False,
                    command='', reason='Maya command adapter not implemented')
        for name in HUD_ROWS:
            row = nodes['maya.common.display.heads_up_display.' + name]
            self.assertEqual((row['command'], row['enabled'], row['kind'], row['indicator']),
                             ('display.hud_' + name, True, 'command', 'checkbox'))
            row.update(kind='disabled', enabled=False, command='', reason='Maya command adapter not implemented')
        native = nodes['internal.blender.display.section.cae567d51593732b']['children']
        self.assertEqual([n['command'] for n in native], ['display.isolate_remove'])
        view = nodes['maya.pane.show.isolate_select']['children'][0]
        self.assertEqual((view['command'], view['indicator'], view['checked']), ('display.isolate', 'checkbox', False))
        old_view = dict(view, label='Toggle Local View')
        del old_view['indicator'], old_view['checked']
        native.insert(0, old_view)
        for command, suffix in {'isolate': 'isolate_select.view_selected', **PANEL_ROWS}.items():
            row = nodes['m3.display.' + command]
            self.assertEqual((row['command'], row['enabled'], row['kind']), ('display.' + command, True, 'command'))
            if command == 'viewport_grid':
                # Options keeps its own disabled action and is keyed by its parent row.
                self.assertEqual(row['children'][0]['id'], row['id'] + '.options')
                row['children'][0]['id'] = 'maya.pane.show.viewport.grid.options'
            row.update(id='maya.pane.show.' + suffix, kind='disabled', enabled=False,
                       command='', reason='Maya command adapter not implemented')

    def test_fixed_viewport_actions_reject_non_viewports_and_dynamic_names(self):
        from unittest.mock import patch
        import axismeld
        from axismeld import hotbox_runtime, viewport_actions, playblast_display
        # Allow the Maya layout so the region check itself must reject HEADER.
        layout = SimpleNamespace(is_maya=lambda context: True, is_maya_panel=lambda context: True)
        # Camera cuts and fog define operators on import. Keep their actual guards and
        # dispatch, providing only registration types without an executable bpy.ops.
        props = SimpleNamespace(**{kind + 'Property': lambda **kwargs: None for kind in
                                   ('Bool', 'Enum', 'Int', 'String', 'Float', 'FloatVector')})
        bpy = SimpleNamespace(types=SimpleNamespace(Operator=object), props=props)
        # Restore package attributes as well as sys.modules after lazy imports.
        self.enterContext(patch.dict(vars(axismeld)))
        self.enterContext(patch.dict(sys.modules, {'bl_ui.space_axismeld_layout': layout,
                                                   'bpy': bpy, 'bpy.props': props}))
        from axismeld.commands import COMMANDS
        source = (ROOT / 'source/blender/editors/space_view3d/view3d_axismeld_hotbox_model.cc').read_text()
        commands = {*PANEL_ACTIONS.values(), 'view.scene_lights', 'view.no_scene_lights', 'view.default_lighting',
                    'view.flat_lighting', 'view.shadows', 'view.select_camera', 'view.persportho',
                    'view.gate_mask', 'view.safe_areas', 'view.frame_children', 'view.center_selected',
                    'view.create_camera_from_view', 'view.cycle_through_cameras', 'view.look_at_selection',
                    'view.align_camera_to_polygon', 'view.along_pos_x', 'view.along_pos_y',
                    'view.along_pos_z', 'view.along_neg_x', 'view.along_neg_y', 'view.along_neg_z',
                    'view.x_ray_joints', 'view.depth_of_field', 'view.hardware_texturing', 'view.use_default_material',
                    'view.undo_view_change', 'view.redo_view_change', 'view.apply_shading', 'view.default_view',
                    'view.ignore_2d_pan_zoom', 'view.film_gate', 'view.camera_pan_zoom',
                    'view.camera_pan_zoom_values', 'view.clip_range', 'view.find_orthographic_camera',
                    'view.find_perspective_camera', 'view.lock_camera', 'view.x_ray_active_components',
                    'view.flat_shade_all', 'view.smooth_wireframe', 'view.cycle_rig_display',
                    'view.undoable_movement', 'display.isolation_previous', 'view.selected_lights',
                    'view.resolution_gate', 'view.field_chart', 'view.preview_material',
                    'view.flat_shade_selected', 'view.camera_thirds', 'view.find_camera_cut',
                    'view.film_fit_horizontal', 'view.hardware_fog', 'view.no_gate', 'view.viewport_hud',
                    'view.two_sided_lighting', 'view.film_origin', 'view.film_fit_overscan',
                    'view.film_pivot', 'view.hardware_fog.options', 'view.previous_camera_cut',
                    'view.film_fit_fill', 'view.film_fit_vertical', 'view.next_camera_cut',
                    'view.sequence_time', 'view.scene_world', 'view.camera_frame_center',
                    'view.mesh_bounds', 'view.shaded_selected'}
        # R669/R895: Playblast has a separate table with an exact command-to-row binding.
        playblast = {'playblast.' + key for key in (
            'all armature blue_pencil camera clip_ghosts construction_planes controllers curve curves '
            'dimensions dynamic_constraints dynamics effects empty fluids follicles font geometry '
            'grease_pencil grid handles hold_outs hud ik_handles image_planes lattice light light_probe '
            'lighting mesh meta motion_trails ncloths none nparticles nrigids nurbs_cvs nurbs_hulls '
            'override particle_instancers pivots plugin_shapes plugins pointcloud rigging '
            'selection_highlighting speaker subdiv_surfaces surf texture_placements utilities volume'
        ).split()}
        self.assertEqual(set(playblast_display.ROWS), playblast)
        bindings = source.split('playblast_rows[] = {', 1)[1].split('};', 1)[0]
        self.assertCountEqual(re.findall(r'\{"([^"]+)", "([^"]+)"\}', bindings),
                              [(key, row[0]) for key, row in playblast_display.ROWS.items()])
        commands.update(playblast)
        self.assertEqual(commands, set(viewport_actions.COMMANDS))
        # Count the declaration, not the later row and parent checks.
        source = source[:source.index('};', source.index('std::unordered_set<std::string> commands ='))]
        context = SimpleNamespace(area=SimpleNamespace(type='VIEW_3D'), region=SimpleNamespace(type='HEADER'),
                                  space_data=SimpleNamespace(type='VIEW_3D'))
        defaults = {'view.camera_pan_zoom': 'BACK_SLASH', 'view.default_view': 'HOME', 'view.scene_lights': 'SEVEN',
                    'view.persportho': 'P', 'view.cycle_rig_display': 'A',
                    'view.create_camera_from_view': 'C', 'view.use_default_material': 'FIVE',
                    'view.undo_view_change': 'LEFT_BRACKET', 'view.redo_view_change': 'RIGHT_BRACKET'}
        for key in sorted(commands):
            self.assertEqual(COMMANDS[key].key, defaults.get(key), key)
            self.assertEqual(COMMANDS[key].alt, key in {'view.persportho', 'view.cycle_rig_display'})
            chord = key in {'view.create_camera_from_view', 'view.use_default_material'}
            self.assertEqual((COMMANDS[key].ctrl, COMMANDS[key].shift), (chord, chord))
            self.assertEqual(source.count('"' + key + '"'), 0 if key in playblast else 1, key)
            self.assertIn(key, hotbox_runtime.SUPPORTED_COMMANDS)
            self.assertFalse(viewport_actions.available(context, key)[0])
            self.assertEqual(viewport_actions.run(context, key), {'CANCELLED'})
            self.assertNotIn(key + '.custom', hotbox_runtime.SUPPORTED_COMMANDS)
        context.region.type = 'WINDOW'
        self.assertEqual(viewport_actions.run(context, 'display.preset_delete.custom'), {'CANCELLED'})

    def test_new_catalog_keeps_the_verified_hotbox_tree_and_command_boundary(self):
        from axismeld.commands import COMMANDS
        from axismeld.hotbox_catalog import default_catalog
        from axismeld.menubar_catalog import build_menubar
        # Verified against 80a58c2c7cf (previous normalized tree 4775a154).
        # 53b234ec790 changes only the Q ring and its constraint list. The next
        # revision changes only 186 disabled tool explanations. Keep these
        # explanations in the fingerprint along with the original Maya fixes.
        expected_tree = '00389bea6f0ea86f80c296525123e4f41ab7a5f4b8c8f543116acc04afbf1c75'
        expected_commands = '40dc0b53a83508d66d7c31f628e5dd53a47982e7273bfec241c93f2ad3a08b72'
        # Independently approved context menus extend the hotbox itself, not the
        # application menu. Preserve the old complete-tree fingerprint as well
        # as checking that application-menu construction mutates neither tree.
        added_roots = {'context.convert', 'context.convert_menu', 'context.history'}
        added_commands = {'context.conversion_hotbox', 'context.tool_hotbox',
                          'file.open', 'file.save_as', 'view.tool_settings'}
        tool_settings = {f'tools.{tool}_menu.options' for tool in ('move', 'rotate', 'scale')}
        dialog_leaves = {'maya.common.file.open_scene': 'file.open',
                         'maya.common.file.save_scene_as': 'file.save_as'}
        dialog_leaves.update({'maya.common.windows.settings_preferences.' + key: 'preferences.' + key
                              for key in ('preferences', 'hotkey_editor', 'color_settings', 'shelf_editor',
                                          'plug_in_manager')})
        dialog_leaves.update({'maya.common.windows.outliner': 'editor.outliner',
                              'maya.common.windows.animation_editors.graph_editor': 'editor.graph',
                              'maya.common.windows.animation_editors.dope_sheet': 'editor.dopesheet'})
        dialog_leaves.update({'maya.common.windows.general_editors.' + suffix: 'properties.' + key
                              for suffix, key in (('attribute_editor', 'attribute'),
                                                  ('channel_box_layer_editor', 'channel'),
                                                  ('tool_settings', 'tool_settings'))})
        dialog_leaves.update({'maya.pane.panels.panel.' + key: 'panel.' + key
                              for key in ('outliner', 'graph_editor', 'dope_sheet', 'content_browser', 'render_view')})
        dialog_leaves.update({'maya.common.create.cameras.camera': 'create.camera',
                              'maya.common.create.lights.directional_light': 'create.light_sun',
                              'maya.common.create.lights.point_light': 'create.light_point',
                              'maya.common.create.lights.spot_light': 'create.light_spot',
                              'maya.common.create.lights.area_light': 'create.light_area',
                              'maya.pane.panels.layouts.single_pane': 'panel.single_pane',
                              'maya.pane.panels.layouts.four_panes': 'panel.four_panes'})
        dialog_leaves.update({'maya.pane.panels.layouts.' + action: 'panel.' + action for action in
                              ('two_panes_side_by_side', 'two_panes_stacked', 'previous_arrangement',
                               'next_arrangement')})
        dialog_leaves.update({'maya.pane.panels.layouts.three_panes_split_' + side:
                              'panel.three_panes_split_' + side for side in ('top', 'bottom', 'left', 'right')})
        dialog_leaves['maya.pane.panels.look_through_selected'] = 'view.look_through_selected'
        dialog_leaves['maya.pane.panels.tear_off_copy'] = 'panel.tear_off_copy'
        dialog_leaves.update({'maya.common.select.components.' + domain: 'selection.' + domain + '_mode'
                              for domain in ('vertex', 'edge', 'face')})
        transform_options = {'maya.common.modify.transformation_tools.' + name + '_tool.options':
                             'transform.' + name + '.options' for name in ('move', 'rotate', 'scale')}
        conversion_leaves = {'m3.selection.convert_' + domain for domain in ('vert', 'edge', 'face')}
        def legacy_nodes(nodes):
            result = []
            for node in nodes:
                if node['id'] in added_roots:
                    continue
                node = dict(node, children=legacy_nodes(node['children']))
                if node['id'] == 'm3.edit.duplicate':
                    self.assertEqual(node['reason'],
                                     'In Mesh Edit Mode, duplicate whole objects and keep the original components selected.')
                    node['reason'] = 'Uses Blender native selection, geometry and parameter semantics.'
                if node['id'] == 'm3.display.isolate':
                    self.assertEqual(node['reason'],
                                     'Toggle isolation in this viewport. To save the group with the scene, '
                                     'choose Bookmark Current Objects.')
                    node['reason'] = 'Blender Local View isolation, not a saved Maya isolate-set network.'
                if node['id'] == 'maya.pane.show.isolate_select.bookmarks':
                    self.assertEqual(node['reason'], 'Manage named bookmarks in the viewport Show menu.')
                    node['reason'] = ('Dynamic Maya bookmark enumeration failed in the audited capture; '
                                      'fixed actions retained')
                if node['id'] in tool_settings:
                    # Pin the original tree while authorizing only these three bodies.
                    self.assertEqual((node['kind'], node['enabled'], node['command'], node['reason']),
                                     ('command', True, 'view.tool_settings', ''))
                    node.update(kind='disabled', enabled=False, command='',
                                reason='M1-P08: This menu cannot open tool settings yet')
                if node['id'] in transform_options:
                    self.assertEqual((node['kind'], node['command'], node['enabled']),
                                     ('command', transform_options[node['id']], True))
                    node.update(kind='disabled', enabled=False, command='',
                                reason='Maya parameter adapter not implemented; main action is not invoked')
                if node['id'] in dialog_leaves:
                    self.assertEqual(node['kind'], 'command')
                    self.assertTrue(node['enabled'])
                    self.assertEqual(node['command'], dialog_leaves[node['id']])
                    # Normalize only the approved dialog bodies; Options, label,
                    # identity, placement and every other old node stay pinned.
                    node.update(kind='disabled', enabled=False, command='',
                                reason='Maya command adapter not implemented')
                if node['id'] in conversion_leaves:
                    # The approved conversion behavior corrected only this
                    # explanation on these three existing native rows. Keep
                    # every other field and the original whole-tree golden.
                    self.assertEqual(node['reason'],
                                     "Higher domains select incident components; lower domains retain "
                                     "the source components' vertices or edges.")
                    node['reason'] = ('Uses Blender selection expansion when changing domain; '
                                      'contained/perimeter rules differ.')
                result.append(node)
            return result
        before = default_catalog()
        # Check the two explicit alternatives before normalizing to the historical tree.
        # Only the Edit command has a default shortcut.
        additions = [(owner['id'], i, owner['children']) for owner in walk(before)
                     for i, child in enumerate(owner.get('children', ()))
                     if child['id'] == 'm3.mesh.duplicate_whole']
        self.assertEqual(len(additions), 1)
        owner, index, siblings = additions[0]
        self.assertEqual(owner, 'internal.blender.edit_mesh.section.72eac5f99dc5dc6b')
        self.assertEqual([node['id'] for node in siblings[index + 2:]],
                         ['m3.mesh.connect_components', 'm3.mesh.bridge_faces'])
        self.assertEqual(siblings[index - 1]['id'], 'm3.mesh.edge_split')
        self.assertEqual(siblings[index], {
            'id': 'm3.mesh.duplicate_whole', 'label': 'Duplicate Whole Objects', 'kind': 'command',
            'command': 'mesh.duplicate_whole', 'enabled': True, 'children': [],
            'reason': ('Duplicate the entire object for each edited mesh with selected components. '
                       'Keep editing the original selection.'),
        })
        self.assertEqual(siblings[index + 1], {
            'id': 'm3.mesh.duplicate_components', 'label': 'Duplicate Components in Place', 'kind': 'command',
            'command': 'mesh.duplicate_components', 'enabled': True, 'children': [],
            'reason': 'Duplicate the selected mesh components in place and select their copies.',
        })
        self.assertIsNone(COMMANDS['mesh.duplicate_components'].key)
        added_roots.add('m3.mesh.duplicate_components')
        added_commands.add('mesh.duplicate_components')
        self.assertIsNone(COMMANDS['mesh.duplicate_whole'].key)
        added_roots.add('m3.mesh.duplicate_whole')
        added_commands.add('mesh.duplicate_whole')
        # These keys switch UI state through dedicated operators. Keep the original
        # command fingerprint and ensure none leaked into the hotbox dispatch list.
        sets = {'view.menu_set_' + name for name in ('modeling', 'rigging', 'animation', 'fx', 'rendering')}
        from axismeld.hotbox_runtime import SUPPORTED_COMMANDS
        sets.update(('view.swap_attribute_channel', 'view.maximize_panel', 'view.focus_panel'))
        self.assertTrue(sets.isdisjoint(SUPPORTED_COMMANDS))
        self.assertTrue(sets.isdisjoint(node.get('command') for node in walk(before)))
        added_commands.update(sets)
        added_commands.update('display.' + key for key in PANEL_ROWS)
        added_commands.update(PANEL_ACTIONS.values())
        self.assertEqual(COMMANDS['view.material_preview'].key, 'SIX')
        self.assertNotIn('view.material_preview', SUPPORTED_COMMANDS)
        added_commands.update(('view.scene_lights', 'view.material_preview', 'view.default_lighting',
                               'view.flat_lighting', 'view.shadows', 'view.select_camera', 'view.persportho',
                               'view.gate_mask', 'view.safe_areas', 'view.frame_children', 'view.center_selected',
                               'view.create_camera_from_view', 'view.cycle_through_cameras', 'view.look_at_selection',
                               'view.align_camera_to_polygon', 'view.along_pos_x', 'view.along_pos_y',
                               'view.along_pos_z', 'view.along_neg_x', 'view.along_neg_y', 'view.along_neg_z',
                               'view.x_ray_joints', 'view.depth_of_field', 'view.hardware_texturing', 'view.use_default_material',
                               'view.undo_view_change', 'view.redo_view_change'))
        added_commands.update('display.hud_' + name for name in HUD_ROWS)
        command_ids = set(COMMANDS)
        self.assertTrue(added_commands <= command_ids)
        for _ in range(2):
            build_menubar()
            self.assertEqual(default_catalog(), before)
            self.assertEqual(set(COMMANDS), command_ids)
            file_baseline = self._before_file_cleanup(default_catalog())
            historical = self._before_sculpt_retirement(self._before_015_catalog(file_baseline))
            old_ids = self._before_017_shortcuts()
            projected = self._restore_december_catalog(deepcopy(historical), old_ids, added_commands)
            normalized = legacy_nodes(projected)
            self._restore_legacy_isolate_rows(normalized)
            self._restore_legacy_modeling_rows(normalized, added_commands, historical)
            serialized = json.dumps(normalized, sort_keys=True, separators=(',', ':')).encode()
            self.assertEqual(hashlib.sha256(serialized).hexdigest(), expected_tree)
            self.assertEqual(hashlib.sha256('\n'.join(sorted(old_ids - added_commands)).encode()).hexdigest(),
                             expected_commands)

    def test_isolate_select_keeps_one_native_dispatch_per_action(self):
        from axismeld.commands import COMMANDS
        from axismeld.hotbox_catalog import default_catalog
        from axismeld.hotbox_runtime import SUPPORTED_COMMANDS
        from axismeld.modeling_common import SPECS
        rows = list(walk(default_catalog()))
        specs = {spec.id: spec for spec in SPECS}
        for key, label in (('display.isolate', 'View Selected'),
                           ('display.isolate_load', 'Load Selected Objects'),
                           ('display.isolate_add', 'Add Selected Objects'),
                           ('display.isolate_subtract', 'Remove Selected Objects'),
                           ('display.isolate_remove', 'Remove from Local View')):
            self.assertIn(key, SUPPORTED_COMMANDS)
            self.assertEqual([node['label'] for node in rows if node.get('command') == key], [label])
            self.assertEqual(len(specs[key].calls), 1)
        shortcut = COMMANDS['display.isolate']
        self.assertEqual((shortcut.key, shortcut.ctrl, shortcut.alt, shortcut.shift, shortcut.oskey),
                         ('ONE', True, False, False, False))
        view = specs['display.isolate'].calls[0]
        self.assertEqual((view.operator, view.invoke, view.undo), ('view3d.localview', True, False))
        self.assertEqual(dict(view.kwargs), {'frame_selected': False, 'allow_empty': True})
        self.assertEqual(view.modes, ('OBJECT', 'EDIT_MESH', 'EDIT_CURVE', 'EDIT_SURFACE', 'EDIT_LATTICE'))
        for suffix, action in (('load', 'LOAD'), ('add', 'ADD'), ('subtract', 'REMOVE')):
            member = specs['display.isolate_' + suffix].calls[0]
            self.assertEqual((member.operator, member.modes, member.undo, dict(member.kwargs)),
                             ('view3d.axismeld_isolate_members', ('OBJECT',), False, {'action': action}))
        remove = specs['display.isolate_remove']
        self.assertEqual(remove.requires, 'selection')
        self.assertEqual((remove.calls[0].operator, remove.calls[0].modes, remove.calls[0].undo),
                         ('view3d.localview_remove_from', ('OBJECT',), False))

    def test_authorized_maya_corrections_keep_native_actions_in_extensions(self):
        from axismeld.hotbox_catalog import default_catalog
        nodes = {node['id']: node for node in walk(default_catalog())}
        extension = nodes['internal.blender']
        extension_nodes = {node['id']: node for node in walk((extension,))}
        for maya_id, native_id, label, command in (
                ('m3.snap.point_to_point', 'snap.selected_to_active', 'Selection to Active', 'snap.point_to_point'),
                ('m3.edit.duplicate_special', 'edit.duplicate_linked', 'Duplicate Linked', 'edit.duplicate_special')):
            row = nodes[maya_id]
            self.assertEqual(row['kind'], 'command')
            self.assertTrue(row['enabled'])
            self.assertEqual(row['command'], command)
            self.assertEqual([child['id'] for child in row['children']], [maya_id + '.options'])
            option = row['children'][0]
            self.assertEqual(option['kind'], 'command')
            self.assertTrue(option['enabled'])
            self.assertEqual(option['command'], command + '.options')
            native = extension_nodes['m3.' + native_id]
            self.assertEqual(native['kind'], 'command')
            self.assertEqual(native['command'], native_id)
            self.assertEqual(native['label'], label)

    def test_preferences_are_shared_non_replayable_and_row_scoped(self):
        from axismeld import hotbox_runtime, window_preferences
        from axismeld.hotbox_catalog import command_policy
        from axismeld.menubar_catalog import build_menubar
        main = {item['id']: item for item in walk(build_menubar()['menus'])}
        snapshot = hotbox_runtime.make_snapshot(generation=1)
        hot = {item['id']: item for item in walk(snapshot['menus'])}
        expected = {'preferences': 'INTERFACE', 'hotkey_editor': 'KEYMAP', 'color_settings': 'THEMES',
                    'shelf_editor': None, 'plug_in_manager': 'ADDONS',
                    'marking_menu_editor': None, 'panel_editor': None}
        self.assertEqual(set(window_preferences.COMMANDS), {'preferences.' + name for name in expected})
        for name, section in expected.items():
            key = 'preferences.' + name
            row = 'maya.common.windows.settings_preferences.' + name
            self.assertEqual(window_preferences.COMMANDS[key][1], section)
            self.assertIn(key, hotbox_runtime.SUPPORTED_COMMANDS)
            self.assertEqual(command_policy(key), (True, False))
            self.assertEqual((hot[row]['kind'], hot[row]['command']), ('command', key))
            if name == 'preferences':
                self.assertEqual((main[row]['kind'], main[row]['native_key']), ('native', 'windows.preferences'))
            else:
                self.assertEqual((main[row]['kind'], main[row]['command']), ('command', key))
        hotbox_runtime.validate_snapshot(snapshot)
        hot['maya.common.windows.settings_preferences.shelf_editor']['command'] = 'preferences.hotkey_editor'
        with self.assertRaises(ValueError):
            hotbox_runtime.validate_snapshot(snapshot)

    def test_native_application_actions_cannot_be_smuggled_into_hotbox_json(self):
        from axismeld.menubar_catalog import build_menubar
        from axismeld.hotbox_runtime import make_snapshot, validate_snapshot
        build_menubar()
        for command in ('file.save', 'file.import', 'wm.open_mainfile', 'wm.quit_blender',
                        'properties.attribute', 'properties.channel', 'properties.tool_settings',
                        'editor.outliner', 'editor.graph', 'editor.dopesheet', 'preferences.preferences',
                        'create.camera', 'create.light_area', 'panel.four_panes', 'view.safe_areas', 'view.gate_mask'):
            snapshot = make_snapshot(generation=1)
            leaf = next(node for node in walk(snapshot['menus']) if node['kind'] == 'command')
            leaf['command'] = command
            with self.subTest(command=command), self.assertRaises(ValueError):
                validate_snapshot(snapshot)

    def test_transform_options_belong_only_to_their_tool(self):
        from axismeld.hotbox_runtime import make_snapshot, validate_snapshot
        for key in ('move', 'rotate', 'scale'):
            snapshot = make_snapshot(generation=1)
            parent = next(node for node in walk(snapshot['menus'])
                          if node['id'] == 'maya.common.modify.transformation_tools.' + key + '_tool')
            option, = parent['children']
            self.assertEqual(option['command'], 'transform.' + key + '.options')
            parent['command'] = 'tool.select'
            with self.assertRaisesRegex(ValueError, 'transformation option'):
                validate_snapshot(snapshot)

    def test_assembled_native_dynamic_entries_retain_original_menu_dispatch(self):
        from axismeld.menubar_catalog import build_menubar
        from axismeld.menubar_native import draw_native
        keys = {node.get('native_key') for node in walk(build_menubar()['menus'])}
        expected = {
            'file.import': 'TOPBAR_MT_file_import',
            'file.export': 'TOPBAR_MT_file_export',
            'file.export_selection': 'AXISMELD_MT_export_selection',
            'file.recent': 'TOPBAR_MT_file_open_recent',
            'edit.undo_history': 'TOPBAR_MT_undo_history',
        }
        class NativeRegistryProbe:
            def __init__(self):
                self.calls = []
                self.append_events = []
            def row(self, *, align=False):
                return self
            def menu(self, identifier, **kwargs):
                self.calls.append(identifier)
                # Represents a live registration appended to an existing class.
                # The new assembly must dispatch that class, not copy its rows.
                if identifier in expected.values():
                    self.append_events.append(identifier)
        context = SimpleNamespace()
        for key, identifier in expected.items():
            with self.subTest(key=key):
                self.assertIn(key, keys)
                layout = NativeRegistryProbe()
                draw_native(layout, context, key, text='Native provider', icon='NONE')
                self.assertEqual(layout.calls, [identifier])
                self.assertEqual(layout.append_events, [identifier])

    def test_blender_additions_live_under_actual_editor_and_display_purposes(self):
        from axismeld.menubar_catalog import build_menubar
        paths = {}
        def collect(nodes, parent=()):
            for node in nodes:
                path = parent + (node['label'],)
                for field in ('command', 'native_key', 'action_key'):
                    if node.get(field):
                        paths.setdefault(node[field], []).append(path)
                collect(node.get('children', ()), path)
        collect(build_menubar()['menus'])
        # These are user-facing purposes, not registry section names or hashes.
        # R727 reuses the captured Windows entry. Keep the original shelf ID and
        # reject the old duplicate under Modeling Editors.
        self.assertEqual(paths['editor.geometry_nodes'],
                         [('Windows', 'Geometry Node Editor (New Window)')])
        geometry_row, = (node for node in walk(build_menubar()['menus'])
                         if node.get('action_key') == 'editor.geometry_nodes')
        self.assertEqual(geometry_row['id'], 'maya.common.windows.bifrost_graph_editor')
        expected = {
            'editor.shader': ('Windows', 'Rendering Editors'),
            'editor.compositor': ('Windows', 'Rendering Editors'),
            'editor.nla': ('Windows', 'Animation Editors'),
            'editor.sequencer': ('Windows', 'Animation Editors'),
            'windows.workspace_next': ('Windows', 'Workspaces'),
            'windows.defaults': ('Windows', 'Settings/Preferences'),
            'display.type_meta': ('Display', 'Viewport Settings', 'Object Types'),
            'display.xray': ('Display', 'Viewport Settings', 'Shading'),
        }
        for capability, prefix in expected.items():
            with self.subTest(capability=capability):
                self.assertTrue(any(path[:len(prefix)] == prefix for path in paths[capability]))

    def test_plugin_trees_and_unadapted_dynamic_directories_are_retained(self):
        from axismeld.menubar_catalog import build_menubar
        from axismeld.menubar_reference import REFERENCE_MENUS, PLUGIN_DEPENDENCIES
        catalog = build_menubar()
        actual = {node['id']: node for node in walk(catalog['menus'])}
        reference = {node['id']: node for node in walk(REFERENCE_MENUS)}
        # R861/R890: the archival Maya capture retains the retired cloud services.
        flow = {'menubar.flow', 'maya.menubar.flow.flow_wedging',
                'maya.menubar.flow.flow_wedging.create_new_job',
                'maya.menubar.flow.flow_wedging.open_job_monitor', 'maya.menubar.flow.open_web_monitor'}
        self.assertIn('menubar.flow', PLUGIN_DEPENDENCIES)
        self.assertEqual({n['id'] for n in walk((reference['menubar.flow'],))}, flow)
        retired = flow | {'maya.modeling.generate.' + key for key in
                          ('cloud_services', 'character_generator', 'recap')}
        self.assertTrue(retired <= reference.keys())
        self.assertFalse(retired & actual.keys())
        self.assertEqual(len(catalog['sets']), 5)
        for group in catalog['sets'].values():
            self.assertNotIn('menubar.flow', group)
            # The native renderer projection still uses the original Arnold source IDs.
            self.assertEqual(group.count('menubar.arnold'), 1)
        for identifier in PLUGIN_DEPENDENCIES.keys() - {'menubar.flow'}:
            with self.subTest(plugin_node=identifier):
                self.assertIn(identifier, actual)
                expected_descendants = {node['id'] for node in walk((reference[identifier],))}
                self.assertTrue(expected_descendants <= {node['id'] for node in walk((actual[identifier],))})
        for item in ('recent_projects', 'recent_increments'):
            node = actual['maya.common.file.' + item]
            self.assertEqual((node['kind'], node['native_key']), ('native', 'file.' + item))
            self.assertTrue(node.get('dynamic'))
            self.assertFalse(node.get('command'))
        for path in (('Select', 'Quick Select Sets'),
                     ('Lighting/Shading', 'Assign Existing Material')):
            node = next(node for node in actual.values() if tuple(node.get('path', ())) == path)
            self.assertEqual(node['kind'], 'menu', path)
            self.assertTrue(node.get('dynamic'), path)
            self.assertFalse(node.get('native_key'), path)
            self.assertFalse(node.get('command'), path)

    def test_core_topbar_source_retains_original_classes_for_external_callers(self):
        import ast
        tree = ast.parse((ROOT / 'scripts/startup/bl_ui/space_topbar.py').read_text(encoding='utf-8'))
        classes = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}
        self.assertTrue({'TOPBAR_MT_file','TOPBAR_MT_edit','TOPBAR_MT_render','TOPBAR_MT_window',
                         'TOPBAR_MT_help','TOPBAR_MT_file_import','TOPBAR_MT_file_export'} <= classes)


if __name__ == '__main__':
    unittest.main(verbosity=2)
