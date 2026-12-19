# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Return from the normals list and release without moving into a new command."""

import bpy
import numpy as np

from axismeld_r4_channel_cases import _panel_image


def _retreat(api):
    ctx, win = bpy.context, api['win']
    put, wait = api['put'], api['wait']

    def state():
        with api['view']():
            obj = ctx.active_object
            return (ctx.mode, win.workspace.tools.from_space_view3d_mode('OBJECT').idname,
                    obj.name, len(obj.data.vertices), len(obj.data.polygons))

    initial = state()
    assert initial[0] == 'OBJECT'
    x, _ = api['mid']()
    post = (x, 220)
    put('MOUSEMOVE', 'NOTHING', post)
    yield from wait(3)
    put('LEFT_SHIFT', 'PRESS', post, shift=True)
    put('RIGHTMOUSE', 'PRESS', post, shift=True)
    yield from wait(8)
    region = api['loc']()[1]
    start = _panel_image(api, region, 'weld-start')
    opened = [op.bl_idname for op in win.modal_operators]
    area, region = api['loc']()
    api['log']('POST', initial, opened, region.x, region.y, region.width, region.height)
    assert 'VIEW3D_OT_axismeld_hotbox' in opened, opened
    center = 514
    put('MOUSEMOVE', 'NOTHING', (x + 95, center - 28), shift=True)
    yield from wait(8)
    child = _panel_image(api, region, 'weld-child')
    # A normals flyout must really have appeared to the right of the root.
    sx, sy = x + 225 - region.x, center - region.y
    patch = np.s_[sy - 38:sy + 38, sx:sx + 134]
    assert np.count_nonzero(np.abs(start[patch] - child[patch]) > .03) > 500
    retract = (x, center + 56)
    put('MOUSEMOVE', 'NOTHING', retract, shift=True)
    yield from wait(5)
    returned = _panel_image(api, region, 'weld-return')
    assert np.count_nonzero(np.abs(child[patch] - returned[patch]) > .03) > 500
    put('RIGHTMOUSE', 'RELEASE', retract, shift=True)
    put('LEFT_SHIFT', 'RELEASE', retract)
    yield from wait(10)
    api['log']('LIST_RETREAT', post, retract, initial, state())
    assert state() == initial and not win.modal_operators


def _domains(api):
    from axismeld.context_modeling_hotbox import MODEL_ROOTS, modeling_root
    put, wait, win = api['put'], api['wait'], api['win']
    with api['view']():
        obj = bpy.context.active_object
        mode = tuple(bpy.context.tool_settings.mesh_select_mode)
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    try:
        for domain, root in enumerate(MODEL_ROOTS):
            with api['view']():
                bpy.context.tool_settings.mesh_select_mode = tuple(i == domain for i in range(3))
                bpy.ops.mesh.select_all(action='SELECT')
                assert modeling_root(bpy.context) == root
            pos = api['mid']()
            put('MOUSEMOVE', 'NOTHING', pos)
            yield from wait(4)
            put('RIGHTMOUSE', 'PRESS', pos, shift=True)
            yield from wait(6)
            opened = [op.bl_idname for op in win.modal_operators]
            api['log']('EDIT_MARKING', root, opened)
            assert 'VIEW3D_OT_axismeld_hotbox' in opened, (root, opened)
            api['grab']('options-' + root.rsplit('_', 1)[1])
            put('ESC', 'PRESS', pos, shift=True)
            put('ESC', 'RELEASE', pos, shift=True)
            put('RIGHTMOUSE', 'RELEASE', pos, shift=True)
            put('LEFT_SHIFT', 'RELEASE', pos)
            yield from wait(6)
            with api['view']():
                assert not win.modal_operators and modeling_root(bpy.context) == root
                assert obj.data.total_vert_sel == len(obj.data.vertices)
    finally:
        with api['view']():
            bpy.ops.object.mode_set(mode='OBJECT')
            bpy.context.tool_settings.mesh_select_mode = mode
        yield from wait(6)


def cases():
    return [('list_center_return', _retreat), ('component_options', _domains)]
