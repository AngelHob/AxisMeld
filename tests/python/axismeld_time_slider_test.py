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
        self.assertEqual(base[2:], result[2:])
        self.assertEqual(result[1][2]['items'][0], reset)
        self.assertNotIn('action.axismeld_reset_playback_range', [i[0] for i in result[1][2]['items']])
        events = result[0][2]['items']
        self.assertEqual(events[0][0], 'action.axismeld_clear_time_selection')
        self.assertEqual(events[1:3], [plain, custom])
        self.assertEqual(events[3:], [('action.axismeld_select_time',
                                       dict(type='LEFTMOUSE', value='PRESS', shift=True, alt=True), None)])

    def test_missing_shortcuts(self):
        base = [('Time Scrub', dict(space_type='EMPTY', region_type='WINDOW'), {'items': []}),
                ('Dopesheet', dict(space_type='DOPESHEET_EDITOR', region_type='WINDOW'), {'items': []})]
        scrub, action = generate_keymaps(base, {})
        self.assertEqual([event for _, event, _ in scrub[2]['items']], [
            dict(type='LEFTMOUSE', value='PRESS', shift=True),
            dict(type='LEFTMOUSE', value='PRESS', shift=True, alt=True)])
        self.assertEqual(action[2]['items'][0], ('action.axismeld_reset_playback_range',
                                                dict(type='BACK_SLASH', value='PRESS', alt=True), None))
        navigation = action[2]['items'][1:]
        self.assertEqual([k for _, _, settings in navigation for _, k in settings['properties']],
                         ['PREV_KEY', 'NEXT_KEY', 'PREV_FRAME', 'NEXT_FRAME', 'PLAY', 'START'])
        self.assertEqual([e.get('repeat', False) for _, e, _ in navigation], [True] * 4 + [False] * 2)
        self.assertEqual(generate_keymaps([scrub, action], {}), [scrub, action])


class TimeSliderTest(unittest.TestCase):
    def setUp(self):
        self.box = Mock(return_value={'FINISHED'})
        self.click = Mock(return_value={'FINISHED'})
        self.box.poll.return_value = True
        self.scene = NS(session_uid=42, frame_start=10, frame_end=120, frame_current=20, frame_subframe=.5,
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
                      data=NS(scenes=[self.scene]), types=NS(SpaceDopeSheetEditor=Mock()),
                      app=NS(handlers=NS(load_pre=[])))
        layout = NS(is_maya=lambda c: c.maya, _t=lambda c, en, zh: zh if c.chinese else en)
        modules = patch.dict(sys.modules, {
            'bpy': self.bpy, 'bpy.props': NS(IntProperty=Mock(), EnumProperty=Mock()),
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
            self.assertEqual(layout.menu.call_args_list[0].kwargs['text'], title)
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
