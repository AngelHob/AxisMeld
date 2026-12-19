# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Observe real solid and overlay drawing with unmodified source normals and selection."""

from contextlib import contextmanager
import json

import bpy
import bmesh
from mathutils import Quaternion

from axismeld import viewport_actions


@contextmanager
def _framed(api):
    ctx = bpy.context
    with api['view']():
        assert ctx.mode == 'OBJECT'
        view, rv = ctx.space_data, ctx.region_data
        previous = (rv.view_rotation.copy(), rv.view_location.copy(), rv.view_distance,
                    rv.view_perspective, view.overlay.show_overlays, view.show_gizmo)
        hidden = [obj for obj in ctx.visible_objects]
        for obj in hidden:
            obj.hide_set(True)
        view.shading.type = 'SOLID'
        view.shading.light = 'STUDIO'
        view.show_gizmo = False
        rv.view_perspective = 'ORTHO'
        rv.view_location = (0, 0, 0)
        rv.view_rotation = Quaternion((1, 0, 0, 0))
        rv.view_distance = 5
        rv.update()
    try:
        yield view
    finally:
        with api['view']():
            if ctx.mode == 'EDIT_MESH':
                bpy.ops.object.mode_set(mode='OBJECT')
            for obj in hidden:
                obj.hide_set(False)
            (rv.view_rotation, rv.view_location, rv.view_distance, rv.view_perspective,
             view.overlay.show_overlays, view.show_gizmo) = previous
            rv.update()


def _capture(api, tag):
    yield from api['wait'](12)
    api['grab'](tag)
    x, y = api['mid']()
    file = api['root'] / 'viewport_center.json'
    file.write_text(json.dumps([x, api['win'].height - 1 - y]), encoding='utf8')


def _flat(api):
    ctx = bpy.context
    with _framed(api) as view:
        with api['view']():
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.25)
            obj = ctx.active_object
            bpy.ops.object.shade_smooth()
            assert all(p.use_smooth for p in obj.data.polygons)
            view.overlay.show_overlays = False
            assert not view.axismeld_flat_triangles
        yield from _capture(api, 'smooth-base')
        assert api['dispatch']('view.flat_shade_all') == {'FINISHED'}
        with api['view']():
            assert viewport_actions.command_state(ctx, 'view.flat_shade_all') == ('radio', True)
            assert all(p.use_smooth for p in obj.data.polygons) and view.shading.type == 'SOLID'
        yield from _capture(api, 'flat-triangles')
        yield from api['tap']('FIVE')
        assert not view.axismeld_flat_triangles and all(p.use_smooth for p in obj.data.polygons)
        yield from _capture(api, 'smooth-restored')


def _components(api):
    ctx = bpy.context
    with _framed(api) as view:
        with api['view']():
            mesh = bpy.data.meshes.new('R3 rear selection')
            vertices = [(x * size, y * size, z) for z, size in ((1, 1.35), (0, .65))
                        for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            mesh.from_pydata(vertices, [], [(0, 1, 2, 3), (4, 5, 6, 7)])
            mesh.update()
            obj = bpy.data.objects.new(mesh.name, mesh)
            ctx.collection.objects.link(obj)
            ctx.view_layer.update()
            ctx.view_layer.objects.active = obj
            obj.select_set(True)
            bpy.ops.object.mode_set(mode='EDIT')
            view.overlay.show_overlays = True
            view.overlay.show_faces = True
            assert not view.shading.show_xray and not view.axismeld_xray_components
        for mode in ('FACE', 'EDGE', 'VERT'):
            with api['view']():
                bpy.ops.mesh.select_mode(type=mode)
                bpy.ops.mesh.select_all(action='DESELECT')
                bm = bmesh.from_edit_mesh(mesh)
                elements = {'FACE': bm.faces, 'EDGE': bm.edges, 'VERT': bm.verts}[mode]
                rear = [e for e in elements if (e.co.z == 0 if mode == 'VERT' else
                                                 all(v.co.z == 0 for v in e.verts))]
                assert rear
                for element in rear:
                    element.select_set(True)
                bm.select_flush_mode()
                bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
                before = tuple(e.select for e in elements)
            for state in (False, True):
                if state:
                    assert api['dispatch']('view.x_ray_active_components') == {'FINISHED'}
                assert view.axismeld_xray_components == state and not view.shading.show_xray
                yield from _capture(api, mode + ('-selected' if state else '-off'))
            assert api['dispatch']('view.x_ray_active_components') == {'FINISHED'}
            assert before == tuple(e.select for e in elements) and not view.axismeld_xray_components
        with api['view']():
            bpy.ops.object.mode_set(mode='OBJECT')


def _asset(api):
    c = bpy.context
    with api['view']():
        bpy.ops.mesh.primitive_cube_add()
        obj = c.active_object
        obj.name = 'R3 test object'
        obj.asset_mark()
        v = c.space_data
        original = v.axismeld_hud_readouts
        assert not original & 256 and obj.asset_data
    assert api['dispatch']('display.hud_current_asset') == {'FINISHED'}
    yield from _capture(api, 'active-asset')
    assert v.axismeld_hud_readouts == original | 256
    assert api['dispatch']('display.hud_current_asset') == {'FINISHED'}
    assert v.axismeld_hud_readouts == original and obj.asset_data


def cases():
    return [('flat', _flat), ('components', _components), ('asset', _asset)]
