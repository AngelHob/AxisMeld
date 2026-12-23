# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run in the private R3 window. Exercise all four rings with the real native poll."""

import bpy

from axismeld import hotbox_catalog, hotbox_runtime, soft_selection, tool_actions, tool_hotbox


def _feedback(api):
    ctx = bpy.context
    with api['view']():
        assert ctx.mode == 'OBJECT'
        view = ctx.space_data
        shading = view.shading
        overlay = view.overlay
        previous = (shading.type, shading.color_type, shading.show_xray, overlay.show_overlays,
                    view.axismeld_soft_colors)
        selected, active = tuple(ctx.selected_objects), ctx.active_object
        bpy.ops.mesh.primitive_cube_add(enter_editmode=True)
        cube = ctx.edit_object
        mesh = cube.data
        shading.type, shading.color_type = 'SOLID', 'SINGLE'
        shading.show_xray, overlay.show_overlays, view.axismeld_soft_colors = False, True, False

    def check(enabled, checked, hint):
        todo = tool_hotbox.tool_menus(hotbox_catalog._node)
        rows = []
        while todo:
            item = todo.pop()
            todo.extend(item['children'])
            if item['command'] == soft_selection.COLOR:
                rows.append(item)
        assert {row['id'] for row in rows} == {
            f'tools.{tool}.select.soft.color' for tool in ('select', 'move', 'rotate', 'scale')}
        for row in hotbox_runtime._apply_runtime_capabilities(ctx, rows):
            assert (row['enabled'], row['checked']) == (enabled, checked) and hint in row['reason'], row

    try:
        yield from api['wait'](6)
        with api['view']():
            check(True, False, 'weights before and during transforms. The default ramp goes from yellow through orange to red')
            assert tool_actions.run(ctx, soft_selection.COLOR) == {'FINISHED'}
            overlay.show_overlays = False
            check(True, True, 'paused')
            assert tool_actions.run(ctx, soft_selection.COLOR) == {'FINISHED'}
            check(False, False, 'overlays')
            overlay.show_overlays = True
            shading.show_xray = True
            check(False, False, 'X-Ray')
            assert tool_actions.run(ctx, soft_selection.COLOR) == {'CANCELLED'}
            assert shading.show_xray and not view.axismeld_soft_colors
            shading.show_xray = False
            check(True, False, 'weights before and during transforms. The default ramp goes from yellow through orange to red')
    finally:
        with api['view']():
            (shading.type, shading.color_type, shading.show_xray, overlay.show_overlays,
             view.axismeld_soft_colors) = previous
            bpy.ops.object.mode_set(mode='OBJECT')
            bpy.data.objects.remove(cube, do_unlink=True)
            if not mesh.users:
                bpy.data.meshes.remove(mesh)
            for obj in selected:
                obj.select_set(True)
            ctx.view_layer.objects.active = active


def cases():
    return [('soft-feedback', _feedback)]
