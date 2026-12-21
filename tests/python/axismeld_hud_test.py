# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""HUD menu identities, setting ownership, state readback and native dispatch boundaries."""
from copy import deepcopy
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'scripts/modules'), str(ROOT / 'tests/python')]

import axismeld
from axismeld import hotbox_runtime, menubar_runtime, translations, viewport_hud as hud
from axismeld.commands import COMMANDS
from axismeld.hotbox_catalog import default_catalog, command_policy
from axismeld.menubar_catalog import _walk, build_menubar
from axismeld.workspace_menu_catalog import build_workspace_menubar

PREFIX = 'maya.common.display.heads_up_display.'
IDS = ('camera_names', 'current_frame', 'evaluation', 'frame_rate', 'object_details',
       'origin_axis', 'poly_count', 'view_axis', 'viewcube', 'in_view_editors')
READOUTS = ('animation_details', 'focal_length', 'scene_timecode', 'select_details', 'symmetry', 'viewport_renderer',
            'particle_count', 'caps_lock', 'current_asset', 'in_view_messages', 'cache', 'material_loading',
            'hik_details', 'xgen_info')
IDS += READOUTS


def context():
    overlay = NS(show_overlays=True, show_text=True, show_performance=False, show_stats=False,
                 show_axis_x=True, show_axis_y=False, show_axis_z=True)
    view = NS(bl_rna=NS(properties={'axismeld_hud_readouts': NS(hard_max=(1 << len(READOUTS)) - 1)}),
              type='VIEW_3D', overlay=overlay, show_region_hud=True, axismeld_hud_readouts=0,
              show_gizmo=True, show_gizmo_navigate=True, use_local_camera=False, camera=None,
              id_data=NS(session_uid=25), as_pointer=lambda: id(overlay))
    camera = NS(type='CAMERA', data=NS(show_name=False, is_editable=True, is_property_readonly=lambda prop: False))
    prefs = NS(show_object_info=True, show_playback_fps=True, mini_axis_type='GIZMO')
    return NS(window=NS(parent=None), window_manager=NS(keyconfigs=NS(active=NS(name='AxisMeld_Maya_2026'))),
              mode='OBJECT', active_object=None, selected_objects=(), region=NS(type='WINDOW'),
              area=NS(type='VIEW_3D', tag_redraw=lambda: None, regions=[NS(type='HUD')]),
              scene=NS(camera=camera), preferences=NS(view=prefs), space_data=view)


class HudTests(unittest.TestCase):
    def setUp(self):
        self.ctx = context()
        self.enterContext(patch.object(sys, 'platform', 'win32'))

    def test_readout_limits(self):
        view = self.ctx.space_data
        view.bl_rna.properties['axismeld_hud_readouts'].hard_max = 63
        for uid in READOUTS[6:]:
            self.assertIsNone(hud.command_state(self.ctx, 'display.hud_' + uid))
            self.assertEqual(hud.run(self.ctx, 'display.hud_' + uid), {'CANCELLED'})
        self.assertEqual(view.axismeld_hud_readouts, 0)
        with patch.object(sys, 'platform', 'linux'):
            self.assertFalse(hud.available(context(), 'display.hud_caps_lock')[0])

    def test_independent_readouts_and_parent_switches(self):
        other = context()
        view = self.ctx.space_data
        for bit, suffix in enumerate(READOUTS):
            key = 'display.hud_' + suffix
            self.assertEqual(hud.run(self.ctx, key), {'FINISHED'})
            self.assertEqual(view.axismeld_hud_readouts, (2 << bit) - 1)
            self.assertEqual(hud.command_state(other, key), ('checkbox', False))
        view.overlay.show_text = False
        for suffix in READOUTS:
            key = 'display.hud_' + suffix
            self.assertEqual(hud.command_state(self.ctx, key), ('checkbox', True))
            self.assertEqual(hud.run(self.ctx, key), {'FINISHED'})
            self.assertEqual(hud.run(self.ctx, key), {'CANCELLED'})
        self.assertEqual(view.axismeld_hud_readouts, 0)
        view.overlay.show_text = True
        view.overlay.show_overlays = False
        self.assertEqual(hud.run(self.ctx, key), {'CANCELLED'})
        del view.axismeld_hud_readouts
        self.assertIsNone(hud.command_state(self.ctx, key))

    def test_fixed_ids_and_native_whitelist(self):
        source = (ROOT / 'source/blender/editors/space_view3d/view3d_axismeld_hotbox_model.cc').read_text()
        self.assertEqual(set(hud.COMMANDS), {'display.hud_' + uid for uid in IDS})
        for menus in (default_catalog(), build_menubar()['menus'], build_workspace_menubar()['menus']):
            nodes = {row['id']: row for row in _walk(menus)}
            for uid in IDS:
                row = nodes[PREFIX + ('material_loading_details' if uid == 'material_loading' else uid)]
                key = 'display.hud_' + uid
                self.assertEqual((row['kind'], row['indicator'], row['command']), ('command', 'checkbox', key))
                self.assertIs(menubar_runtime._backend('command', key), hud)
                self.assertEqual(command_policy(key), (True, False))
                self.assertIn(key, hotbox_runtime.SUPPORTED_COMMANDS)
                self.assertEqual(source.count('"' + key + '"'), 1)
                self.assertIsNone(COMMANDS[key].key)
                _, label, reason = hud.COMMANDS[key]
                self.assertIn(label, translations.ZH_HANS)
                self.assertIn(reason, translations.ZH_HANS)
                if uid in ('frame_rate', 'current_frame', 'view_axis', 'viewcube'):
                    self.assertIn('Global', label)
                    self.assertIn('全局', translations.ZH_HANS[label])
            poly = nodes[PREFIX + 'poly_count']
            option = poly.get('options') or poly['children'][0]
            self.assertEqual((option['kind'], option['command']), ('command', 'display.hud_poly_count.options'))
            self.assertEqual(option['id'], PREFIX + 'poly_count.options')

    def test_drawn_menubar_rows_show_scope_state_and_original_shelf_id(self):
        from axismeld_menubar_ui_test import Layout, load_ui
        ui, lazy = load_ui()
        self.enterContext(patch.dict(sys.modules, lazy))
        ui.menubar_runtime.state = lambda ctx, kind, key, token: hud.command_state(ctx, key)
        rows = {n['command']: n for n in _walk(build_workspace_menubar()['menus'])
                if n.get('command') in hud.COMMANDS}
        self.assertEqual(set(rows), set(hud.COMMANDS))
        for key, row in rows.items():
            layout = Layout()
            ui._draw_item(layout, self.ctx, row)
            op = next(entry for entry in layout.log if entry[0] == 'operator' and getattr(entry[3], 'key', '') == key)
            self.assertEqual(op[2]['text'], hud.COMMANDS[key][1])
            self.assertEqual(op[3].axismeld_shelf_key, '#' + row['id'])
            self.assertEqual(op[3].reason, hud.COMMANDS[key][2])
            icon = 'CHECKBOX_HLT' if hud.command_state(self.ctx, key)[1] else 'CHECKBOX_DEHLT'
            self.assertTrue(any(entry[0] == 'label' and entry[1].get('icon') == icon for entry in layout.log))

    def test_realtime_hotbox_and_native_external_changes(self):
        tree = next(n for n in _walk(default_catalog()) if n['id'] == PREFIX[:-1])
        def options(ctx, key, *, cache):
            self.assertEqual(key, 'display.hud_poly_count.options')
            return True, ''

        adapter = NS(available=lambda ctx, key, *, cache: hud.available(ctx, key),
                     modeling_adapter=NS(available=options, command_state=lambda *args: None))
        with patch.object(axismeld, 'adapter', adapter, create=True):
            for enabled in (False, True):
                self.ctx.space_data.overlay.show_stats = enabled
                new = hotbox_runtime._apply_runtime_capabilities(self.ctx, [deepcopy(tree)])
                entries = {n.get('command'): n for n in _walk(new) if n.get('command')}
                option = entries.pop('display.hud_poly_count.options')
                self.assertTrue(option['enabled'])
                self.assertEqual(set(entries), set(hud.COMMANDS))
                self.assertEqual(entries['display.hud_poly_count']['checked'], enabled)
                for key, row in entries.items():
                    self.assertTrue(row['enabled'], key)
                    self.assertEqual(row['label'], hud.COMMANDS[key][1])
                    self.assertEqual((row['indicator'], row['checked']), hud.command_state(self.ctx, key))

    def test_viewport_scope_and_preserving_asymmetric_axes(self):
        other = context()
        other.preferences = self.ctx.preferences
        view = self.ctx.space_data
        for key in ('display.hud_evaluation', 'display.hud_object_details', 'display.hud_poly_count',
                    'display.hud_origin_axis', 'display.hud_in_view_editors'):
            state = hud.command_state(self.ctx, key)
            self.assertEqual(hud.run(self.ctx, key), {'FINISHED'})
            self.assertNotEqual(hud.command_state(self.ctx, key), state)
            self.assertEqual(hud.command_state(other, key), state)
            self.assertEqual(hud.run(self.ctx, key), {'FINISHED'})
            self.assertEqual(hud.command_state(self.ctx, key), state)
        self.assertEqual((view.overlay.show_axis_x, view.overlay.show_axis_y, view.overlay.show_axis_z),
                         (True, False, True))

    def test_global_preferences_and_parent_gates(self):
        view, prefs = self.ctx.space_data, self.ctx.preferences.view
        for uid, mode in (('view_axis', 'MINIMAL'), ('view_axis', 'NONE'),
                          ('viewcube', 'GIZMO'), ('viewcube', 'NONE')):
            self.assertEqual(hud.run(self.ctx, 'display.hud_' + uid), {'FINISHED'})
            self.assertEqual(prefs.mini_axis_type, mode)
        view.show_gizmo_navigate = False
        self.assertEqual(hud.run(self.ctx, 'display.hud_view_axis'), {'CANCELLED'})
        prefs.mini_axis_type = 'MINIMAL'
        self.assertEqual(hud.run(self.ctx, 'display.hud_view_axis'), {'FINISHED'})
        self.assertEqual(prefs.mini_axis_type, 'NONE')
        self.ctx.area.regions.clear()
        self.assertEqual(hud.run(self.ctx, 'display.hud_in_view_editors'), {'CANCELLED'})
        self.assertEqual(hud.run(self.ctx, 'display.hud_frame_rate'), {'FINISHED'})
        self.assertFalse(prefs.show_playback_fps)
        self.assertEqual(hud.run(self.ctx, 'display.hud_current_frame'), {'FINISHED'})
        self.assertEqual(hud.run(self.ctx, 'display.hud_frame_rate'), {'CANCELLED'})
        self.assertFalse(prefs.show_object_info)
        view.overlay.show_text = False
        self.assertEqual(hud.run(self.ctx, 'display.hud_current_frame'), {'CANCELLED'})
        view.overlay.show_overlays = False
        self.assertEqual(hud.run(self.ctx, 'display.hud_poly_count'), {'CANCELLED'})
        self.assertFalse(view.overlay.show_overlays)
        self.ctx.area.type = 'OUTLINER'
        for key in hud.COMMANDS:
            self.assertIsNone(hud.command_state(self.ctx, key))
            self.assertEqual(hud.run(self.ctx, key), {'CANCELLED'})

    def test_camera_data_requires_native_undoable_operator(self):
        key = 'display.hud_camera_names'
        paths = []

        def toggle(mode, undo, data_path):
            self.assertEqual((mode, undo), ('EXEC_DEFAULT', True))
            paths.append(data_path)
            return {'FINISHED'}

        with patch.dict(sys.modules, bpy=NS(ops=NS(wm=NS(context_toggle=toggle)))):
            self.assertEqual(hud.run(self.ctx, key), {'FINISHED'})
            self.ctx.space_data.use_local_camera = True
            self.assertEqual(hud.run(self.ctx, key), {'CANCELLED'})
            self.ctx.space_data.camera = self.ctx.scene.camera
            self.assertEqual(hud.run(self.ctx, key), {'FINISHED'})
            self.ctx.scene.camera.data.is_editable = False
            self.assertEqual(hud.run(self.ctx, key), {'CANCELLED'})
        self.assertEqual(paths, ['scene.camera.data.show_name', 'space_data.camera.data.show_name'])


if __name__ == '__main__':
    unittest.main()
