# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 private-window driver: native settings, no synthetic brush strokes."""
import bpy
from axismeld_native_brush_fixture import activate, check_retirement


def _fixture(name):
    assert bpy.context.mode == 'OBJECT'
    assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
    obj = bpy.context.active_object
    obj.name = name
    obj.shape_key_add(name='Basis', from_mix=False)
    target = obj.shape_key_add(name='Target', from_mix=False)
    target.data[0].co.z += 0.5
    target.value = 1.0
    obj.active_shape_key_index = 1
    bpy.context.view_layer.update()
    return obj, target


def _positions(obj):
    return tuple((key.name, tuple(tuple(p.co) for p in key.data)) for key in obj.data.shape_keys.key_blocks)


def _right(area):
    sidebar = next(r for r in area.regions if r.type == 'UI')
    visible = area.spaces.active.show_region_ui
    props, = (a for a in bpy.context.window.screen.areas if a.type == 'PROPERTIES')
    nav, = (r for r in props.regions if r.type == 'NAVIGATION_BAR')
    assert nav.alignment == 'RIGHT' and nav.width > 1 and not props.spaces.active.show_properties_tool
    return (visible, sidebar.active_panel_category if visible else None, sidebar.width,
            props.spaces.active.as_pointer(), props.width)


def _before_tool(api):
    area, region = api['loc']()
    assert area.axismeld_outliner_tool and area.axismeld_active_view_region == region
    outline, = (a for a in api['win'].screen.areas if a.type == 'OUTLINER')
    space = outline.spaces.active
    old_filter = space.filter_text
    space.filter_text = 'R5'
    right = _right(area)
    assert right[1] != 'Tool'
    return outline, space.as_pointer(), old_filter, right


def _tool(api, previous):
    outline, original, old_filter, right = previous
    area, region = api['loc']()
    assert area.axismeld_active_view_region == region and _right(area) == right
    assert outline.type == 'VIEW_3D' and not outline.axismeld_active_view_region
    panel, = (r for r in outline.regions if r.type == 'UI' and r.width > 40 and r.height > 1)
    with bpy.context.temp_override(window=api['win'], area=outline, region=panel):
        assert outline.axismeld_tool_source() == area
    with api['view']():
        assert bpy.ops.screen.axismeld_focus_outliner('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from api['wait'](8)
    assert outline.type == 'OUTLINER' and outline.spaces.active.as_pointer() == original
    assert outline.spaces.active.filter_text == 'R5' and _right(area) == right
    outline.spaces.active.filter_text = old_filter


def _smooth(api):
    check_retirement()
    with api['view']():
        obj, target = _fixture('R5 Smooth')
        other = obj.shape_key_add(name='Dependent', from_mix=False)
        other.relative_key = target
        obj.active_shape_key_index = 1
        before = _positions(obj)
        assert bpy.ops.object.mode_set(mode='SCULPT') == {'FINISHED'}
    try:
        yield from api['wait'](8)
        with api['view']():
            assert other.relative_key == target
            brush = activate(bpy.context, 'Smooth')
            assert brush.sculpt_brush_type == 'SMOOTH'
            previous = _before_tool(api)
            assert bpy.ops.view3d.axismeld_show_tool_settings() == {'FINISHED'}
        yield from api['wait'](10)
        yield from _tool(api, previous)
        with api['view']():
            assert bpy.context.tool_settings.sculpt.brush == brush
            assert obj.active_shape_key == target and _positions(obj) == before
    finally:
        with api['view']():
            bpy.ops.object.mode_set(mode='OBJECT')


def _mask(api):
    check_retirement()
    with api['view']():
        obj, target = _fixture('R5 Mask')
        before = _positions(obj)
        group = obj.vertex_groups.new(name='Target Mask')
        group.add([0], 0.5, 'REPLACE')
        target.vertex_group = group.name
        previous = obj.vertex_groups.new(name='Keep')
        obj.vertex_groups.active_index = previous.index
        bpy.context.view_layer.update()
    try:
        with api['view']():
            tabs = _before_tool(api)
            assert obj.vertex_groups.active == previous
            obj.vertex_groups.active_index = group.index
            assert bpy.ops.object.mode_set(mode='WEIGHT_PAINT') == {'FINISHED'}
        yield from api['wait'](8)
        with api['view']():
            assert bpy.ops.view3d.axismeld_show_tool_settings() == {'FINISHED'}
        yield from api['wait'](10)
        yield from _tool(api, tabs)
        assert obj.mode == 'WEIGHT_PAINT' and obj.vertex_groups.active == group
        assert group.weight(0) == 0.5 and _positions(obj) == before
    finally:
        with api['view']():
            if obj.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')


def cases():
    return [('smooth_target', _smooth), ('mask_target', _mask)]
