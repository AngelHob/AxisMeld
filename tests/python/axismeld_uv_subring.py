# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Background verification of the real UV marking operator, without a draw or GPU pick."""
import bpy
import bmesh
from axismeld.context_hotbox import UV_ROWS
from axismeld.uv_editor.buttons import active_mask

context = bpy.context
area = next(a for a in context.window.screen.areas if a.type == 'VIEW_3D')
region = next(r for r in area.regions if r.type == 'WINDOW')
with context.temp_override(window=context.window, area=area, region=region):
    submit = bpy.ops.uv.axismeld_uv_marking_selection
    cube = context.active_object
    settings = context.tool_settings
    assert cube.type == 'MESH' and cube.data.uv_layers.active
    before = (len(cube.data.vertices), len(cube.data.edges), len(cube.data.polygons))
    assert submit(row='unknown') == {'CANCELLED'}
    assert context.mode == 'OBJECT'
    for row, key in UV_ROWS.items():
        if key in {'to_uv', 'uv_perimeter', 'shell'}:
            assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
        assert submit('EXEC_DEFAULT', row=row) == {'FINISHED'}, key
        assert context.mode == 'EDIT_MESH'
        if key in {'uv', 'island'}:
            assert active_mask(settings) == key
            assert settings.use_uv_select_sync
        else:
            mesh = bmesh.from_edit_mesh(cube.data)
            assert any(v.select for v in mesh.verts), key
        print('PASS', key)
    bpy.ops.object.mode_set(mode='OBJECT')
    assert before == (len(cube.data.vertices), len(cube.data.edges), len(cube.data.polygons))
    bpy.ops.mesh.primitive_plane_add(calc_uvs=False)
    assert not context.active_object.data.uv_layers.active
    for row in UV_ROWS:
        assert submit(row=row) == {'CANCELLED'}
    assert context.mode == 'OBJECT'
    print('PASS topology and no-UV refusal')
