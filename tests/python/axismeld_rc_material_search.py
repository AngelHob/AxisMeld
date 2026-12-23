# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3. Confirm a face material search and observe the actual sidebar draw."""

import sys

import bmesh
import bpy
from axismeld import face_material_assign
from bl_ui import space_axismeld_dock as dock


def _search(api):
    ctx = bpy.context
    put, wait = api['put'], api['wait']
    area, _ = api['loc']()
    side = next(r for r in area.regions if r.type == 'UI')
    space = area.spaces.active
    with api['view']():
        assert ctx.mode == 'OBJECT'
        active, selected = ctx.active_object, tuple(ctx.selected_objects)
        mode = tuple(ctx.tool_settings.mesh_select_mode)
        sidebar = space.show_region_ui, side.active_panel_category
        key = dock._attribute_view(ctx)
        previous_tab = dock._attribute_tabs.get(key)
    mesh = bpy.data.meshes.new('RC Search Faces')
    obj = bpy.data.objects.new('RC Search Faces', mesh)
    materials = []
    assignments = (0, 1, 2, 0)
    execute = face_material_assign.MESH_OT_axismeld_face_material_attributes.execute.__code__
    draw = dock._material_properties.__code__

    def inspect(expected):
        assert ctx.edit_object == obj and obj.active_material_index == 0
        assert tuple(mesh.materials) == tuple(materials)
        faces = bmesh.from_edit_mesh(mesh).faces
        assert tuple(f.material_index for f in faces) == assignments
        assert tuple(f.select for f in faces) == expected
        assert {f.material_index for f in faces if f.select} == {0, 1, 2}

    def confirm(query, stale):
        put('MOUSEMOVE', 'NOTHING')
        yield from wait(4)
        with api['view']():
            inspect((True,) * 4)
            result = bpy.ops.mesh.axismeld_face_material_attributes('INVOKE_DEFAULT', False)
            assert result == {'INTERFACE'}, result
        yield from wait(10)
        for char in query:
            put(char.upper(), unicode=char)
            put(char.upper(), 'RELEASE')
            yield from wait(1)
        yield from wait(7)
        api['grab']('face-search-' + query)
        if stale:
            # Keep every material in the result. Only the selected faces changed.
            with api['view']():
                bm = bmesh.from_edit_mesh(mesh)
                bm.faces.ensure_lookup_table()
                bm.faces[3].select_set(False)
                bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
                inspect((True, True, True, False))
        returns, draws = [], []

        def observe(frame, event, value):
            if event == 'return' and frame.f_code is execute:
                returns.append(value)
            elif event == 'call' and frame.f_code is draw:
                fields = frame.f_locals
                context = fields['context']
                if context.area == area and context.region == side:
                    draws.append((fields['material'].session_uid, fields['pinned']))

        # Use only the real popup's keyboard path. The observer never calls the
        # operator, assigns a choice, or substitutes a sidebar draw function.
        previous = sys.getprofile()
        try:
            sys.setprofile(observe)
            put('RET')
            put('RET', 'RELEASE')
            yield from wait(12)
            draws.clear()
            area.tag_redraw()
            yield from wait(8)
        finally:
            sys.setprofile(previous)
        api['grab']('face-result-' + query)
        api['log']('RC_FACE_MATERIAL', query, returns, draws, side.active_panel_category)
        assert returns == [{'CANCELLED'} if stale else {'FINISHED'}], returns
        assert space.show_region_ui and side.width > 100 and side.active_panel_category == 'Attribute Editor'
        target = materials[2].session_uid
        assert draws and set(draws) == {(target, True)}, draws
        with api['view']():
            inspect((True, True, True, not stale))
            assert dock._attribute_tabs[key] == (
                obj.session_uid, 'EDIT_MESH', 'MATERIAL', (mesh.session_uid, 2, target))

    try:
        with api['view']():
            # Disjoint quads let one face change without affecting any neighbor.
            mesh.from_pydata([(i * 2 + x, y, 0) for i in range(4)
                              for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))],
                             [], [tuple(range(i, i + 4)) for i in range(0, 16, 4)])
            for name, color in (('Amber', (1, .4, 0, 1)), ('Jade', (0, .8, .3, 1)), ('Cobalt', (0, .1, 1, 1))):
                mat = bpy.data.materials.new('RC ' + name)
                materials.append(mat)
                mat.diffuse_color = color
                mesh.materials.append(mat)
            for face, index in zip(mesh.polygons, assignments):
                face.material_index = index
            mesh.update()
            ctx.scene.collection.objects.link(obj)
            for other in selected:
                other.select_set(False)
            obj.select_set(True)
            ctx.view_layer.objects.active = obj
            obj.active_material_index = 0
            ctx.view_layer.update()
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
            assert bpy.ops.mesh.select_mode(type='FACE') == {'FINISHED'}
            assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
            space.show_region_ui = True
        yield from wait(10)
        side.active_panel_category = 'Channel Box'
        yield from wait(8)
        assert side.active_panel_category == 'Channel Box'
        yield from confirm('cobalt', False)
        yield from confirm('jade', True)
    finally:
        with api['view']():
            if ctx.edit_object == obj:
                bpy.ops.object.mode_set(mode='OBJECT')
            ctx.tool_settings.mesh_select_mode = mode
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(mesh)
            for mat in materials:
                bpy.data.materials.remove(mat, do_unlink=False)
            for other in selected:
                other.select_set(True)
            ctx.view_layer.objects.active = active
            if previous_tab is None:
                dock._attribute_tabs.pop(key, None)
            else:
                dock._attribute_tabs[key] = previous_tab
            if sidebar[1]:
                side.active_panel_category = sidebar[1]
            space.show_region_ui = sidebar[0]
        yield from wait(6)


def cases():
    return [('face_material_search', _search)]
