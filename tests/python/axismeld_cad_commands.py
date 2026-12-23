# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Factory background, packaged CAD. Check a real edit cage round-trip without UI."""
import json
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace

import bpy

from axismeld import cad_catalog, cad_commands as commands, cad_runtime, modeling_adapter
from bl_ui import space_axismeld_cad as cad


ctx = bpy.context
assert bpy.app.background and bpy.app.factory_startup and not bpy.data.filepath
area = next(a for a in ctx.screen.areas if a.type == 'VIEW_3D')
region = next(r for r in area.regions if r.type == 'WINDOW')
OK = {'FINISHED'}
NO = {'CANCELLED'}
checks = runpy.run_path(str(Path(__file__).with_name('axismeld_nurbs_proto.py')))

with ctx.temp_override(area=area, region=region):
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    ctx.workspace['axismeld_maya_layout'] = 1
    assert bpy.ops.mesh.primitive_cube_add() == OK
    assert not cad.active(ctx)
    for legacy, key in cad_catalog.REPLACEMENTS.items():
        call = modeling_adapter.resolve(ctx, legacy)
        assert call.operator == 'curve.axismeld_cad_replacement' and dict(call.kwargs)['command'] == legacy
        assert not modeling_adapter.available(ctx, legacy, invoke=False)[0]
        assert modeling_adapter.run(ctx, legacy, invoke=False) == NO
        if legacy + '.options' in modeling_adapter.SPECS:
            assert not modeling_adapter.available(ctx, legacy + '.options')[0]
    for retired in cad_catalog.RETIRED:
        assert not modeling_adapter.available(ctx, retired)[0]
        assert modeling_adapter.run(ctx, retired) == NO
    assert modeling_adapter.resolve(ctx, 'surface.revolve') is None
    edit = SimpleNamespace(mode='EDIT_SURFACE')
    assert modeling_adapter.resolve(edit, 'surface.revolve').operator == 'curve.spin'
    assert not cad.active(ctx) and not cad_runtime.available()
    assert cad_runtime.ensure(), cad_runtime.error()
    pkg = sys.modules['axismeld_nurbs']
    assert bpy.ops.object.mode_set(mode='EDIT') == OK
    assert commands.invoke(ctx, 'cad_join_curves') == NO
    assert ctx.mode == 'EDIT_MESH' and not cad.active(ctx)
    assert bpy.ops.object.mode_set(mode='OBJECT') == OK
    assert bpy.ops.object.select_all(action='DESELECT') == OK
    guides = [checks['_profile'](bpy, 'Guide', y) for y in (0, 2)]
    ctx.view_layer.update()
    for guide in guides:
        guide.select_set(True)
    ctx.view_layer.objects.active = guides[0]
    assert commands.allowed(ctx, 'cad_join_curves') and not commands.allowed(ctx, 'cad_join')
    assert commands.allowed(ctx, 'cad_rebuild_curve')
    settings = ctx.scene.nproto_settings
    previous_history = settings.construction_history
    try:
        settings.construction_history = False
        assert commands.join_needs_confirmation(ctx, 'cad_join_curves')
        assert commands.join_needs_confirmation(ctx, 'cad_join')
        assert not commands.join_needs_confirmation(ctx, 'cad_loft')
        assert bpy.ops.curve.axismeld_cad_confirm_join('EXEC_DEFAULT', key='cad_join_curves') == NO
        assert bpy.ops.object.mode_set(mode='EDIT') == OK
        assert commands.invoke(ctx, 'cad_join_curves') == NO
        assert ctx.mode == 'EDIT_CURVE' and set(ctx.objects_in_mode) == set(guides)
        assert not cad.active(ctx)
        assert bpy.ops.object.mode_set(mode='OBJECT') == OK
        settings.construction_history = True
        assert not commands.join_needs_confirmation(ctx, 'cad_join_curves')
        assert not commands.join_needs_confirmation(ctx, 'cad_join')
    finally:
        settings.construction_history = previous_history
    assert bpy.ops.object.mode_set(mode='EDIT') == OK
    assert bpy.ops.curve.select_all(action='DESELECT') == OK
    for key in ('cad_rebuild_curve', 'cad_smooth_curve', 'cad_extend_curve'):
        assert commands.allowed(ctx, key)
    assert bpy.ops.object.mode_set(mode='OBJECT') == OK
    # An invocation with no active UI event cannot bypass the source capture.
    assert bpy.ops.curve.axismeld_cad_replacement('EXEC_DEFAULT', command='surface.loft_linear') == NO
    assert modeling_adapter.available(ctx, 'surface.loft_linear')[0]
    inputs = json.dumps([[g.name, 'S0'] for g in guides])
    assert bpy.ops.nproto.loft(inputs=inputs) == OK
    surface = ctx.active_object
    assert surface.type == 'MESH' and 'nproto_brep' in surface
    from bl_ui import space_axismeld_channel_attributes as channel
    assert not set(channel._properties(surface)) & {'nproto_brep', 'nproto_flipped', 'nproto_build_key',
                                                    'nproto_feature_synced', 'nproto_hist', 'nproto_rev'}
    assert commands.allowed(ctx, 'cad_edit_cvs')
    assert commands.allowed(ctx, 'cad_thicken')
    assert not commands.allowed(ctx, 'cad_join')
    assert commands.invoke(ctx, 'cad_edit_cvs') == OK
    assert cad.active(ctx) and ctx.mode == 'EDIT_MESH' and 'nproto_cage_of' in ctx.active_object
    assert commands.invoke(ctx, 'cad_draw_line') == NO
    assert bpy.ops.curve.axismeld_cad_command(key='cvs_cancel', source=cad._source(ctx)) == OK
    assert cad.active(ctx) and ctx.mode == 'OBJECT' and ctx.active_object == surface
    checks['_geometry'](pkg, surface, 2, False)
    assert bpy.ops.curve.axismeld_cad_mode(enable=False, source=cad._source(ctx)) == OK
    assert not cad.active(ctx)
print('AXISMELD_CAD_COMMANDS_PASS')
