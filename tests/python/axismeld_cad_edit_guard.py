# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the standalone guard on real RNA in an isolated factory background process."""
import os
from pathlib import Path
import runpy
from types import SimpleNamespace

import bpy

ctx = bpy.context
assert bpy.app.background and bpy.app.factory_startup and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(Path(os.environ['AXISMELD_TEST_ROOT']).resolve())
guard_path = Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld/cad_edit_guard.py'
reason = runpy.run_path(str(guard_path))['reason']
area = next(a for a in ctx.screen.areas if a.type == 'VIEW_3D')
region = next(r for r in area.regions if r.type == 'WINDOW')
commands = ('cad_join_curves', 'cad_unjoin_curves', 'cad_rebuild_curve', 'cad_smooth_curve',
            'cad_split_curves', 'cad_extend_curve', 'cad_join')


def check(allowed):
    cache = {}
    for key in commands:
        result = reason(ctx, key, cache)
        assert bool(result) != allowed, (key, result, ctx.mode)
        assert result == reason(ctx, key)


with ctx.temp_override(area=area, region=region):
    assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
    cube = ctx.active_object
    bpy.ops.object.select_all(action='DESELECT')
    assert not reason(ctx, 'cad_draw_curve')
    assert bpy.ops.curve.primitive_nurbs_curve_add() == {'FINISHED'}
    a = ctx.active_object
    assert bpy.ops.curve.primitive_bezier_curve_add() == {'FINISHED'}
    b = ctx.active_object
    a.select_set(True)
    ctx.view_layer.update()
    assert len(ctx.selected_objects) == 2
    check(True)
    coll = bpy.data.collections.new('Local second collection')
    ctx.scene.collection.children.link(coll)
    coll.objects.link(a)
    ctx.view_layer.update()
    check(True)
    empty = bpy.data.objects.new('Empty curve', bpy.data.curves.new('Empty curve', 'CURVE'))
    ctx.collection.objects.link(empty)
    ctx.view_layer.update()
    empty.select_set(True)
    for key in commands:
        assert bool(reason(ctx, key)) == (key in {'cad_join', 'cad_join_curves'}), key
    empty.select_set(False)
    a.data.use_fake_user = True
    check(True)
    a.data.use_fake_user = False
    other = bpy.data.scenes.new('Other Scene')
    other.collection.objects.link(a)
    check(False)
    other.collection.objects.unlink(a)
    check(True)
    shared = bpy.data.objects.new('Another user', a.data)
    ctx.collection.objects.link(shared)
    ctx.view_layer.update()
    check(False)
    for key in ('cad_draw_curve', 'cad_draw_line', 'cad_draw_arc', 'cad_draw_ellipse',
                'cad_offset_curve', 'cad_trim_curves', 'cad_fillet_curves', 'cad_loft'):
        assert not reason(ctx, key), key
    cube['nproto_brep'] = 'selection dispatch marker'
    cube.select_set(True)
    assert not reason(ctx, 'cad_join') and reason(ctx, 'cad_join_curves')
    linked_mesh = cube.copy()
    ctx.collection.objects.link(linked_mesh)
    ctx.view_layer.update()
    linked_mesh.select_set(False)
    assert reason(ctx, 'cad_join')
    linked_mesh.data = linked_mesh.data.copy()
    assert not reason(ctx, 'cad_join')
    other.collection.objects.link(cube)
    assert reason(ctx, 'cad_join')
    other.collection.objects.unlink(cube)
    assert not reason(ctx, 'cad_join')
    cube.select_set(False)
    del cube['nproto_brep']
    shared.data = a.data.copy()
    check(True)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert bpy.ops.curve.select_all(action='DESELECT') == {'FINISHED'}
    assert len(ctx.objects_in_mode) == 2
    check(True)
    for p in (a.data.splines[0].points[0], b.data.splines[0].bezier_points[0]):
        p.hide = True
        check(False)
        p.hide = False
        check(True)
    b.data.splines[0].hide = True
    check(False)
    b.data.splines[0].hide = False
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    check(True)
    b.shape_key_add(name='Basis')
    check(False)
    assert len(b.data.shape_keys.key_blocks) == 1
    bpy.ops.object.select_all(action='DESELECT')
    path = str(Path(bpy.app.tempdir) / 'curve-library.blend')
    bpy.data.libraries.write(path, {shared})
    with bpy.data.libraries.load(path, link=True) as (_, library):
        library.objects = [shared.name]
    linked = library.objects[0]
    ctx.collection.objects.link(linked)
    ctx.view_layer.update()
    linked.select_set(True)
    assert list(ctx.selected_objects) == [linked]
    check(False)
    # Vary the UI language without touching user preferences.
    for lang, expected in (('en_US', 'library'), ('zh_HANS', '本地')):
        view = SimpleNamespace(language=lang, use_translate_interface=True)
        override = SimpleNamespace(mode='OBJECT', selected_objects=[linked], scene=ctx.scene,
                                   space_data=ctx.space_data, preferences=SimpleNamespace(view=view))
        assert expected in reason(override, 'cad_smooth_curve')
    # Only the edit buffer receives this command, even if selection differs.
    override.mode = 'EDIT_CURVE'
    override.objects_in_mode = [a]
    override.view_layer = ctx.view_layer
    override.blend_data = ctx.blend_data
    assert not reason(override, 'cad_smooth_curve')
    a.hide_set(True)
    assert reason(override, 'cad_smooth_curve')
    a.hide_set(False)
    assert not reason(override, 'cad_smooth_curve')
    override.objects_in_mode, override.selected_objects = [linked], [a]
    assert reason(override, 'cad_smooth_curve')
    print('AXISMELD_CAD_EDIT_GUARD_PASS')
