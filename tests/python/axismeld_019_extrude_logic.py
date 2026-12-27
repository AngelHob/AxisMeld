# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""python -I -B. Exercise the real settings and planner without an application or graphics context."""

import sys
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import MagicMock, Mock, patch


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
    bpy = MagicMock()
    bpy.types.Operator = object
    bm = NS(faces=[1])
    with patch.dict(sys.modules, {
            'bpy': bpy, 'bpy.props': bpy.props, 'bmesh': NS(from_edit_mesh=lambda mesh: bm),
            'axismeld.menubar_runtime': Mock(), 'axismeld.translations': NS(iface=str)}):
        from axismeld import extrude_options as ext

    mesh = NS(shape_keys=None, animation_data=None)
    obj = NS(data=mesh, modifiers=[], vertex_groups=[], animation_data=None)
    ts = NS(mesh_select_mode=(False, False, True))
    ctx = NS(mode='EDIT_MESH', edit_object=obj, tool_settings=ts)
    snapshot = (), (2,), 1.
    face = ext._settings(ctx)
    dialog = NS(_faces=True, method='AXIS', axis='Z', distance=.25, offset=0., thickness=.5,
                keep_faces_together=True, divisions=3, report=Mock())
    assert ext.saved_call(ctx) is None
    axis = ext._values(dialog)
    assert axis == dict(method='AXIS', axis='Z', distance=.25)
    native = bpy.ops.mesh.extrude_region_move
    native.poll.return_value = True
    bpy.ops.transform.translate.poll.return_value = True

    def run(values, action='APPLY', target=snapshot):
        return ext._run(dialog, ctx, target, values, action)

    assert run(axis, 'SAVE') == {'FINISHED'}
    native.assert_not_called()
    assert face.values == axis
    call = ext.saved_call(ctx)
    assert call.undo and not call.invoke and call.modes == ('EDIT_MESH',)
    assert call.operator == ext.MESH_OT_axismeld_extrude_saved.bl_idname
    assert all(cls.bl_options == {'INTERNAL'} for cls in ext.classes)
    for bad in (0., float('nan'), float('inf'), 1e-9, 1.1e6):
        assert run(dict(axis, distance=bad)) == {'CANCELLED'}
    assert run(axis, target=((), (0,), 1.)) == {'CANCELLED'}
    assert run(axis, target=((), (2,), 1e8)) == {'CANCELLED'}
    assert run(axis, target=None) == {'CANCELLED'}
    mesh.shape_keys = object()
    assert run(axis) == {'CANCELLED'}
    mesh.shape_keys = None
    obj.modifiers = [object()]
    assert run(axis) == {'CANCELLED'}
    obj.modifiers.clear()
    mesh.animation_data = object()
    bpy.ops.mesh.axismeld_check_point_data.return_value = {'CANCELLED'}
    assert run(axis) == {'CANCELLED'}
    mesh.animation_data = None
    native.assert_not_called()

    next_axis = dict(axis, distance=.5)
    native.return_value = {'CANCELLED'}
    assert run(next_axis) == {'CANCELLED'} and face.values == axis
    native.return_value = {'FINISHED'}
    assert run(next_axis) == {'FINISHED'} and face.values == axis

    def grow(*args, **kwargs):
        assert args == ('EXEC_DEFAULT', True)
        assert kwargs['TRANSFORM_OT_translate']['value'] == [0., 0., .5]
        bm.faces.extend(range(4))
        return {'FINISHED'}

    native.side_effect = grow
    assert run(next_axis) == {'FINISHED'} and face.values == next_axis
    dialog.method = 'COMBINED'
    combo = ext._values(dialog)
    assert set(combo) == {'method', 'thickness', 'offset', 'divisions', 'keep_faces_together'}
    for invalid in (dict(thickness=0.), dict(offset=float('nan')), dict(divisions=0), dict(divisions=65)):
        assert run(dict(combo, **invalid), 'SAVE') == {'CANCELLED'}
    assert run(combo, 'SAVE') == {'FINISHED'}
    bpy.ops.mesh.axismeld_extrude_faces.assert_not_called()
    assert face.values == combo

    ts.mesh_select_mode = False, True, False
    dialog._faces = False
    edge = ext._settings(ctx)
    assert ext.saved_call(ctx) is None
    assert ext._values(dialog) == dict(axis='Z', distance=.25)
    assert run(ext._values(dialog), 'SAVE') == {'FINISHED'}
    assert ext.saved_call(ctx) == call and face.values == combo
    # A newer setting for the same domain invalidates the open dialog. Other domains do not.
    pending = NS(properties=NS(is_property_set=lambda name: name == 'distance'), distance=.75)
    edge.begin(pending)
    assert pending.axis == 'Z' and pending.distance == .75
    face.reset()
    assert edge.current(pending)
    edge.remember(axis='Z', distance=.25)
    assert not edge.current(pending)
    assert edge.values == dict(axis='Z', distance=.25)
    for mode in ((True, False, False), (False, True, True), (False, False, True)):
        ts.mesh_select_mode = mode
        assert ext.saved_call(ctx) is None
    ts.mesh_select_mode = False, True, False
    ctx.mode = 'OBJECT'
    assert ext.saved_call(ctx) is None
    print('AXISMELD_019_EXTRUDE_LOGIC_PASS')


if __name__ == '__main__':
    main()
