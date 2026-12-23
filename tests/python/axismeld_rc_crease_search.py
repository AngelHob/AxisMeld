# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 private desktop: native crease-set search across the invoke/execute boundary."""

import sys

import bmesh
import bpy
from axismeld import component_sets, crease_sets, popup_choices


def _activate(obj):
    ctx = bpy.context
    assert ctx.mode == 'OBJECT'
    for other in ctx.selected_objects:
        other.select_set(False)
    obj.select_set(True)
    ctx.view_layer.objects.active = obj
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    if tuple(ctx.tool_settings.mesh_select_mode) != (False, True, False):
        assert bpy.ops.mesh.select_mode(type='EDGE') == {'FINISHED'}
    assert bpy.ops.wm.tool_set_by_id(name='builtin.axismeld_crease') == {'FINISHED'}
    assert bpy.ops.mesh.axismeld_crease_quick_set.poll()


def _edge(x):
    mesh = bpy.context.edit_object.data
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(mesh)
    edge, = [e for e in bm.edges if all(v.co.x == x for v in e.verts)]
    edge.select_set(True)
    bm.select_history.add(edge)
    bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)


def _selected(obj):
    if obj.mode == 'EDIT':
        bm = bmesh.from_edit_mesh(obj.data)
        return [sorted(v.co.x for v in e.verts) for e in bm.edges if e.select]
    mesh = obj.data
    return [sorted(mesh.vertices[i].co.x for i in e.vertices) for e in mesh.edges if e.select]


def _search(api, stale):
    ctx = bpy.context
    wait, put = api['wait'], api['put']
    op = bpy.ops.mesh.axismeld_crease_quick_set
    owned = []
    with api['view']():
        assert ctx.mode == 'OBJECT'
        selected, active = list(ctx.selected_objects), ctx.active_object
        mode = tuple(ctx.tool_settings.mesh_select_mode)
        tool = ctx.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
        previous_tool = tool.idname if tool else 'builtin.select_box'
    try:
        with api['view']():
            assert bpy.ops.mesh.primitive_plane_add(size=2) == {'FINISHED'}
            original = ctx.active_object
            owned.append(original)
            _activate(original)
            _edge(-1)
            assert op('INVOKE_DEFAULT', False, action='CREATE') == {'FINISHED'}
            row, = component_sets.rows(ctx)
            assert row[2] == 'EDGE'
            _edge(1)
            if stale:
                # Preserve the exact directory, token and edge data. A mistaken
                # lookup against the new object could otherwise fail by accident.
                assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
                peer = original.copy()
                peer.data = original.data.copy()
                ctx.collection.objects.link(peer)
                owned.append(peer)
                peer.location.x += 4
                ctx.view_layer.update()
                _activate(original)
            assert _selected(original) == [[1, 1]]
            source = component_sets.signature(ctx)
            directory = getattr(original, component_sets.DIRECTORY)
        put('MOUSEMOVE', 'NOTHING')
        yield from wait(6)
        with api['view']():
            assert op('INVOKE_DEFAULT', False, action='RECALL') == {'INTERFACE'}
        yield from wait(8)
        api['grab']('crease-search-stale' if stale else 'crease-search')
        if stale:
            with api['view']():
                assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
                _activate(peer)
                assert component_sets.signature(ctx) != source and component_sets.rows(ctx) == [row]
                assert getattr(peer, component_sets.DIRECTORY) == directory
                assert _selected(peer) == [[1, 1]]
            yield from wait(4)

        # Observe the native callback without replacing it. A dismissed popup
        # or a failed poll must not count as rejection of a stale request.
        returned, choices = [], []
        code = crease_sets.MESH_OT_axismeld_crease_quick_set.execute.__code__
        take = popup_choices.take_search.__code__

        def watch(frame, event, value):
            if event == 'return' and frame.f_code is code:
                returned.append(value)
            elif event == 'return' and frame.f_code is take:
                choices.append(value)

        previous = sys.getprofile()
        sys.setprofile(watch)
        try:
            put('RET')
            yield from wait(3)
            put('RET', 'RELEASE')
            yield from wait(8)
        finally:
            sys.setprofile(previous)
        api['log']('RC_CREASE_SEARCH', row[1], 'changed owner' if stale else 'same owner',
                   'resolved', [bool(v) for v in choices], returned)
        request, = choices
        assert request and request[1] == row[0] and request[0][1:] == (source, directory)
        assert returned == [{'CANCELLED'} if stale else {'FINISHED'}], returned
        with api['view']():
            assert ctx.edit_object == (peer if stale else original)
            assert tuple(ctx.tool_settings.mesh_select_mode) == (False, True, False)
            assert all(getattr(obj, component_sets.DIRECTORY) == directory for obj in owned)
            assert _selected(original) == ([[1, 1]] if stale else [[-1, -1]])
            if stale:
                assert _selected(peer) == [[1, 1]]
    finally:
        with api['view']():
            if ctx.mode == 'EDIT_MESH':
                bpy.ops.wm.tool_set_by_id(name=previous_tool)
                bpy.ops.object.mode_set(mode='OBJECT')
            for obj in owned:
                mesh = obj.data
                bpy.data.objects.remove(obj, do_unlink=True)
                if not mesh.users:
                    bpy.data.meshes.remove(mesh)
            for obj in selected:
                obj.select_set(True)
            ctx.view_layer.objects.active = active
            ctx.tool_settings.mesh_select_mode = mode
            ctx.view_layer.update()


def cases():
    return [('crease_search', lambda api: _search(api, False)),
            ('crease_search_stale', lambda api: _search(api, True))]
