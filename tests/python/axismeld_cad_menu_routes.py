# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Packaged CAD menu routes. Run in an isolated factory background process."""
import os
from pathlib import Path
import sys

import bpy

from axismeld import cad_catalog as catalog, cad_commands as commands, cad_runtime

ctx = bpy.context
assert bpy.app.background and bpy.app.factory_startup and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(Path(os.environ['AXISMELD_TEST_ROOT']).resolve())
area = next(a for a in ctx.screen.areas if a.type == 'VIEW_3D')
region = next(r for r in area.regions if r.type == 'WINDOW')


def check_catalog():
    icons = bpy.types.UILayout.bl_rna.functions['operator'].parameters['icon'].enum_items.keys()
    keys = [key for sections in catalog.SECTIONS.values() for _, _, group in sections for key in group]
    assert len(keys) == len(set(keys)) and set(keys) == catalog.ITEMS.keys()
    assert catalog.PARAMETERS.keys() <= catalog.ITEMS.keys()
    for key, (_, _, icon, command) in catalog.ITEMS.items():
        assert icon in icons, (key, icon)
        namespace, name = command.split('.')
        assert namespace == 'nproto'
        op = getattr(bpy.ops.nproto, name)
        rna = op.get_rna_type()
        assert hasattr(bpy.types, op.idname()), (key, op.idname())
        assert rna.name and rna.identifier == op.idname(), (key, rna.identifier)
        for prop, value in catalog.PARAMETERS.get(key, {}).items():
            field = rna.properties[prop]
            assert not field.is_readonly, (key, prop)
            if field.type == 'ENUM':
                assert value in field.enum_items.keys(), (key, prop, value, field.enum_items.keys())
            else:
                assert field.type == 'BOOLEAN' and type(value) is bool, (key, prop, value)
    for mode in ('UNION', 'DIFFERENCE', 'INTERSECTION'):
        key = 'cad_boolean_' + mode.lower()
        assert catalog.ITEMS[key][3] == 'nproto.boolean'
        assert catalog.PARAMETERS[key] == {'operation': mode, 'keep_tools': True}
        assert not commands.allowed(ctx, key)
    print('CAD_MENU_REGISTERED', len(keys), len(catalog.PARAMETERS))


def snapshot(obj):
    return (obj.session_uid, obj.data.session_uid, tuple(
        (s.type, s.order_u, s.order_v, s.use_endpoint_u, s.use_endpoint_v,
         s.point_count_u, s.point_count_v, tuple(tuple(p.co) for p in s.points))
        for s in obj.data.splines))


def preserved_copy(key, source):
    original = snapshot(source)
    name = source.name
    before = set(ctx.scene.objects)
    reports = []
    assert commands.allowed(ctx, key), commands.reason(ctx, key)
    result = commands.invoke(ctx, key, report=lambda _, message: reports.append(message))
    assert result == {'FINISHED'}, (key, result, reports)
    ctx.view_layer.update()
    current = ctx.scene.objects.get(name)
    assert current == source and snapshot(current) == original and current.visible_get()
    after = set(ctx.scene.objects)
    assert after - before == {ctx.active_object} and before <= after
    assert ctx.active_object.data != source.data
    print('CAD_MENU_COPY', key, name, ctx.active_object.name)
    return ctx.active_object


with ctx.temp_override(area=area, region=region):
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    ctx.workspace['axismeld_maya_layout'] = 1
    assert cad_runtime.ensure(), cad_runtime.error()
    check_catalog()
    assert bpy.ops.curve.primitive_nurbs_curve_add() == {'FINISHED'}
    curve = ctx.active_object
    curve.data.splines[0].use_endpoint_u = True
    ctx.view_layer.update()
    rebuilt = preserved_copy('cad_rebuild_curve', curve)
    assert rebuilt.type == 'CURVE' and rebuilt.data.splines[0].points
    assert bpy.ops.surface.primitive_nurbs_surface_surface_add() == {'FINISHED'}
    surface = ctx.active_object
    spline = surface.data.splines[0]
    for u, v in ((False, False), (True, False), (False, True)):
        spline.use_endpoint_u, spline.use_endpoint_v = u, v
        assert not commands.allowed(ctx, 'cad_from_blender_surface')
    spline.use_endpoint_u = spline.use_endpoint_v = True
    ctx.view_layer.update()
    converted = preserved_copy('cad_from_blender_surface', surface)
    store = sys.modules['axismeld_nurbs'].store
    assert converted.type == 'MESH' and converted.data.polygons and store.is_nurbs(converted)
    assert len(store.brep_from_text(converted[store.PROP_BREP]).faces()) == 1
    from bl_ui import space_axismeld_channel_attributes as channel
    converted['nproto_user_note'] = 'custom data'
    converted['user_weight'] = 0.5
    raw = converted[store.PROP_BREP]
    keys = set(channel._properties(converted))
    assert {'nproto_user_note', 'user_weight'} <= keys
    assert not keys.intersection({store.PROP_BREP, store.PROP_REV, store.PROP_DISP, 'nproto_msig',
                                  'nproto_hist', 'nproto_natural'}), keys
    assert converted[store.PROP_BREP] == raw
    surface['nproto_brep'] = 'unrelated field'
    assert 'nproto_brep' in channel._properties(surface)
    print('AXISMELD_CAD_MENU_ROUTES_PASS')
