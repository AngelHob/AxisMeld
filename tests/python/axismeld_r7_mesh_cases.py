# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 private window case for the Shift-RMB edge ring and Edit Mesh option cell."""
import bmesh
import bpy

from axismeld import context_modeling_hotbox, maya_options, modeling_adapter


_BODY = 'mesh.merge_border_edges'
_KEY = _BODY + '.options'


def _state():
    bm = bmesh.from_edit_mesh(bpy.context.edit_object.data)
    return (len(bm.verts), len(bm.edges), len(bm.faces),
            sorted((tuple(v.co), v.select, v.hide) for v in bm.verts),
            sorted(tuple(sorted(tuple(v.co) for v in edge.verts)) for edge in bm.edges if edge.select))


def _border(api):
    def node(identifier, kind, label, **properties):
        return dict(id=identifier, kind=kind, label=label, **properties)

    ring = context_modeling_hotbox.modeling_menus(node)[1]
    merge = next(c for c in ring['children'] if c['id'].endswith('.merge'))
    border = next(c for c in merge['children'] if c['direction'] == 'NE')
    assert border['command'] == _BODY and border['children'][0]['command'] == _KEY
    assert maya_options.extension_options(set())[_BODY].id == _KEY
    with api['view']():
        ctx = bpy.context
        bpy.ops.object.select_all(action='DESELECT')
        mesh = bpy.data.meshes.new('R7 Unequal Gaps')
        mesh.from_pydata([(-2, -1, 0), (0, -1, 0), (0, 1, 0), (-2, 1, 0),
                          (0.25, -1, 0), (2, -1, 0), (2, 1, 0), (0.5, 1, 0)],
                         [], [(0, 1, 2, 3), (4, 5, 6, 7)])
        mesh.update()
        obj = bpy.data.objects.new(mesh.name, mesh)
        ctx.collection.objects.link(obj)
        obj.scale.x = 2
        ctx.view_layer.update()
        ctx.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='EDGE')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(mesh)
        for edge in bm.edges:
            if all(0 <= v.co.x <= 0.5 for v in edge.verts):
                edge.select_set(True)
        bmesh.update_edit_mesh(mesh)
        ctx.space_data.shading.type = 'SOLID'
        ctx.space_data.shading.show_xray = False
        assert len(_state()[-1]) == 2
    for mode in ('world', 'stale', 'local'):
        yield from api['wait'](5)
        with api['view']():
            if mode == 'local':
                assert bpy.ops.ed.undo_push(message='R7 borders') == {'FINISHED'}
            before = _state()
            ok, reason = modeling_adapter.available(ctx, _KEY)
            assert ok, reason
            call = modeling_adapter.resolve(ctx, _KEY)
            assert call.invoke and call.undo and dict(call.kwargs)['body'] == _BODY
            status = modeling_adapter.operation(call)('INVOKE_DEFAULT', True, **dict(call.kwargs),
                                                      border_limit=0.625, world_space=mode == 'world')
            assert status == {'RUNNING_MODAL'} and _state() == before
            if mode == 'stale':
                # Keep the maximum gap and selection unchanged. Moving the nearer end still invalidates.
                next(v for v in bm.verts if v.co.x == 0.25).co.x = 0.375
                bmesh.update_edit_mesh(mesh, destructive=False)
                before = _state()
        yield from api['wait'](5)
        yield from api['tap']('RET', count=7)
        with api['view']():
            if mode != 'local':
                assert _state() == before, mode
                continue
            assert _state()[:3] == (6, 7, 2)
            seam, = [edge for edge in bmesh.from_edit_mesh(mesh).edges if edge.is_manifold]
            assert sorted(tuple(v.co) for v in seam.verts) == [(0.1875, -1, 0), (0.25, 1, 0)]
            assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from api['wait'](5)
        with api['view']():
            assert _state() == before
            bpy.ops.object.mode_set(mode='OBJECT')


def cases():
    return [('border_limit', _border)]
