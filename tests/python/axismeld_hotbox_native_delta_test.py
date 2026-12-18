# SPDX-License-Identifier: GPL-2.0-or-later
"""Off-host checks of fixed Space menu appendices and release-only callbacks."""
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
import axismeld
from axismeld import hotbox_edit, hotbox_files, hotbox_runtime as rt, menubar_actions, menubar_runtime, viewport_actions


def index(items, parent=None):
    for row in items:
        yield row['id'], (row, parent)
        yield from index(row['children'], row)


class Delta(unittest.TestCase):
    def setUp(self):
        self.pending, self.popups, self.calls = [], [], []
        def defer(ctx, fn, *, defer):
            self.assertTrue(defer)
            self.pending.append(fn)
            return {'FINISHED'}

        def operation(name):
            def invoke(*a, **kw):
                self.calls.append((name, a, kw))
                return {'FINISHED'}
            invoke.poll = lambda: True
            return invoke

        ops = NS(wm=NS(**{key: operation(key) for key in (
            'quit_blender', 'save_mainfile', 'save_userpref', 'read_homefile', 'save_as_mainfile',
            'call_panel', 'call_menu', 'search_menu', 'search_operator')}),
            ed=NS(undo_history=operation('undo_history')),
            screen=NS(redo_last=operation('redo_last'), repeat_history=operation('repeat_history')))
        bpy = NS(ops=ops, path=NS(basename=lambda path: Path(path).name),
                 app=NS(translations=NS(pgettext_iface=lambda msg, *a: msg)))
        dock = NS(_after_hotbox_release=defer)
        self.enterContext(patch.dict(sys.modules, bpy=bpy, bl_ui=NS(space_axismeld_dock=dock)))
        self.enterContext(patch.object(axismeld, 'adapter', NS(), create=True))
        self.enterContext(patch.object(rt, 'recent', rt.RecentCommands()))
        view = NS(type='VIEW_3D')
        self.ctx = NS(window=NS(), window_manager=NS(is_interface_locked=False,
            keyconfigs=NS(active=NS(name=rt.PRESET_NAME)),
            popup_menu=lambda draw, **kw: self.popups.append(draw)),
            preferences=NS(view=NS(show_developer_ui=False)), area=NS(type='VIEW_3D', spaces=NS(active=view)),
            region=NS(type='WINDOW'), space_data=view, scene=NS(session_uid=8),
            blend_data=NS(is_dirty=True, is_saved=False, filepath=''))

    def catalog(self):
        doc = rt.make_snapshot(generation=1)
        viewport_actions.insert_lists(self.ctx, doc['menus'])
        hotbox_edit.insert(self.ctx, doc['menus'])
        rt.serialize_snapshot(doc)
        return doc, dict(index(doc['menus']))

    def test_fixed_rows_and_wrong_parents(self):
        self.ctx.preferences.view.show_developer_ui = True
        doc, nodes = self.catalog()
        expected = {
            'common.file': {'maya.common.file.' + name: 'file.' + cmd for name, cmd in (
                ('new_scene', 'new_scene'), ('open_scene', 'open'), ('save_scene', 'save'),
                ('save_scene_as', 'save_as'), ('increment_and_save', 'save_incremental'),
                ('save_preferences', 'save_preferences'), ('import', 'import'), ('export_all', 'export'),
                ('export_selection', 'export_selection'), ('recent_files', 'recent'), ('exit', 'quit'))},
            'popup.edit.history': {k: k for k in ('popup.edit.undo_history', 'popup.edit.adjust_last',
                                                  'popup.edit.repeat_history')},
            'popup.edit.find': {k: k for k in ('popup.edit.search', 'popup.edit.operator_search')},
            'maya.common.windows.rendering_editors': {
                'maya.common.windows.rendering_editors.render_settings': 'properties.render'},
            'pane.view': {'maya.pane.view.default_view': 'view.default_view'},
            'maya.pane.view.camera_settings': {'panel.view.clip_range': 'view.clip_range'},
            'maya.pane.view.camera_tools': {'maya.pane.view.camera_tools.2d_pan_zoom_tool': 'view.camera_pan_zoom'},
            'pane.shading': {'panel.view.shading_settings': 'view.shading_settings'},
            'pane.lighting': {'panel.view.lighting_settings': 'view.lighting_settings'},
            'pane.show': {'panel.view.overlay_settings': 'view.overlay_settings'},
            'maya.pane.show.viewport': {'panel.view.object_types': 'view.object_types'},
        }
        for parent, rows in expected.items():
            for key, command in rows.items():
                with self.subTest(key=key):
                    row, owner = nodes[key]
                    self.assertEqual((owner['id'], row['kind'], row['command']), (parent, 'command', command))
                    if command in {'file.open', 'file.save_as'}:
                        continue  # Original selector routes have their own release tests.
                    pos = owner['children'].index(row)
                    wrong = nodes['common.select'][0]['children']
                    wrong.append(owner['children'].pop(pos))
                    try:
                        with self.assertRaises(ValueError):
                            rt.validate_snapshot(doc)
                    finally:
                        owner['children'].insert(pos, wrong.pop())
                    with patch.dict(row, command='edit.undo'):
                        with self.assertRaises(ValueError):
                            rt.validate_snapshot(doc)
        for name in ('new_scene', 'open_scene', 'save_scene', 'save_scene_as', 'import', 'export_all',
                     'export_selection'):
            key = 'maya.common.file.' + name
            self.assertEqual([(c['id'], c['kind'], c['command']) for c in nodes[key][0]['children']],
                             [(key + '.options', 'disabled', '')])
        pan = nodes['maya.pane.view.camera_tools.2d_pan_zoom_tool'][0]
        self.assertEqual([(n['id'], n['command']) for n in pan['children']],
                         [(pan['id'] + '.options', 'view.camera_pan_zoom_values')])
        for key in ('maya.common.file.save_scene', pan['id']):
            with patch.dict(nodes[key][0], children=[]):
                with self.assertRaises(ValueError):
                    rt.validate_snapshot(doc)

    def queued(self, key):
        self.assertEqual(rt.dispatch(self.ctx, key), {'FINISHED'})
        self.assertEqual((len(self.pending), self.popups, self.calls), (1, [], []))
        self.assertEqual(rt.recent.items(), ())
        return self.pending.pop()

    def test_selection_export_forgets_stale_release_and_only_opens_selector_menu(self):
        ctx = self.ctx
        key = 'file.export_selection'
        ctx.view_layer = NS(as_pointer=lambda: 10)
        ctx.mode = 'OBJECT'
        ctx.selected_objects = []
        self.assertEqual(rt.dispatch(ctx, key), {'CANCELLED'})
        ctx.selected_objects = [NS(session_uid=100)]
        ctx.mode = 'EDIT_MESH'
        self.assertEqual(rt.dispatch(ctx, key), {'CANCELLED'})
        ctx.mode = 'OBJECT'
        stale = self.queued(key)
        ctx.selected_objects = [NS(session_uid=101)]
        self.assertEqual(stale(ctx, None), {'CANCELLED'})
        other_layer = self.queued(key)
        ctx.view_layer = NS(as_pointer=lambda: 11)
        self.assertEqual(other_layer(ctx, None), {'CANCELLED'})
        self.assertEqual(self.queued(key)(ctx, None), {'FINISHED'})
        self.assertEqual(self.calls, [('call_menu', ('INVOKE_AREA', False),
                                      {'name': 'AXISMELD_MT_export_selection'})])

    def test_confirm_is_draw_only(self):
        data = self.ctx.blend_data
        self.assertFalse(hotbox_files.available(self.ctx, 'file.save_incremental')[0])
        self.assertEqual(rt.dispatch(self.ctx, 'file.save_incremental'), {'CANCELLED'})
        self.assertFalse(self.pending)
        for key, native, saved in (
                ('file.quit', 'wm.quit_blender', False), ('file.new_scene', 'wm.read_homefile', False),
                ('file.save_preferences', 'wm.save_userpref', False), ('file.save', 'wm.save_mainfile', False),
                ('file.save', 'wm.save_mainfile', True), ('file.save_incremental', 'wm.save_mainfile', True)):
            with self.subTest(key=key, saved=saved):
                data.is_saved = saved
                data.filepath = 'dummy.blend' if saved else ''
                self.assertEqual(self.queued(key)(self.ctx, None), {'FINISHED'})
                self.assertEqual(len(self.popups), 1)
                draw = self.popups.pop()
                layout = Mock()
                draw(NS(layout=layout), self.ctx)
                row = layout.row.return_value
                row.operator.assert_called_once()
                self.assertEqual(row.operator.call_args.args, (native,))
                if key == 'file.save_incremental':
                    self.assertIs(row.operator.return_value.incremental, True)
                if key == 'file.save':
                    self.assertEqual(row.operator_context, 'EXEC_AREA' if saved else 'INVOKE_AREA')
                self.assertEqual(self.calls, [])
                self.ctx.scene.session_uid += 1
                stale = Mock()
                draw(NS(layout=stale), self.ctx)
                self.assertEqual(stale.mock_calls, [])
                self.assertEqual(self.calls, [])

    def test_stale_release(self):
        for target, field, value in ((self.ctx.scene, 'session_uid', 9), (self.ctx.blend_data, 'is_dirty', False),
                                     (self.ctx.blend_data, 'filepath', 'changed.blend'),
                                     (self.ctx.blend_data, 'is_saved', True),
                                     (self.ctx.window_manager, 'is_interface_locked', True)):
            fn = self.queued('file.quit')
            with patch.object(target, field, value):
                self.assertEqual(fn(self.ctx, None), {'CANCELLED'})
        with patch.object(menubar_actions, 'render_target', side_effect=[(10, 20), ()]), \
                patch.object(menubar_actions, 'run') as run:
            self.assertEqual(self.queued('properties.render')(self.ctx, None), {'CANCELLED'})
            run.assert_not_called()
        with patch.object(menubar_runtime, 'resolve_source', side_effect=[self.ctx, None]):
            self.assertEqual(self.queued('view.overlay_settings')(self.ctx, None), {'CANCELLED'})
        self.assertEqual((self.calls, self.popups), ([], []))

    def test_edit_popups_and_native_only_guards(self):
        _, nodes = self.catalog()
        self.assertNotIn('popup.edit.operator_search', nodes)
        self.assertEqual(rt.dispatch(self.ctx, 'popup.edit.operator_search'), {'CANCELLED'})
        self.ctx.preferences.view.show_developer_ui = True
        fn = self.queued('popup.edit.operator_search')
        self.ctx.preferences.view.show_developer_ui = False
        self.assertEqual(fn(self.ctx, None), {'CANCELLED'})
        for key, op, kwargs in (('undo_history', 'call_menu', {'name': 'TOPBAR_MT_undo_history'}),
                                ('adjust_last', 'redo_last', {}), ('repeat_history', 'repeat_history', {}),
                                ('search', 'search_menu', {})):
            self.queued('popup.edit.' + key)(self.ctx, None)
            self.assertEqual(self.calls, [(op, ('INVOKE_DEFAULT', False), kwargs)])
            self.calls.clear()
        for key in ('view.fly', 'view.walk', 'view.import_image', 'view.image_plane_attributes',
                    'panel.tear_off_copy', 'panel.two_panes_stacked', 'view.camera_attribute_editor'):
            self.assertEqual(rt.dispatch(self.ctx, key), {'CANCELLED'})
        self.assertEqual((self.pending, self.popups, self.calls, rt.recent.items()), ([], [], [], ()))


if __name__ == '__main__':
    unittest.main()
