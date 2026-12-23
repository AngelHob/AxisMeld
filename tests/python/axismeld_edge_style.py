# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Background, factory startup. Exercise display scope and real mesh classification."""
import bmesh
import bpy

from axismeld import polygon_display as guides

ctx = bpy.context
assert bpy.app.background and bpy.app.factory_startup and not bpy.data.filepath
area = next(a for a in ctx.screen.areas if a.type == 'VIEW_3D')
region = next(r for r in area.regions if r.type == 'WINDOW')


def scope():
    view = guides._View()
    toggle = 'soft_hard_edges'
    view.change('border_edges', (43,))
    assert guides._edge_settings(view) == (0,)
    view.change(toggle, (47,))
    assert guides._edge_settings(view) == (0, 47)
    view.change(toggle, (), True)
    assert guides._edge_settings(view) == (1,)
    view.change(toggle, (43,))
    assert guides._edge_settings(view) == (1, 43)
    view.change('hard_edges', (47,), True)
    assert guides._edge_settings(view) == (1, 43)
    view.change(None, ())
    assert guides._edge_settings(view) == (0,)


def geometry():
    if ctx.active_object is None:
        assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
    obj = ctx.active_object
    mesh = obj.data
    assert len(mesh.edges) == 12
    mesh.edges[0].use_edge_sharp = True
    mesh.edges[1].hide = True
    before = [(e.use_edge_sharp, e.select, e.hide) for e in mesh.edges]
    labels = {'soft_hard_edges'}
    parts = guides.geometry.object_guides(mesh, labels, 0, None)
    assert {name: len(indices) for name, _, indices in parts} == {'hard_edges': 1, 'soft_edges': 10}
    assert before == [(e.use_edge_sharp, e.select, e.hide) for e in mesh.edges]
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(mesh)
    before = [(e.smooth, e.select, e.hide) for e in bm.edges]
    parts = guides.geometry.edit_guides(mesh, labels)
    assert {name: len(points) // 2 for name, points, _ in parts} == {'hard_edges': 1, 'soft_edges': 10}
    assert before == [(e.smooth, e.select, e.hide) for e in bm.edges]
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}


def toggle_and_restore():
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    ctx.workspace['axismeld_maya_layout'] = 1
    overlay = ctx.space_data.overlay
    old = overlay.show_edge_sharp, overlay.show_wireframes
    obj = ctx.active_object
    guides.toggle_object_edges(ctx, obj)
    assert guides.state(ctx, 'display.soft_hard_edges') == ('checkbox', True)
    assert guides.state(ctx, 'display.sharp_edges') == ('checkbox', True)
    guides._forget_geometry(None)
    guides._restore_layers(None)
    assert guides.state(ctx, 'display.soft_hard_edges') == ('checkbox', True)
    guides.toggle_object_edges(ctx, obj)
    assert guides.state(ctx, 'display.soft_hard_edges') == ('checkbox', False)
    assert (overlay.show_edge_sharp, overlay.show_wireframes) == old
    guides._reset(None)


with ctx.temp_override(area=area, region=region):
    scope()
    geometry()
    toggle_and_restore()
print('AXISMELD_EDGE_STYLE_PASS', hasattr(area.spaces.active, 'axismeld_edge_style'))
