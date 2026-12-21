# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Append cursor ownership without a GPU, user profile or running Blender."""
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch


class AppendPreviewTest(unittest.TestCase):
    def setUp(self):
        modules = Path(__file__).resolve().parents[2] / 'scripts/modules'
        self.enterContext(patch.object(sys, 'path', [str(modules), *sys.path]))
        stubs = {name: Mock() for name in (
            'bpy', 'bpy.app', 'bpy.app.handlers', 'mathutils', 'bmesh',
            'axismeld.commands', 'axismeld.context_view', 'axismeld.parameter_draw', 'axismeld.quad_preview',
            'axismeld.append_geometry', 'axismeld.append_pick', 'axismeld.quad_guard',
            'axismeld.modeling_tool_entries', 'axismeld.translations')}
        stubs['bpy.app.handlers'].persistent = lambda f: f
        stubs['axismeld.modeling_tool_entries'].ENTRIES = {'tool.mesh_append': NS(tool='append')}
        self.enterContext(patch.dict(sys.modules, stubs))
        from axismeld import append_preview, append_session
        self.preview, self.session = append_preview, append_session
        self.bpy = stubs['bpy']
        self.bpy.app.timers.is_registered.return_value = False
        self.window = NS(as_pointer=lambda: 1)
        self.ctx = NS(window=self.window, area=NS(as_pointer=lambda: 2),
                      region=NS(as_pointer=lambda: 3, tag_redraw=Mock()),
                      window_manager=NS(windows=[self.window]))
        self.bpy.context = self.ctx
        self.ctx.workspace = NS(session_uid=11, status_text_set=Mock())
        self.bpy.data.workspaces = [self.ctx.workspace]
        append_session.iface = lambda text: text
        append_preview._source = lambda ctx: (ctx.area.as_pointer(), ctx.region.as_pointer())
        append_preview._project = lambda *args: ((1, 2),)
        self.remove = self.bpy.types.WindowManager.draw_cursor_remove

    def stroke(self, count=2):
        stroke = self.session.Session.__new__(self.session.Session)
        stroke.source = (self.ctx.window.as_pointer(),)
        stroke.workspace_id = self.ctx.workspace.session_uid
        stroke.status = ''
        stroke.corners = list(range(count))
        stroke.active = stroke.drag = None
        stroke.editing = False
        frame = Mock()
        frame.options.planar = True
        stroke._draw(self.ctx, frame)
        return stroke

    def test_shared_workspace_keeps_new_status_after_old_cancel(self):
        first = self.stroke()
        self.ctx.window = NS(as_pointer=lambda: 9)
        self.ctx.window_manager.windows.append(self.ctx.window)
        second = self.stroke(3)
        expected = [first.status, second.status]
        self.assertNotEqual(*expected)
        first.clear(self.ctx)
        second._message(self.ctx)
        status = self.ctx.workspace.status_text_set
        self.assertEqual([call.args[0] for call in status.call_args_list], expected)
        self.assertEqual(set(self.preview._views), {9})
        second.clear(self.ctx)
        second.clear(self.ctx)
        self.assertEqual([call.args[0] for call in status.call_args_list], [*expected, None])

    def test_shared_workspace_restores_cached_status_on_return(self):
        first = self.stroke()
        self.ctx.window = NS(as_pointer=lambda: 9)
        self.ctx.window_manager.windows.append(self.ctx.window)
        second = self.stroke(3)
        expected = [first.status, second.status, first.status]
        self.ctx.window = self.window
        first._message(self.ctx)
        second.clear(self.ctx)
        first._message(self.ctx)
        status = self.ctx.workspace.status_text_set
        self.assertEqual([call.args[0] for call in status.call_args_list], expected)
        self.assertEqual(set(self.preview._views), {1})

    def test_shared_workspace_tracking_is_independent_per_workspace(self):
        original = self.ctx.workspace
        first = self.stroke()
        self.ctx.workspace = NS(session_uid=12, status_text_set=Mock())
        self.bpy.data.workspaces.append(self.ctx.workspace)
        second = self.stroke()
        first.clear(self.ctx)
        original.status_text_set.assert_called_with(None)
        self.ctx.workspace.status_text_set.assert_called_once_with(second.status)
        second.clear(self.ctx)
        self.ctx.workspace.status_text_set.assert_called_with(None)

    def test_cancel_after_region_loss_is_idempotent(self):
        stroke = self.stroke()
        self.ctx.area = self.ctx.region = None
        stroke.clear(self.ctx)
        stroke.clear(self.ctx)
        self.assertFalse(self.preview._views)
        self.remove.assert_called_once()

    def test_old_cancel_preserves_new_stroke_and_hover(self):
        first, second = self.stroke(), self.stroke()
        first.clear(self.ctx)
        self.assertIn(1, self.preview._views)
        self.ctx.region = NS(as_pointer=lambda: 4, tag_redraw=Mock())
        self.preview.show(self.ctx, hover=((0, 0, 0),))
        second.clear(self.ctx)
        self.assertIn(1, self.preview._views)
        self.remove.assert_not_called()
        self.preview.clear(self.ctx)
        self.remove.assert_called_once()

    def test_hover_window_closed_before_draw(self):
        self.preview.show(self.ctx, hover=((0, 0, 0),))
        self.ctx.window = NS(as_pointer=lambda: 9)
        self.ctx.window_manager.windows = [self.ctx.window]
        self.preview._draw((0, 0))
        self.assertFalse(self.preview._views)
        self.remove.assert_not_called()
        self.bpy.app.timers.register.assert_called_once_with(self.preview._detach, first_interval=0.0)
        self.preview.show(self.ctx, hover=((0, 0, 0),))
        self.preview._detach()
        self.remove.assert_not_called()

    def test_cancel_from_another_window_keeps_its_hover(self):
        stroke = self.stroke()
        self.ctx.window = NS(as_pointer=lambda: 9)
        self.ctx.window_manager.windows.append(self.ctx.window)
        self.preview.show(self.ctx, hover=((0, 0, 0),))
        stroke.clear(self.ctx)
        self.assertEqual(set(self.preview._views), {9})
        self.remove.assert_not_called()


if __name__ == '__main__':
    unittest.main()
