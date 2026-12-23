# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the shared mesh, locked axis and transformed parent in a real scrub."""

from math import pi

import bpy
from mathutils import Vector
from bl_ui import space_axismeld_channel_preview as preview
from bl_ui import space_axismeld_dock as dock
from axismeld_r6_control_cases import _drag


def _multi(api):
    ctx = bpy.context
    put, wait = api['put'], api['wait']
    with api['view']():
        obj = ctx.active_object
        assert obj.type == 'MESH' and len(ctx.selected_objects) == 1
        original = obj.location.copy()
        parent = bpy.data.objects.new('R12 Parent', None)
        child, locked = obj.copy(), obj.copy()
        for item in (parent, child, locked):
            ctx.collection.objects.link(item)
        parent.rotation_euler.z = pi / 2
        parent.scale.x = 1.5
        child.parent = parent
        child.location = (0, -3, 0)
        locked.location = (-3, 0, 0)
        locked.lock_location[0] = True
        ctx.view_layer.update()
        for item in (child, locked):
            item.select_set(True)
        assert set(ctx.selected_objects) == {obj, child, locked}
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
        token = dock._channel_token(ctx)
        assert bpy.ops.ui.axismeld_select_channel('INVOKE_DEFAULT', False, token=token, row=0) == {'FINISHED'}
        start_world = {o.session_uid: o.matrix_world.copy() for o in (obj, child, locked)}
    yield from wait(6)
    _, region = api['loc']()
    start = region.x + region.width // 4, region.y + region.height // 3
    end = start[0] + 100, start[1]
    try:
        put('MOUSEMOVE', 'NOTHING', start)
        yield from wait(4)
        put('MIDDLEMOUSE', 'PRESS', start)
        yield from wait(3)
        put('MOUSEMOVE', 'NOTHING', (start[0] + 36, start[1]))
        yield from wait(3)
        put('MOUSEMOVE', 'NOTHING', end)
        yield from wait(7)
        with api['view']():
            assert preview.counts(token) == (2, 2), preview.counts(token)
            wires = preview.current(ctx).wires
            assert set(wires) == {obj.session_uid, child.session_uid}
            a, b = wires[obj.session_uid], wires[child.session_uid]
            assert a.lines is b.lines and a.lines.shape is not None
            assert (a.matrix.translation - original - Vector((1, 0, 0))).length < 1e-5
            assert (b.matrix.translation - Vector((3, 1.5, 0))).length < 1e-5
            assert all(o.matrix_world == start_world[o.session_uid] for o in (obj, child, locked))
            assert preview._space(ctx, child, {parent.session_uid}) is None
            assert len(preview._geometry(obj, 0)) == 24
        api['grab']('multiple-wire')
        put('ESC', pt=end)
        put('ESC', 'RELEASE', end)
        put('MIDDLEMOUSE', 'RELEASE', end)
        yield from wait(6)
        assert token not in preview._previews and token not in dock._scrub_preview
        assert all(o.matrix_world == start_world[o.session_uid] for o in (obj, child, locked))
        yield from _drag(api, 'MIDDLEMOUSE', token, start, end)
        assert token not in preview._previews
        assert obj.matrix_world == a.matrix and child.matrix_world == b.matrix
        assert locked.matrix_world == start_world[locked.session_uid]
    finally:
        with api['view']():
            obj.location = original
            for item in (child, locked, parent):
                bpy.data.objects.remove(item, do_unlink=True)
            ctx.view_layer.update()


def cases():
    return [('multi_preview', _multi)]
