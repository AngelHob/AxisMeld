# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 private window: real boundary-chain drags, hidden exits and edit Undo."""

import os

import bmesh
import bpy
from axismeld import adapter
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector


_ROWS, _COLS = 128, 32
_TOOL = 'builtin.axismeld_target_weld'
_MODAL = 'MESH_OT_axismeld_target_weld'
_POINT, _CORNER = 'RC weld weight', 'RC original corner'


def _grid(ctx):
    # Two independent strips with equal row spacing, CCW faces and opposing
    # boundary winding. Use binary fractions for exact midpoint comparisons.
    coords, faces = [], []
    width = _COLS + 1
    for start in (-.5 - _COLS / 2, .5):
        base = len(coords)
        for j in range(_ROWS + 1):
            for i in range(width):
                coords.append((start + i / 2, (j - _ROWS // 2) / 2, 0))
                if i < _COLS and j < _ROWS:
                    k = base + j * width + i
                    faces.append((k, k + 1, k + width + 1, k + width))
    mesh = bpy.data.meshes.new('RC weld strips')
    mesh.from_pydata(coords, [], faces)
    mesh.update()
    weights = mesh.attributes.new(_POINT, 'FLOAT', 'POINT')
    for item, (x, y, _) in zip(weights.data, coords):
        item.value = x + 64 * y
    corners = mesh.attributes.new(_CORNER, 'INT', 'CORNER')
    for k, item in enumerate(corners.data):
        item.value = k + 1
    obj = bpy.data.objects.new(mesh.name, mesh)
    ctx.collection.objects.link(obj)
    obj.location = (5, -7, 2)
    obj.scale = (1.5, 1.25, .75)
    for other in ctx.selected_objects:
        other.select_set(False)
    obj.select_set(True)
    ctx.view_layer.objects.active = obj
    ctx.view_layer.update()
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    if tuple(ctx.tool_settings.mesh_select_mode) != (False, True, False):
        assert bpy.ops.mesh.select_mode(type='EDGE') == {'FINISHED'}
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(mesh)
    for e in bm.edges:
        if all(v.co.x == -.5 for v in e.verts):
            e.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
    assert sum(e.select for e in bm.edges) == _ROWS
    return obj.name


def _state(ctx, name, destination=None):
    """Canonicalize by local coordinates, never BMesh numbering or loop start.

    With a destination, predict the surviving geometry from the untouched input.
    The affine point attribute equals the target value or the exact pair average.
    """
    obj = ctx.edit_object
    assert obj.name == name and obj == ctx.active_object and len(ctx.objects_in_mode) == 1
    assert tuple(ctx.tool_settings.mesh_select_mode) == (False, True, False)
    bm = bmesh.from_edit_mesh(obj.data)
    weight = bm.verts.layers.float[_POINT]
    corner = bm.loops.layers.int[_CORNER]

    def position(v):
        x, y, z = v.co
        return (destination if destination is not None and abs(x) == .5 else x, y, z)

    positions = {v: position(v) for v in bm.verts}
    points = set()
    for v, co in positions.items():
        assert v[weight] == v.co.x + 64 * v.co.y, ('point attribute', tuple(v.co), v[weight])
        points.add((co, co[0] + 64 * co[1]))
    edges = {tuple(sorted(positions[v] for v in e.verts)) for e in bm.edges}
    faces = []
    for f in bm.faces:
        loops = [(loop[corner], positions[loop.vert]) for loop in f.loops]
        assert len(loops) == 4 and f.normal.z > .999
        first = loops.index(min(loops))
        faces.append(tuple(loops[first:] + loops[:first]))
    if destination is None:
        assert len(points) == len(bm.verts) and len(edges) == len(bm.edges)
    else:
        assert len(points) == len(bm.verts) - _ROWS - 1 and len(edges) == len(bm.edges) - _ROWS
    geometry = (tuple(map(tuple, obj.matrix_world)), points, edges, sorted(faces))
    flags = (sorted((positions[v], v.select, v.hide) for v in bm.verts),
             sorted((tuple(sorted(positions[v] for v in e.verts)), e.select, e.hide) for e in bm.edges),
             sorted((min(l[corner] for l in f.loops), f.select, f.hide) for f in bm.faces))
    return geometry, flags


def _settings(ctx):
    tool = ctx.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
    assert tool.idname == _TOOL
    return tool.operator_properties('mesh.axismeld_target_weld')


def _drag(api, stage):
    ctx = bpy.context
    with api['view']():
        obj, region, rv = ctx.edit_object, ctx.region, ctx.region_data
        assert bpy.ops.mesh.axismeld_target_weld.poll()
        assert _settings(ctx).merge_to_center == (stage == 'center')

        def project(x):
            xy = location_3d_to_region_2d(region, rv, obj.matrix_world @ Vector((x, .25, 0)))
            assert xy and 0 < xy.x < region.width and 0 < xy.y < region.height
            return region.x + round(xy.x), region.y + round(xy.y)

        start, middle, end = map(project, (-.5, 0, .5))
        assert end[0] - start[0] > 32
    for key, value, point in (('MOUSEMOVE', 'NOTHING', start), ('LEFTMOUSE', 'PRESS', start),
                              ('MOUSEMOVE', 'NOTHING', middle), ('MOUSEMOVE', 'NOTHING', end)):
        api['put'](key, value, point)
        yield from api['wait'](3)
    owners = [op.bl_idname for op in api['win'].modal_operators]
    api['log']('RC_WELD_DRAG', stage, start, end, owners)
    assert owners.count(_MODAL) == 1, owners
    api['put']('LEFTMOUSE', 'RELEASE', end)
    yield from api['wait'](7)
    assert not any(op.bl_idname == _MODAL for op in api['win'].modal_operators)


def _weld_chain_guard(api):
    ctx = bpy.context
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_') and not bpy.data.filepath
    start = os.environ.get('AXM_WELD_FROM', 'hidden')
    assert start in {'hidden', 'target', 'center'}
    with api['view']():
        assert ctx.mode == 'OBJECT'
        selected = [obj.name for obj in ctx.selected_objects]
        active = ctx.active_object.name if ctx.active_object else None
        mode = tuple(ctx.tool_settings.mesh_select_mode)
        view, rv = ctx.space_data, ctx.region_data
        saved = (view.shading.type, view.shading.show_xray, rv.view_rotation.copy(),
                 rv.view_location.copy(), rv.view_distance, rv.view_perspective)
        old = ctx.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
        old_tool = old.idname if old else 'builtin.select_box'
        name = _grid(ctx)
        view.shading.type, view.shading.show_xray = 'SOLID', False
        rv.view_rotation, rv.view_location = (1, 0, 0, 0), ctx.edit_object.location
        rv.view_distance, rv.view_perspective = 8, 'ORTHO'
        rv.update()
        ctx.area.tag_redraw()
        command = 'tool.mesh_target_weld'
        available, reason = adapter.available(ctx, command)
        assert available, reason
        assert adapter.run(ctx, command) == {'FINISHED'}
    yield from api['wait'](10)
    with api['view']():
        saved_center = _settings(ctx).merge_to_center
        _settings(ctx).merge_to_center = False
        clean = _state(ctx, name)
        api['log']('RC_WELD_START', start, _ROWS, len(clean[0][1]), len(clean[0][3]))
    try:
        if start == 'hidden':
            with api['view']():
                mesh = ctx.edit_object.data
                bm = bmesh.from_edit_mesh(mesh)
                # The target under the pointer is visible. Obstruct only the
                # continuation, six edges beyond the hit, on the other strip.
                block, = [e for e in bm.edges if all(v.co.x == .5 for v in e.verts)
                          and min(v.co.y for v in e.verts) == 3]
                block.hide_set(True)
                bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
                assert block.hide and sum(e.select for e in bm.edges) == _ROWS
                hidden = _state(ctx, name)
                index = ctx.window_manager.undo_stack.active_index
            yield from api['wait'](5)
            yield from _drag(api, 'hidden')
            with api['view']():
                assert _state(ctx, name) == hidden, 'Partial weld on a hidden chain'
                assert ctx.window_manager.undo_stack.active_index == index, 'Rejected weld pushed Undo'
                assert bpy.ops.mesh.reveal('EXEC_DEFAULT', False, select=False) == {'FINISHED'}
                assert _state(ctx, name) == clean, 'Reveal changed the chain selection or geometry'
            api['log']('RC_WELD_OK', 'hidden')
        with api['view']():
            assert bpy.ops.ed.undo_push(message='RC weld visible chain') == {'FINISHED'}
            baseline = ctx.window_manager.undo_stack.active_index
        for stage in (('center',) if start == 'center' else ('target', 'center')):
            with api['view']():
                _settings(ctx).merge_to_center = stage == 'center'
                expected = _state(ctx, name, 0.0 if stage == 'center' else .5)[0]
            yield from api['wait'](5)
            yield from _drag(api, stage)
            with api['view']():
                result = _state(ctx, name)
                for label, actual, wanted in zip(('matrix', 'points', 'edges', 'corners'), result[0], expected):
                    assert actual == wanted, (stage, label, len(actual), len(wanted))
                assert ctx.window_manager.undo_stack.active_index == baseline + 1, stage
            for action in (('undo', 'redo', 'undo') if stage == 'target' else ('undo',)):
                with api['view']():
                    assert getattr(bpy.ops.ed, action)() == {'FINISHED'}
                yield from api['wait'](6)
                with api['view']():
                    assert _state(ctx, name) == (clean if action == 'undo' else result), (stage, action)
                    assert ctx.window_manager.undo_stack.active_index == baseline + (action == 'redo')
                api['log']('RC_WELD_HISTORY', stage, action)
            api['log']('RC_WELD_OK', stage, len(result[0][1]), len(result[0][2]), len(result[0][3]))
        api['log']('RC_WELD_FULL_PASS' if start == 'hidden' else 'RC_WELD_RESUME_PASS', start)
    finally:
        with api['view']():
            if ctx.mode == 'EDIT_MESH' and ctx.edit_object.name == name:
                _settings(ctx).merge_to_center = saved_center
                bpy.ops.wm.tool_set_by_id(name=old_tool)
                bpy.ops.object.mode_set(mode='OBJECT')
            obj = bpy.data.objects[name]
            mesh = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            if not mesh.users:
                bpy.data.meshes.remove(mesh)
            for key in selected:
                ctx.view_layer.objects[key].select_set(True)
            ctx.view_layer.objects.active = ctx.view_layer.objects[active] if active else None
            ctx.tool_settings.mesh_select_mode = mode
            view, rv = ctx.space_data, ctx.region_data
            (view.shading.type, view.shading.show_xray, rv.view_rotation,
             rv.view_location, rv.view_distance, rv.view_perspective) = saved
            ctx.view_layer.update()


def cases():
    return [('weld_chain_guard', _weld_chain_guard)]
