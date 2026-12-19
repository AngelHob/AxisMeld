# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 window runner: group three viewport filters without affecting another view."""

import bpy
from axismeld import hotbox_runtime
from axismeld_r4_filter_cases import _rows


def _geometry(api):
    ctx = bpy.context
    windows = ctx.window_manager.windows
    before = set(windows)
    command = 'display.viewport_geometry'
    fields = ('show_object_viewport_curve', 'show_object_viewport_surf', 'show_object_viewport_mesh')

    def flags(view):
        return tuple(getattr(view, prop) for prop in fields)

    with api['view']():
        view = ctx.space_data
        saved = flags(view)
        assert bpy.ops.screen.area_dupli('INVOKE_DEFAULT', False) == {'FINISHED'}
    yield from api['wait'](10)
    child, = set(windows) - before
    area, = child.screen.areas
    peer = area.spaces.active

    def protected():
        return (flags(peer), view.show_object_viewport_curves, view.show_object_viewport_camera,
                view.show_object_viewport_empty, view.overlay.show_surface_hulls,
                view.show_object_select_curve, view.show_object_select_surf, view.show_object_select_mesh)

    try:
        assert peer.type == 'VIEW_3D' and peer != view
        original = protected()
        view.show_object_viewport_curve = True
        view.show_object_viewport_surf = False
        view.show_object_viewport_mesh = True
        for action, expected in ((None, (True, False, True)), (command, (True,) * 3),
                                 (command, (False,) * 3), ('display.viewport_curve', (True, False, False)),
                                 (command, (True,) * 3)):
            if action:
                with api['view']():
                    assert hotbox_runtime.dispatch(ctx, action) == {'FINISHED'}, action
            yield from api['wait'](4)
            with api['view']():
                assert flags(view) == expected and protected() == original, (action, flags(view), protected())
                rows = _rows()
                row = rows['m3.' + command]
                assert row['command'] == command and row['enabled'] and row['indicator'] == 'checkbox', row
                assert row['checked'] == all(expected), row
                assert not rows['maya.pane.show.playblast_display.curves_surfaces'].get('command')
                api['log']('R12_GEOMETRY', action, flags(view), row['checked'])
    finally:
        for name, value in zip(fields, saved):
            setattr(view, name, value)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with ctx.temp_override(window=child, area=area, region=region):
            assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from api['wait'](8)
    assert set(windows) == before


def cases():
    return [('viewport_geometry', _geometry)]
