# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check actual Maya viewport header decisions in isolated General and UV Edit workspaces."""
import os
from pathlib import Path
import sys
import traceback

import bpy
from bl_ui.space_view3d import VIEW3D_MT_editor_menus

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert not bpy.app.background and not bpy.app.factory_startup and not bpy.app.online_access
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.data.filepath and Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False


def suite():
    win = C.window
    obj = win.view_layer.objects.active
    assert win.workspace.get('axismeld_maya_layout') and obj.type == 'MESH'
    seen = []
    original = VIEW3D_MT_editor_menus.draw_mode_menus

    def trace(layout, context, **options):
        if context.mode == 'EDIT_MESH':
            seen.append((context.workspace.session_uid, options.get('show_uv', True)))
        original(layout, context, **options)

    VIEW3D_MT_editor_menus.draw_mode_menus = staticmethod(trace)
    try:
        for name in ('GENERAL', 'UV', 'GENERAL'):
            if seen:
                with C.temp_override(window=win):
                    assert bpy.ops.workspace.axismeld_workspace_profile(
                        'EXEC_DEFAULT', False, action='PRESET', target=name) == {'FINISHED'}
                yield from range(22)
            area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
            region = next(r for r in area.regions if r.type == 'WINDOW')
            with C.temp_override(window=win, area=area, region=region):
                assert C.active_object == obj
                if obj.mode != 'EDIT':
                    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
                assert C.mode == 'EDIT_MESH' and hasattr(bpy.types, 'VIEW3D_MT_uv_map')
                assert bpy.ops.uv.unwrap.poll()
                seen.clear()
                area.tag_redraw()
            yield from range(9)
            expected = (win.workspace.session_uid, name == 'UV')
            assert set(seen) == {expected}, (name, expected, seen)
            path = ROOT / f'{name}-{win.workspace.session_uid}.png'
            if not path.exists():
                with C.temp_override(window=win):
                    assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
            print('VIEWPORT_UV', name, expected, flush=True)
    finally:
        VIEW3D_MT_editor_menus.draw_mode_menus = staticmethod(original)
    print('AXISMELD_VIEWPORT_UV_MENU_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1.2)
