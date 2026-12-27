# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run with python -I -B. Test dialog routing only, without an application or graphics context."""

import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import MagicMock, Mock, patch


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
    runtime = Mock()
    runtime._override.side_effect = lambda owner: nullcontext()
    bpy = MagicMock()
    bpy.types.Operator = object
    bm = MagicMock()
    with patch.dict(sys.modules, {
            'axismeld.menubar_runtime': runtime, 'axismeld.translations': NS(iface=str),
            'bpy': bpy, 'bpy.props': bpy.props, 'bmesh': NS(from_edit_mesh=lambda mesh: bm)}):
        from axismeld import extrude_options as module

    context = bpy.context
    obj = context.edit_object
    context.active_object = obj
    context.objects_in_mode = (obj,)
    context.mode = 'EDIT_MESH'
    context.space_data = NS(type='VIEW_3D', local_view=None)
    face_mode = (False, False, True)
    context.tool_settings = NS(mesh_select_mode=face_mode, use_mesh_automerge=False)
    obj.library = obj.override_library = obj.modifiers = None
    obj.matrix_world.to_3x3.return_value = NS(is_orthogonal=True, determinant=lambda: 1, row=())
    obj.active_shape_key_index = 0
    keys = NS(session_uid=4, use_relative=True)
    mesh = obj.data = NS(shape_keys=keys, session_uid=3, users=1, is_editable=True, library=None,
                         override_library=None, use_mirror_x=False, use_mirror_y=False, use_mirror_z=False,
                         total_vert_sel=3, total_edge_sel=3, total_face_sel=1)
    obj.vertex_groups = []
    obj.animation_data = mesh.animation_data = None
    bm.verts = [Mock(select=True, co=co, hide=False, link_edges=[], link_faces=[])
                for co in ((0, 0, 0), (0, 1, 0), (1, 0, 0))]
    bm.edges = [Mock(select=True, verts=(v, bm.verts[i - 1]), is_boundary=True) for i, v in enumerate(bm.verts)]
    face = MagicMock(select=True, verts=bm.verts, edges=bm.edges)
    bm.faces = [face]
    face.calc_area.return_value = face.normal.length_squared = 1
    for edge in bm.edges:
        edge.calc_length.return_value = 1
        edge.link_faces = [face]

    cls = module.MESH_OT_axismeld_extrude_options
    native = bpy.ops.mesh.axismeld_extrude_faces
    native.poll.return_value = True

    def dialog():
        op = cls()
        op.method, op.offset, op.thickness, op.divisions, op.keep_faces_together = 'REGION', 0, 0.2, 3, True
        op.layout, op.report = Mock(), Mock()
        op.operation, op.axis, op.distance = 'APPLY', 'Z', .1
        op.properties = NS(is_property_set=lambda field: False)
        assert op.invoke(context, None) is context.window_manager.invoke_props_dialog.return_value
        op.draw(context)
        fields = [call.args[1] for call in op.layout.prop.call_args_list]
        if mesh.shape_keys or obj.modifiers:
            assert op.method == 'COMBINED' and fields == ['keep_faces_together', 'thickness', 'offset', 'divisions']
        else:
            assert op.method == 'REGION' and fields == ['method', 'distance']
        return op

    def check_binding():
        obj.active_shape_key.as_pointer.return_value = 33
        op = dialog()
        obj.active_shape_key.as_pointer.return_value = 34
        assert op.execute(context) == {'CANCELLED'}

        mod = NS(type='ARMATURE', object=NS(session_uid=9), use_vertex_groups=True,
                 use_bone_envelopes=False, show_on_cage=False, as_pointer=lambda: 55)
        obj.modifiers = [mod]
        op = dialog()
        mod.object.session_uid += 1
        assert op.execute(context) == {'CANCELLED'}
        for field, value in (('type', 'BEVEL'), ('object', None), ('use_vertex_groups', False),
                             ('use_bone_envelopes', True), ('show_on_cage', True)):
            previous = getattr(mod, field)
            setattr(mod, field, value)
            assert not cls.poll(context), field
            setattr(mod, field, previous)
        obj.modifiers.append(mod)
        assert not cls.poll(context)
        obj.modifiers.pop()
        mesh.shape_keys = None
        op = dialog()
        op.method = 'AXIS'
        assert op.execute(context) == {'CANCELLED'}
        native.assert_not_called()
        native.return_value = {'FINISHED'}
        assert dialog().execute(context) == {'FINISHED'}
        native.assert_called_once_with('EXEC_DEFAULT', True, thickness=0.2, offset=0, divisions=3,
                                       keep_faces_together=True)
        print('PASS 015 rig and active key identity (host interfaces mocked)')
        native.reset_mock()
        obj.modifiers = []
        mesh.shape_keys = keys

    check_binding()
    if '--rig-only' in sys.argv:
        return

    native.poll.return_value = False
    assert not cls.poll(context)
    native.poll.return_value = True
    keys.use_relative = False
    assert not cls.poll(context)
    keys.use_relative = True
    context.tool_settings.mesh_select_mode = (False, True, False)
    assert not cls.poll(context)
    mesh.shape_keys = None
    assert cls.poll(context)
    context.tool_settings.mesh_select_mode = face_mode
    legacy = bpy.ops.mesh.extrude_region_shrink_fatten
    op = dialog()
    op.distance = 0.2
    assert op.execute(context) is legacy.return_value
    legacy.assert_called_once()
    mesh.shape_keys = keys
    for method in ('AXIS', 'INDIVIDUAL', 'REGION'):
        op = dialog()
        op.method = method
        assert op.execute(context) == {'CANCELLED'}
    op = dialog()
    obj.active_shape_key_index = 1
    assert op.execute(context) == {'CANCELLED'}
    obj.active_shape_key_index = 0
    op = dialog()
    keys.session_uid += 1
    assert op.execute(context) == {'CANCELLED'}
    native.assert_not_called()
    for result in ({'CANCELLED'}, {'FINISHED'}):
        native.return_value = result
        assert dialog().execute(context) == result
        native.assert_called_once_with('EXEC_DEFAULT', True, thickness=0.2, offset=0, divisions=3,
                                       keep_faces_together=True)
        native.reset_mock()
    legacy.assert_called_once()
    print('PASS 015 extrusion dialog routing (host interfaces mocked)')


if __name__ == '__main__':
    main()
