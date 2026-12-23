# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Pure Python checks for the time ruler. Event routing and rendering need the GUI suite."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch


SCRIPTS = Path(__file__).resolve().parents[2] / 'scripts'
sys.path.insert(0, str(SCRIPTS / 'modules'))
from axismeld.keymap import generate_keymaps


class KeymapTest(unittest.TestCase):
    def test_keep_user_and_native_bindings(self):
        plain = ('anim.change_frame', dict(type='LEFTMOUSE', value='PRESS'), None)
        custom = ('my.shift_tool', dict(type='LEFTMOUSE', shift=True, value='CLICK_DRAG'), None)
        reset = ('my.reset', dict(type='BACK_SLASH', any=True, value='PRESS'), None)
        base = [
            ('Time Scrub', dict(space_type='EMPTY', region_type='WINDOW'), {'items': [plain, custom]}),
            ('Dopesheet', dict(space_type='DOPESHEET_EDITOR', region_type='WINDOW'), {'items': [reset]}),
            ('Clip Time Scrub', dict(space_type='CLIP_EDITOR', region_type='PREVIEW'), {'items': [plain]}),
            ('Time Scrub', dict(space_type='EMPTY', region_type='HEADER'), {'items': [plain]}),
            ('Dopesheet', dict(space_type='DOPESHEET_EDITOR', region_type='WINDOW', modal=True), {'items': []}),
        ]
        before = deepcopy(base)
        result = generate_keymaps(base, {})
        self.assertEqual(before, base)
        self.assertEqual(base[2:], result[2:len(base)])
        self.check_tool_maps(result[len(base):])
        self.assertEqual(result[1][2]['items'][0], reset)
        self.assertNotIn('action.axismeld_reset_playback_range', [i[0] for i in result[1][2]['items']])
        events = result[0][2]['items']
        self.assertEqual(events[0][0], 'action.axismeld_clear_time_selection')
        self.assertEqual(events[1:3], [plain, custom])
        self.assertEqual(events[3:], [('action.axismeld_select_time',
                                       dict(type='LEFTMOUSE', value='PRESS', shift=True, alt=True), None)])

    def check_tool_maps(self, maps):
        self.assertEqual([name for name, _, _ in maps], [
            '3D View Tool: Edit Mesh, Append to Polygon', '3D View Tool: Edit Mesh, Quad Draw'])
        for _, owner, data in maps:
            self.assertEqual(owner, dict(space_type='VIEW_3D', region_type='WINDOW'))
            self.assertTrue(data['items'])
            self.assertFalse(any(op.startswith('action.') for op, _, _ in data['items']))

    def test_missing_shortcuts(self):
        base = [('Time Scrub', dict(space_type='EMPTY', region_type='WINDOW'), {'items': []}),
                ('Dopesheet', dict(space_type='DOPESHEET_EDITOR', region_type='WINDOW'), {'items': []})]
        result = generate_keymaps(base, {})
        scrub, action, *tools = result
        self.check_tool_maps(tools)
        self.assertEqual([event for _, event, _ in scrub[2]['items']], [
            dict(type='LEFTMOUSE', value='PRESS', shift=True),
            dict(type='LEFTMOUSE', value='PRESS', shift=True, alt=True)])
        self.assertEqual(action[2]['items'][0], ('action.axismeld_reset_playback_range',
                                                dict(type='BACK_SLASH', value='PRESS', alt=True), None))
        navigation = action[2]['items'][1:7]
        self.assertEqual([op for op, _, _ in navigation], ['action.axismeld_time_navigation'] * 6)
        bookmarks = action[2]['items'][7:-2]
        self.assertEqual([(op, args['properties']) for op, _, args in bookmarks], [
            ('action.axismeld_add_bookmark', [('quick', False)]),
            ('action.axismeld_add_bookmark', [('quick', True)]),
            ('action.axismeld_jump_bookmark', [('direction', 'PREVIOUS')]),
            ('action.axismeld_jump_bookmark', [('direction', 'NEXT')]),
            ('action.axismeld_frame_bookmark', [('relative', 'CURRENT')]),
            ('action.axismeld_frame_bookmark', [('relative', 'PREVIOUS')]),
            ('action.axismeld_frame_bookmark', [('relative', 'NEXT')])])
        self.assertEqual(action[2]['items'][-2:], [
            ('anim.axismeld_previous_camera_cut', dict(type='LEFT_ARROW', value='PRESS', ctrl=True), {'active': False}),
            ('anim.axismeld_next_camera_cut', dict(type='RIGHT_ARROW', value='PRESS', ctrl=True), {'active': False})])
        self.assertEqual([k for _, _, settings in navigation for _, k in settings['properties']],
                         ['PREV_KEY', 'NEXT_KEY', 'PREV_FRAME', 'NEXT_FRAME', 'PLAY', 'START'])
        self.assertEqual([e.get('repeat', False) for _, e, _ in navigation], [True] * 4 + [False] * 2)
        self.assertEqual(generate_keymaps(result, {}), result)
        action[2]['items'][-2][1]['type'] = 'F9'
        action[2]['items'][-1][2]['active'] = True
        self.assertEqual(generate_keymaps(result, {}), result)


class TimeSliderTest(unittest.TestCase):
    def setUp(self):
        self.box = Mock(return_value={'FINISHED'})
        self.click = Mock(return_value={'FINISHED'})
        self.box.poll.return_value = True
        self.scene = NS(sequence_editor=None, is_nla_tweakmode=False, objects=[], session_uid=42,
                        frame_start=10, frame_end=120, frame_current=20, frame_subframe=.5,
                        use_preview_range=True, frame_preview_start=30, frame_preview_end=60,
                        is_editable=True, lock_frame_selection_to_range=False, playback_loop_mode='BOUNCE',
                        bl_rna=NS(properties={'frame_current': NS(hard_min=-500, hard_max=500)}))

        def frame_set(frame, subframe=0):
            self.scene.frame_current, self.scene.frame_subframe = frame, subframe

        self.scene.frame_set = frame_set
        self.view = NS(region_to_view=lambda x, y: (x / 4, y),
                       view_to_region=lambda x, y, clip: (int(x * 4), y))
        self.ctx = NS(space_data=NS(type='DOPESHEET_EDITOR', mode='TIMELINE'), scene=self.scene,
                      screen=NS(session_uid=5, is_animation_playing=False), window=NS(as_pointer=lambda: 6),
                      window_manager=NS(modal_handler_add=Mock(), keyconfigs=NS(user=None, addon=None)),
                      area=NS(as_pointer=lambda: 1),
                      region=NS(type='WINDOW', as_pointer=lambda: 2, view2d=self.view, tag_redraw=Mock()),
                      preferences=NS(inputs=NS(drag_threshold_mouse=3)), maya=True, chinese=True)
        self.bpy = NS(ops=NS(action=NS(select_box=self.box, clickselect=self.click), screen=Mock(),
                             anim=NS(change_frame=NS(poll=lambda: True))),
                      data=NS(scenes=[self.scene], filepath=''), types=NS(SpaceDopeSheetEditor=Mock()),
                      app=NS(handlers=NS(load_pre=[], load_post=[], persistent=lambda f: f)))
        layout = NS(is_maya=lambda c: c.maya, _t=lambda c, en, zh: zh if c.chinese else en)
        modules = patch.dict(sys.modules, {
            'bpy': self.bpy, 'bpy.props': NS(BoolProperty=dict, IntProperty=dict, EnumProperty=dict, StringProperty=dict),
            'bpy.types': NS(Menu=object, Operator=object, Panel=object),
            'bpy.app.translations': NS(pgettext_n=Mock(), contexts=Mock()),
            'bl_ui.space_axismeld_layout': layout,
        })
        modules.start()
        self.addCleanup(modules.stop)
        spec = importlib.util.spec_from_file_location('space_time', SCRIPTS / 'startup/bl_ui/space_time.py')
        self.ui = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.ui)
        self.addCleanup(self.ui._clear_time_ranges)
        self.ui.ACTION_OT_axismeld_use_time_selection.register()
        self.addCleanup(self.ui.ACTION_OT_axismeld_use_time_selection.unregister)

    def drag(self, start, end, alt=False, finish='LEFTMOUSE'):
        op = self.ui.ACTION_OT_axismeld_select_time()
        press = NS(mouse_region_x=start * 4, mouse_region_y=5, alt=alt)
        self.assertEqual(op.invoke(self.ctx, press), {'RUNNING_MODAL'})
        move = NS(type='MOUSEMOVE', value='NOTHING', mouse_region_x=end * 4)
        self.assertEqual(op.modal(self.ctx, move), {'RUNNING_MODAL'})
        self.box.assert_not_called()
        if start != end:
            self.assertEqual(self.ui._time_ranges[self.ui._time_owner(self.ctx)], tuple(sorted((start, end))))
        return op.modal(self.ctx, NS(type=finish, value='RELEASE', mouse_region_x=end * 4))

    def test_forward_range_independent_of_preview(self):
        self.assertEqual(self.drag(15, 75), {'FINISHED'})
        self.box.assert_called_once_with('EXEC_DEFAULT', mode='SET', axis_range=True,
                                         xmin=58, xmax=302, ymin=0, ymax=0)
        self.assertEqual(self.scene.frame_current, 75)
        state = self.ui.ACTION_OT_axismeld_preview_range._state
        self.assertEqual(state(self.scene), (True, 30, 60))
        self.ui.ACTION_OT_axismeld_use_time_selection().execute(self.ctx)
        self.assertEqual(state(self.scene), (True, 15, 75))
        self.ui.ACTION_OT_axismeld_reset_playback_range().execute(self.ctx)
        self.assertEqual(state(self.scene), (False, 15, 75))
        self.assertEqual((self.scene.frame_start, self.scene.frame_end), (10, 120))

    def test_preview_before_selection(self):
        state = self.ui.ACTION_OT_axismeld_preview_range._state
        apply = self.ui.ACTION_OT_axismeld_use_time_selection()
        restore = self.ui.ACTION_OT_axismeld_before_selection()
        self.assertFalse(restore.poll(self.ctx))
        self.assertEqual(apply.execute(self.ctx), {'CANCELLED'})
        self.scene.use_preview_range = False
        self.drag(22, -5, alt=True)
        self.assertEqual(apply.execute(self.ctx), {'FINISHED'})
        self.assertEqual(state(self.scene), (True, -5, 22))
        self.assertEqual(apply.execute(self.ctx), {'CANCELLED'})
        self.ui._clear_time_ranges()
        self.assertTrue(restore.poll(self.ctx))
        self.assertEqual(restore.execute(self.ctx), {'FINISHED'})
        self.assertEqual(state(self.scene), (False, 30, 60))
        self.assertFalse(restore.poll(self.ctx))
        self.assertEqual((self.scene.frame_current, self.scene.frame_subframe), (20, .5))
        self.assertEqual((self.scene.frame_start, self.scene.frame_end), (10, 120))

    def test_latest_change_shared_by_scene_only(self):
        apply = self.ui.ACTION_OT_axismeld_use_time_selection()
        restore = self.ui.ACTION_OT_axismeld_before_selection()
        self.drag(15, 21)
        apply.execute(self.ctx)
        self.box.reset_mock()
        self.drag(62, 66)
        apply.execute(self.ctx)
        self.ctx.window = NS(as_pointer=lambda: 300)
        self.assertFalse(apply.poll(self.ctx))
        self.ctx.scene = deepcopy(self.scene)
        self.ctx.scene.session_uid += 1
        self.assertFalse(restore.poll(self.ctx))
        self.ctx.scene = self.scene
        self.assertEqual(restore.execute(self.ctx), {'FINISHED'})
        self.assertEqual(self.ui.ACTION_OT_axismeld_preview_range._state(self.scene), (True, 15, 21))

    def test_file_snapshot_and_guards(self):
        hook = self.ui.ACTION_OT_axismeld_use_time_selection
        hook.register()
        load, = self.bpy.app.handlers.load_post
        restore = self.ui.ACTION_OT_axismeld_loaded_preview()
        other = deepcopy(self.scene)
        other.session_uid = 43
        other.frame_preview_end = 95
        self.bpy.data.scenes.append(other)
        self.bpy.data.filepath = 'a.blend'
        load('a.blend')
        self.assertFalse(restore.poll(self.ctx))
        self.drag(20, 71)
        hook().execute(self.ctx)
        for obj, key, value in ((self.ctx, 'maya', False), (self.scene, 'is_editable', False),
                                (self.ctx.screen, 'is_animation_playing', True)):
            old = getattr(obj, key)
            setattr(obj, key, value)
            self.assertFalse(restore.poll(self.ctx))
            self.assertEqual(restore.execute(self.ctx), {'CANCELLED'})
            setattr(obj, key, old)
        self.ctx.scene = other
        other.frame_preview_end = 125
        self.assertEqual(restore.execute(self.ctx), {'FINISHED'})
        self.assertEqual(other.frame_preview_end, 95)
        self.ctx.scene = self.scene
        self.assertEqual(self.scene.frame_preview_end, 71)
        self.bpy.data.filepath = 'b.blend'
        load('b.blend')
        self.assertFalse(self.ui.ACTION_OT_axismeld_before_selection.poll(self.ctx))
        self.scene.frame_preview_end = 80
        self.assertEqual(restore.execute(self.ctx), {'FINISHED'})
        self.assertEqual(self.scene.frame_preview_end, 71)
        self.bpy.data.filepath = ''
        load('')
        self.scene.frame_preview_end = 82
        self.assertFalse(restore.poll(self.ctx))
        hook.unregister()
        self.assertFalse(self.bpy.app.handlers.load_post)

    def test_recall_labels(self):
        self.bpy.data.filepath = 'shot.blend'
        self.bpy.app.handlers.load_post[0]('shot.blend')
        self.scene.use_preview_range = False
        self.drag(25, 36)
        self.ui.ACTION_OT_axismeld_use_time_selection().execute(self.ctx)
        for chinese, previous, loaded in ((True, '套用选段前  预览关', '打开文件时  30 – 60'),
                                          (False, 'Before Selection  Preview Off', 'On File Open  30 – 60')):
            self.ctx.chinese = chinese
            layout = Mock()
            self.ui.TIME_MT_axismeld_range.draw(NS(layout=layout), self.ctx)
            self.assertEqual([call.kwargs['text'] for call in layout.operator.call_args_list[-2:]],
                             [previous, loaded])

    def test_reverse_keep_time_and_abort(self):
        self.assertEqual(self.drag(61, 31, alt=True), {'FINISHED'})
        self.box.reset_mock()
        owner = self.ui._time_owner(self.ctx)
        for event in ('ESC', 'RIGHTMOUSE', 'WINDOW_DEACTIVATE'):
            self.assertEqual(self.drag(15, 80, finish=event), {'CANCELLED'})
            self.assertEqual((self.scene.frame_current, self.scene.frame_subframe), (20, .5))
            self.assertEqual(self.ui._time_ranges, {owner: (31, 61)})
        self.box.assert_not_called()
        self.assertEqual(len(self.bpy.app.handlers.load_pre), 1)
        clear = self.ui.ACTION_OT_axismeld_clear_time_selection()
        self.assertEqual(clear.invoke(self.ctx, None), {'PASS_THROUGH'})
        self.assertFalse(self.ui._time_ranges)
        self.assertFalse(self.bpy.app.handlers.load_pre)

    def test_plain_click_override_keeps_highlight(self):
        self.drag(20, 35)
        item = NS(type='LEFTMOUSE', active=True, idname='test.my_click', key_modifier='NONE', any=False,
                  ctrl=False, alt=False, shift=False, oskey=False, is_user_defined=True)
        config = NS(keymaps={'Time Scrub': NS(is_user_modified=True, keymap_items=[item])})
        clear = self.ui.ACTION_OT_axismeld_clear_time_selection()
        for layer in ('user', 'addon'):
            configs = NS(user=None, addon=None)
            setattr(configs, layer, config)
            self.ctx.window_manager.keyconfigs = configs
            self.assertEqual(clear.invoke(self.ctx, item), {'PASS_THROUGH'})
            self.assertEqual(self.ui._time_ranges[self.ui._time_owner(self.ctx)], (20, 35))
        item.active = False
        self.assertEqual(clear.invoke(self.ctx, item), {'PASS_THROUGH'})
        self.assertFalse(self.ui._time_ranges)

    def test_click_preserves_native_extend_and_column(self):
        self.assertEqual(self.drag(21, 21, alt=True), {'FINISHED'})
        self.click.assert_called_once_with('EXEC_DEFAULT', extend=True, column=True, mouse_x=84, mouse_y=5)
        self.box.assert_not_called()
        self.assertFalse(self.ui._time_ranges)

    def test_navigation_uses_native_operators(self):
        op = self.ui.ACTION_OT_axismeld_time_navigation()
        screen = self.bpy.ops.screen
        for command, native, kwargs in (
                ('PREV_KEY', screen.keyframe_jump, {'next': False}),
                ('NEXT_KEY', screen.keyframe_jump, {'next': True}),
                ('PREV_FRAME', screen.frame_offset, {'delta': -1}),
                ('NEXT_FRAME', screen.frame_offset, {'delta': 1}),
                ('START', screen.frame_jump, {'end': False}),
                ('PLAY', screen.animation_play, {}), ('PLAY', screen.animation_pause, {})):
            self.ctx.screen.is_animation_playing = native is screen.animation_pause
            op.command = command
            native.return_value = {'FINISHED'}
            self.assertEqual(op.execute(self.ctx), {'FINISHED'})
            native.assert_called_once_with(**kwargs)
            native.reset_mock()
        self.ctx.maya = False
        self.assertFalse(op.poll(self.ctx))

    def test_user_and_addon_override_navigation(self):
        item = NS(type='V', active=True, idname='test.play', key_modifier='NONE', any=False,
                  ctrl=False, alt=True, shift=False, oskey=False, is_user_defined=True)
        config = NS(keymaps={'Dopesheet': NS(is_user_modified=True, keymap_items=[item])})
        op = self.ui.ACTION_OT_axismeld_time_navigation()
        op.command = 'PLAY'
        for layer in ('user', 'addon'):
            configs = NS(user=None, addon=None)
            setattr(configs, layer, config)
            self.ctx.window_manager.keyconfigs = configs
            self.assertEqual(op.invoke(self.ctx, item), {'PASS_THROUGH'})
        self.bpy.ops.screen.animation_play.assert_not_called()

    def test_frame_lock_and_hard_limits(self):
        def bounds():
            return [self.ui._frame_at(self.scene, self.view, x) for x in (-8000, 8000)]
        self.assertEqual(bounds(), [-500, 500])
        self.scene.lock_frame_selection_to_range = True
        self.assertEqual(bounds(), [30, 60])
        self.scene.use_preview_range = False
        self.assertEqual(bounds(), [10, 120])

    def test_context_and_file_isolation(self):
        self.drag(15, 20)
        self.assertTrue(self.ui.ACTION_OT_axismeld_use_time_selection.poll(self.ctx))
        self.ctx.area = NS(as_pointer=lambda: 19)
        self.assertFalse(self.ui.ACTION_OT_axismeld_use_time_selection.poll(self.ctx))
        self.ctx.maya = False
        for mode in ('TIMELINE', 'DOPESHEET'):
            self.ctx.space_data.mode = mode
            self.assertFalse(self.ui.ACTION_OT_axismeld_select_time.poll(self.ctx))
            self.assertFalse(self.ui.ACTION_OT_axismeld_reset_playback_range.poll(self.ctx))
            self.ctx.maya = True
        self.bpy.app.handlers.load_pre[0](None)
        self.assertFalse(self.ui._time_ranges)
        self.assertIsNone(self.ui._range_draw_handle)

    def test_bilingual_menus(self):
        for chinese, title, selected in ((True, '循环播放', '往复'), (False, 'Playback Looping', 'Oscillate')):
            self.ctx.chinese = chinese
            layout = Mock()
            self.ui.maya_timeline_context_menu(layout, self.ctx)
            self.assertEqual([call.kwargs['text'] for call in layout.menu.call_args_list], [
                '时间书签' if chinese else 'Time Bookmarks', '播放速度' if chinese else 'Playback Speed', title,
                '将范围设为' if chinese else 'Set Range To', '适配显示' if chinese else 'Frame Timeline',
                '声音' if chinese else 'Sound'])
            layout.prop.assert_called_once_with(self.ctx.space_data, 'show_seconds',
                                                text='标尺使用时间码' if chinese else 'Use Timecode on Ruler',
                                                translate=False)
            layout.reset_mock()
            self.ui.TIME_MT_axismeld_loop.draw(NS(layout=layout), self.ctx)
            self.assertEqual(layout.operator.call_count, 5)
            self.assertEqual([call.kwargs['text'] for call in layout.operator.call_args_list
                              if call.kwargs['icon'] == 'RADIOBUT_ON'], [selected])
        self.ctx.maya = False
        layout = Mock()
        self.ui.maya_timeline_context_menu(layout, self.ctx)
        layout.menu.assert_not_called()


if __name__ == '__main__':
    unittest.main()
