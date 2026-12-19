# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 private window case for the two Display > Kinematics > Joints rows."""
import bpy
from axismeld import modeling_adapter


def _armatures(api):
    ctx = bpy.context
    win = api['win']
    windows = ctx.window_manager.windows
    before = set(windows)
    with api['view']():
        assert ctx.mode == 'OBJECT'
        main = ctx.space_data
        layer = ctx.view_layer
        assert main.show_object_viewport_armature and main.show_object_viewport_empty
        assert bpy.ops.object.armature_add(enter_editmode=False) == {'FINISHED'}
        rig = ctx.active_object
        hidden = bpy.data.objects.new('R5 hidden', rig.data)
        control = bpy.data.objects.new('R5 separate control', None)
        for obj in (hidden, control):
            ctx.collection.objects.link(obj)
        layer.update()
        hidden.hide_set(True, view_layer=layer)
        assert bpy.ops.screen.area_dupli('INVOKE_DEFAULT', False) == {'FINISHED'}
    yield from api['wait'](10)
    child, = set(windows) - before
    assert child.parent == win and child.view_layer == layer
    area, = child.screen.areas
    side = area.spaces.active
    assert side.type == 'VIEW_3D' and side != main

    def visible(view):
        return tuple(obj.visible_get(view_layer=layer, viewport=view) for obj in (rig, hidden, control))

    def protected():
        return (main.overlay.show_bones, main.overlay.show_xray_bone, main.show_object_select_armature,
                rig.select_get(view_layer=layer), layer.objects.active, hidden.hide_get(view_layer=layer),
                rig.data.bones[0].hide, rig.hide_render, rig.hide_viewport, side.show_object_viewport_armature)

    initial = protected()
    try:
        assert visible(main) == visible(side) == (True, False, True)
        for verb, show in (('hide', False), ('show', True)):
            cmd = 'display.' + verb + '_type_armature'
            assert api['dispatch'](cmd) == {'FINISHED'}, cmd
            yield from api['wait'](6)
            with api['view']():
                assert main.show_object_viewport_armature == show
                assert modeling_adapter.command_state(ctx, cmd) == ('radio', True)
                assert visible(main) == (show, False, True), (cmd, visible(main))
                assert visible(side) == (True, False, True), (cmd, visible(side))
                assert protected() == initial, (cmd, protected(), initial)
    finally:
        main.show_object_viewport_armature = True
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with ctx.temp_override(window=child, area=area, region=region):
            assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
        yield from api['wait'](8)
    assert set(windows) == before


def cases():
    return [('armature_filter', _armatures)]
