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
        self.rv = NS(view_perspective='ORTHO', lock_rotation=True, view_matrix=Mock(),
                     view_camera_zoom=17.5, view_camera_offset=[.125, -.25])
        self.view = NS(type='VIEW_3D', region_3d=self.rv, camera=self.a, lock_camera=False,
                       use_local_camera=False, region_quadviews=(), local_view=None,
                       lock_object=None, lock_bone='', lock_cursor=False, mirror_xr_session=False)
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
        functions = {node.name: node for node in nodes if isinstance(node, ast.FunctionDef)}
        definitions = [draw, functions['draw_view_camera']]
        long_name = 'A 机位 - Very Long Camera Name For Viewport Selector'
        self.a.name = self.a.name_full = long_name
        for chinese in (True, False):
            scope = {'_camera_source': lambda ctx: 'source', 'camera_views': cameras, '_RNA_ERRORS': (),
                     '_t': lambda ctx, en, zh: zh if chinese else en, 'is_maya_panel': lambda ctx: True}
            exec(compile(ast.Module(definitions, type_ignores=[]), str(path), 'exec'), scope)
            self.switch(None)
            layout = Mock()
            scope['draw'](NS(layout=layout), self.ctx)
            labels = [item.kwargs['text'] for item in layout.operator.call_args_list]
            free_name = '自由视图' if chinese else 'Free View'
            self.assertEqual(labels, [free_name, long_name, 'B'])
            self.assertTrue(all(item.kwargs['translate'] is False for item in layout.operator.call_args_list))
            for current, name in ((self.a, long_name), (None, free_name)):
                self.switch(current)
                controls = []

                def row(*args, **kwargs):
                    layout = Mock()
                    layout.row.side_effect = row
                    layout.menu.side_effect = lambda *a, **kw: controls.append(('menu', layout, a, kw))

                    def operator(*a, **kw):
                        op = NS(create=False)
                        controls.append(('operator', op, a, kw))
                        return op

                    layout.operator.side_effect = operator
                    return layout

                scope['draw_view_camera'](row(), self.ctx)
                self.assertEqual([item[0] for item in controls], ['menu', 'operator', 'operator'])
                _, selector, args, kwargs = controls[0]
                self.assertEqual(selector.ui_units_x, 4.6)
                selector.context_string_set.assert_any_call('axismeld_help', name)
                selector.context_string_set.assert_any_call('axismeld_view_camera', name)
                self.assertEqual(args, ('VIEW3D_MT_axismeld_view_camera',))
                self.assertEqual(kwargs, dict(text=name, translate=False))
                for (_, op, args, kwargs), icon, create in zip(
                        controls[1:], ('CAMERA_DATA', 'ADD'), (False, True)):
                    self.assertEqual(args, ('view3d.axismeld_view_camera_button',))
                    self.assertEqual(kwargs, dict(text='', icon=icon))
                    self.assertEqual(op.source, 'source')
                    self.assertEqual(op.target, cameras.panel_identity(current) if current else '')
                    self.assertIs(op.create, create)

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

    def test_free_properties_bind_only_to_live_source_split(self):
        path = ROOT / 'scripts/startup/bl_ui/space_axismeld_panel_bar.py'
        nodes = ast.parse(path.read_text(encoding='utf8')).body
        functions = [node for node in nodes if isinstance(node, ast.FunctionDef) and
                     node.name in {'_free_space', '_draw_free'}]
        scope = {'camera_views': cameras, 'is_maya_panel': lambda ctx: True, '_RNA_ERRORS': (),
                 '_view_token': lambda ctx, area: area.token, '_t': lambda ctx, en, zh: en}
        exec(compile(ast.Module(functions, type_ignores=[]), str(path), 'exec'), scope)
        other = NS(region_3d=NS(view_perspective='PERSP'), lens=50)
        left = NS(type='VIEW_3D', spaces=NS(active=other), token='left')
        right = NS(type='VIEW_3D', spaces=NS(active=self.view), token='right')
        self.ctx.window = NS(scene=self.ctx.scene, view_layer=1)
        self.ctx.view_layer = 1
        self.ctx.screen = NS(areas=[left, right])
        self.view.lens, self.view.clip_start, self.view.clip_end = 85, .125, 2048
        layout = Mock()
        scope['_draw_free'](layout, self.ctx, 'right')
        self.assertIs(layout.prop.call_args.args[0], self.view)
        self.assertEqual(layout.prop.call_args.args[1], 'lens')
        clips = layout.column.return_value
        self.assertEqual([call.args[1] for call in clips.prop.call_args_list], ['clip_start', 'clip_end'])
        self.assertTrue(all(call.args[0] is self.view for call in clips.prop.call_args_list))
        self.assertFalse(clips.alert)
        self.assertIs(scope['_free_space'](self.ctx, 'left'), other)
        self.switch(self.a)
        self.assertIsNone(scope['_free_space'](self.ctx, 'right'))
        self.ctx.screen.areas.remove(left)
        self.assertIsNone(scope['_free_space'](self.ctx, 'left'))

    def test_object_lock_released_only_for_valid_camera(self):
        follow = self.ctx.scene.objects[1]
        self.view.lock_object, self.view.lock_bone = follow, 'Head'
        stale = cameras.panel_identity(self.b)
        self.b.session_uid += 10
        self.assertEqual(cameras.toolbar_choose(self.ctx, stale), {'CANCELLED'})
        self.assertIs(self.view.lock_object, follow)
        self.assertEqual(self.view.lock_bone, 'Head')
        self.assertTrue(self.rv.lock_rotation)
        self.switch(self.b)
        self.assertIsNone(self.view.lock_object)
        self.assertEqual(self.view.lock_bone, '')
        self.assertFalse(self.rv.lock_rotation)
        self.assertIs(self.ctx.scene.camera, self.a)
        self.assertEqual(self.ctx.selected_objects, ['Cube', 'Plane'])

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

    def test_free_select_never_creates_or_unlocks(self):
        follow = self.ctx.scene.objects[1]
        self.ctx.scene.objects = [follow]
        self.ctx.scene.camera = self.view.camera = None
        self.view.lock_object, self.view.lock_bone = follow, 'Head'
        self.view.lock_camera = True
        with patch.object(cameras, 'toolbar_create') as create, patch.object(cameras, '_create_checked') as checked:
            for _ in range(2):
                self.assertEqual(cameras.toolbar_button(self.ctx, None), {'FINISHED'})
                self.assertEqual(self.rv.view_perspective, 'ORTHO')
                self.assertTrue(self.rv.lock_rotation and self.view.lock_camera)
                self.assertIs(self.view.lock_object, follow)
                self.assertEqual(self.view.lock_bone, 'Head')
                self.assertEqual(self.ctx.active_object, 'Cube')
                self.assertEqual(self.ctx.selected_objects, ['Cube', 'Plane'])
                self.assertIsNone(self.ctx.scene.camera)
            create.assert_not_called()
            checked.assert_not_called()

    def test_failed_create_restores_projection_framing_and_locks(self):
        follow = self.ctx.scene.objects[1]
        self.view.lock_object, self.view.lock_bone = follow, 'Head'
        self.view.lock_camera = True

        def capture():
            self.assertIs(self.view.lock_object, follow)
            self.assertEqual(self.view.lock_bone, 'Head')
            self.assertTrue(self.rv.lock_rotation and self.view.lock_camera)
            return NS(translation=0, col=[None, None, NS(xyz=1)])

        def reject(context):
            self.assertIs(context, self.ctx)
            self.rv.view_matrix.inverted.assert_called_once_with()
            self.assertFalse(self.view.lock_camera)
            self.assertFalse(self.rv.lock_rotation)
            self.assertIsNone(self.view.lock_object)
            self.assertEqual(self.view.lock_bone, '')
            self.rv.view_perspective = 'PERSP'
            self.rv.view_camera_zoom = 0
            self.rv.view_camera_offset[:] = [0, 0]
            return False

        self.rv.view_distance = 12
        self.rv.view_matrix.inverted.side_effect = capture
        with patch.object(cameras, 'can_create', side_effect=reject) as gate, \
                patch.object(cameras, '_create_checked') as checked:
            self.assertEqual(cameras.toolbar_create(self.ctx, None), {'CANCELLED'})
            gate.assert_called_once_with(self.ctx)
            checked.assert_not_called()
        self.assertEqual(self.rv.view_perspective, 'ORTHO')
        self.assertEqual(self.rv.view_camera_zoom, 17.5)
        self.assertEqual(tuple(self.rv.view_camera_offset), (.125, -.25))
        self.assertTrue(self.rv.lock_rotation and self.view.lock_camera)
        self.assertIs(self.view.lock_object, follow)
        self.assertEqual(self.view.lock_bone, 'Head')
        self.assertIs(self.ctx.scene.camera, self.a)

    def test_explicit_create_from_camera(self):
        self.switch(self.b)
        with patch.object(cameras, 'can_create', return_value=True) as gate, \
                patch.object(cameras, '_create_checked', return_value=({'FINISHED'}, True)) as checked:
            self.assertEqual(cameras.toolbar_create(self.ctx, None), {'FINISHED'})
            gate.assert_called_once_with(self.ctx)
            checked.assert_called_once_with(self.ctx, None, True, None)
        self.rv.view_matrix.inverted.assert_not_called()
        self.assertFalse(self.view.lock_camera)
        self.assertIs(self.ctx.scene.camera, self.a)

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
