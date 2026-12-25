# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Host-side regression checks. Run axismeld_019_viewport.py separately for actual viewport pixels."""
import ast
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))
from axismeld import camera_views as cameras


def camera(uid, name):
    return NS(type='CAMERA', session_uid=uid, name=name, name_full=name,
              data=NS(type='PERSP', session_uid=uid + 10), matrix_world=tuple(range(16)))


class ToolbarTests(unittest.TestCase):
    def setUp(self):
        self.a, self.b = camera(2, 'A'), camera(1, 'B')
        self.rv = NS(view_perspective='ORTHO', lock_rotation=True)
        self.view = NS(type='VIEW_3D', region_3d=self.rv, camera=self.a, lock_camera=False,
                       use_local_camera=False, region_quadviews=(), local_view=None,
                       lock_object=None, lock_cursor=False, mirror_xr_session=False)
        self.ctx = NS(mode='OBJECT', area=NS(tag_redraw=Mock()), space_data=self.view,
                      region_data=self.rv, scene=NS(camera=self.a, objects=[self.b, NS(type='MESH'), self.a]),
                      active_object='Cube', selected_objects=['Cube', 'Plane'])

    def switch(self, obj):
        identity = cameras.panel_identity(obj) if obj else ''
        self.assertEqual(cameras.toolbar_choose(self.ctx, identity), {'FINISHED'})
        self.assertIs(cameras.toolbar_current(self.view), obj)
        self.assertEqual(self.view.lock_camera, obj is not None)

    def test_sorted_and_empty(self):
        self.assertEqual(cameras.toolbar_targets(self.ctx.scene), [self.a, self.b])
        self.ctx.scene.objects.clear()
        self.assertEqual(cameras.toolbar_targets(self.ctx.scene), [])
        self.switch(None)
        self.assertEqual(self.rv.view_perspective, 'ORTHO')

    def test_real_menu_labels_and_untranslated_names(self):
        path = ROOT / 'scripts/startup/bl_ui/space_axismeld_panel_bar.py'
        nodes = ast.parse(path.read_text(encoding='utf8')).body
        menu = next(node for node in nodes if isinstance(node, ast.ClassDef) and
                    node.name == 'VIEW3D_MT_axismeld_view_camera')
        draw = next(node for node in menu.body if isinstance(node, ast.FunctionDef) and node.name == 'draw')
        button = next(node for node in nodes if isinstance(node, ast.FunctionDef) and node.name == 'draw_view_camera')
        long_name = 'A 机位 - Very Long Camera Name For Viewport Selector'
        self.a.name = self.a.name_full = long_name
        for chinese in (True, False):
            scope = {'_camera_source': lambda ctx: 'source', 'camera_views': cameras,
                     '_t': lambda ctx, en, zh: zh if chinese else en, 'is_maya_panel': lambda ctx: True}
            exec(compile(ast.Module([draw, button], type_ignores=[]), str(path), 'exec'), scope)
            self.switch(None)
            layout = Mock()
            scope['draw'](NS(layout=layout), self.ctx)
            labels = [item.kwargs['text'] for item in layout.operator.call_args_list]
            free_name = '自由视图' if chinese else 'Free View'
            self.assertEqual(labels, [free_name, long_name, 'B'])
            self.assertTrue(all(item.kwargs['translate'] is False for item in layout.operator.call_args_list))
            for current, name in ((self.a, long_name), (None, free_name)):
                self.switch(current)
                layout = Mock()
                selector, button_row = Mock(), Mock()
                layout.row.return_value.row.side_effect = [selector, button_row]
                scope['draw_view_camera'](layout, self.ctx)
                self.assertEqual(selector.ui_units_x, 4.6)
                selector.menu.assert_called_once_with(
                    'VIEW3D_MT_axismeld_view_camera', text=name, translate=False, icon='DOWNARROW_HLT')
                button_row.operator.assert_called_once_with(
                    'view3d.axismeld_view_camera_button', text='', icon='CAMERA_DATA')
                op = button_row.operator.return_value
                self.assertEqual(op.source, 'source')
                self.assertEqual(op.target, cameras.panel_identity(current) if current else '')

    def test_selecting_view_preserves_scene_and_selection(self):
        for active, selected in [('Cube', ['Cube', 'Plane']), ('Cube', ['Cube']), (None, [])]:
            self.ctx.active_object, self.ctx.selected_objects = active, selected.copy()
            for target in (self.a, self.b, None):
                self.switch(target)
                self.assertIs(self.ctx.scene.camera, self.a)
                self.assertFalse(self.rv.lock_rotation)
                self.assertEqual(self.ctx.active_object, active)
                self.assertEqual(self.ctx.selected_objects, selected)
                self.assertEqual(self.a.matrix_world, self.b.matrix_world)

    def test_stale_camera_and_shared_panes_do_not_unlock(self):
        self.switch(self.b)
        old = cameras.panel_identity(self.a)
        self.a.session_uid += 10
        self.assertEqual(cameras.toolbar_choose(self.ctx, old), {'CANCELLED'})
        self.view.region_quadviews = [1, 2, 3, 4]
        self.assertEqual(cameras.toolbar_choose(self.ctx, ''), {'CANCELLED'})
        self.assertIs(cameras.toolbar_current(self.view), self.b)
        self.assertTrue(self.view.lock_camera)

    def test_icon_never_creates_inside_camera(self):
        self.switch(self.a)
        self.ctx.selectable_objects = [self.a]
        select = Mock(return_value={'FINISHED'})
        with patch.dict(sys.modules, {'bpy': NS(ops=NS(object=NS(select_camera=select)))}):
            self.assertEqual(cameras.toolbar_button(self.ctx, None), {'FINISHED'})
            self.ctx.selectable_objects = []
            self.assertEqual(cameras.toolbar_button(self.ctx, None), {'CANCELLED'})
        select.assert_called_once_with('EXEC_DEFAULT', False, extend=False)
        self.assertTrue(self.view.lock_camera)
        self.assertIs(self.view.camera, self.a)

    def test_failed_create_restores_axis_lock(self):
        with patch.object(cameras, 'create', return_value={'CANCELLED'}) as create:
            self.assertEqual(cameras.toolbar_button(self.ctx, None), {'CANCELLED'})
            create.assert_called_once_with(self.ctx, None, select_and_lock=True)
        self.assertTrue(self.rv.lock_rotation)
        self.assertFalse(self.view.lock_camera)

    def test_gate_compensation(self):
        self.ctx.scene.render = NS(resolution_x=1600, resolution_y=900, pixel_aspect_x=1, pixel_aspect_y=1)
        for w, h in [(1600, 900), (500, 800), (1400, 450)]:
            self.ctx.region = NS(width=w, height=h)
            zoom = cameras._framing_zoom(self.ctx)
            factor = (2 ** .5 + zoom / 50) ** 2 / 4
            self.assertAlmostEqual(2 * factor * min(w, h * 16 / 9), max(w, h))


class WireScopeTests(unittest.TestCase):
    def test_native_style_never_starts_a_python_drawing_pass(self):
        handlers = NS(persistent=lambda fn: fn, depsgraph_update_post=[])
        viewport = Mock()
        bpy = NS(types=NS(Operator=object, SpaceView3D=viewport), app=NS(handlers=handlers))
        modules = {'bpy': bpy, 'bpy.app.handlers': handlers, 'bpy.props': NS(EnumProperty=Mock())}
        with patch.dict(sys.modules, modules):
            from axismeld import polygon_display as guides
            view = guides._View()
            space = NS(as_pointer=lambda: 1, axismeld_edge_style=Mock(), overlay=NS())
            ctx = NS(screen=NS(session_uid=2), scene=NS(session_uid=3), view_layer=NS(as_pointer=lambda: 4),
                     area=NS(tag_redraw=Mock()), space_data=space)
            for wire, style in ((False, False), (False, True), (True, True), (False, True),
                                (True, True), (True, False), (False, False)):
                with self.subTest(wire=wire, style=style):
                    space.overlay.show_wireframes = wire
                    view.change('soft_hard_edges', (42,), style)
                    guides.commit(ctx, view)
                    self.assertEqual(space.overlay.show_wireframes, wire)
                    space.axismeld_edge_style.assert_called_with(ctx.scene, ctx.view_layer,
                                                                (0, 42) if style else (0,))
                    self.assertEqual(guides._edge_settings(view), (0, 42) if style else (0,))
                    viewport.draw_handler_add.assert_not_called()
                    self.assertFalse(handlers.depsgraph_update_post)
            view.change('soft_hard_edges', (), True)
            guides.commit(ctx, view)
            view.change('soft_hard_edges', (42,), False)
            self.assertEqual(guides._edge_settings(view), (1, 42))
            self.assertFalse(view.needs_guides)
            view.change('vertex_dots', (43,), True)
            guides._listen()
            viewport.draw_handler_add.assert_called_once()
            view.change('vertex_dots', (43,), False)
            guides._listen()
            viewport.draw_handler_remove.assert_called_once()
            self.assertFalse(handlers.depsgraph_update_post)
            self.assertEqual(guides._edge_settings(view), (1, 42))


if __name__ == '__main__':
    unittest.main()
