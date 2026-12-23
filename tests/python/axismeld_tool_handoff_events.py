# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise editor-independent tool handoff through the live modal dispatcher."""

import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
from bl_ui.space_toolsystem_common import item_from_flat_index
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert not bpy.data.filepath and not bpy.app.background
bpy.context.preferences.view.show_splash = False
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.edit.use_global_undo = True


class TestTool(bpy.types.WorkSpaceTool):
    """A new tool absent from the build, keymap preset and command catalogs."""
    bl_space_type = 'VIEW_3D'
    bl_context_mode = 'EDIT_MESH'
    bl_idname = 'axismeld_test.runtime_tool'
    bl_label = 'Handoff Test Tool'
    bl_icon = 'ops.generic.cursor'


class AXISMELD_TEST_OT_private_modal(bpy.types.Operator):
    """Keep private modal events, even for a tool shortcut."""
    bl_idname = 'axismeld_test.private_modal'
    bl_label = 'Private Modal'
    bl_options = {'BLOCKING', 'UNDO'}

    def invoke(self, context, event):
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        return {'CANCELLED'} if event.type == 'ESC' else {'RUNNING_MODAL'}


def wait(frames=5):
    for _ in range(frames):
        yield


def suite():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    wm = bpy.context.window_manager
    win = bpy.context.window
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    center = (region.x + region.width // 2, region.y + region.height // 2)
    xy = list(center)
    area.spaces.active.show_gizmo = False
    region.data.view_rotation = Quaternion((1, 0, 0, 0))
    region.data.view_perspective = 'ORTHO'
    region.data.view_location = (0, 0, 0)
    region.data.view_distance = 12

    def override():
        return bpy.context.temp_override(window=win, area=area, region=region)

    def preset(name):
        path = next(Path(p) / (name + '.py') for p in bpy.utils.preset_paths('keyconfig')
                    if (Path(p) / (name + '.py')).is_file())
        assert bpy.utils.keyconfig_set(str(path))
        yield from wait(10)
        assert wm.keyconfigs.active.name == name

    def current():
        return win.workspace.tools.from_space_view3d_mode(bpy.context.mode).idname

    def owners():
        return [op.bl_idname for op in win.modal_operators]

    def event(key, value, **mods):
        win.event_simulate(type=key, value=value, x=xy[0], y=xy[1], **mods)

    def tap(key, **mods):
        event(key, 'PRESS', **mods)
        event(key, 'RELEASE', **mods)
        yield from wait()

    def move(x, y):
        xy[:] = center[0] + x, center[1] + y
        event('MOUSEMOVE', 'NOTHING')
        yield from wait()

    def coordinates():
        bm = bmesh.from_edit_mesh(bpy.context.active_object.data)
        return sorted(tuple(round(c, 5) for c in v.co) for v in bm.verts)

    def normals():
        # Read the actual corner vectors, not just the custom-normal layer flag.
        obj = bpy.context.active_object.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = obj.to_mesh()
        try:
            return tuple(tuple(round(c, 4) for c in n.vector) for n in mesh.corner_normals)
        finally:
            obj.to_mesh_clear()

    def start(key):
        assert not owners(), owners()
        with override():
            assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
            assert bpy.ops.ed.undo_push(message='Before ' + key) == {'FINISHED'}
        yield from move(41, 18)
        yield from tap(key)
        yield from move(155, 73)
        assert len(win.modal_operators) == 1, (key, current(), owners())

    def transition(key, target):
        yield from tap(key)
        assert current() == target and not owners(), (key, target, current(), owners())

    def undo():
        yield from tap('Z', ctrl=True)
        assert not owners() and coordinates() == original
        assert not bpy.context.active_object.data.has_custom_normals

    yield from preset('AxisMeld_Maya_2026')
    with override():
        # A regular cube already lies on a sphere. Make the preview measurable.
        bpy.context.active_object.data.vertices[0].co.x -= 1
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='VERT')
        bpy.ops.mesh.select_all(action='SELECT')
    yield from wait()
    original = coordinates()

    # Only how an edit starts is supplied by an add-on keymap. All destinations
    # below are ordinary live user bindings, including a newly registered tool.
    starts = wm.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
    for key, op in [('F13', 'transform.shear'), ('F14', 'transform.tosphere'),
                    ('F15', 'transform.translate'), ('F16', 'mesh.point_normals')]:
        item = starts.keymap_items.new(op, key, 'PRESS')
        if key == 'F16':
            item.properties.mode = 'MOUSE'
    wm.keyconfigs.update()
    bpy.utils.register_tool(TestTool)

    def bind(map_name, key, operator='wm.tool_set_by_id', *, shift=False, **props):
        kmi = wm.keyconfigs.user.keymaps[map_name].keymap_items.new(operator, key, 'PRESS', shift=shift)
        for prop, value in props.items():
            setattr(kmi.properties, prop, value)
        return kmi

    with override():
        index = next(i for i in range(128)
                     if (tool := item_from_flat_index(bpy.context, 'VIEW_3D', i))
                     and tool.idname == 'builtin.bevel')
    bind('3D View', 'F17', name=TestTool.bl_idname)
    bind('3D View', 'F18', 'wm.tool_set_by_index', index=index)
    bind('Mesh', 'F19', name='builtin.shear', cycle=True)
    bind('Mesh', 'F20', 'wm.axismeld_command', command='tool.mesh_spin')
    bind('Mesh', 'F21', name='builtin.missing_test_tool')
    bind('Mesh', 'F22', 'mesh.select_all', action='SELECT')
    bind('3D View', 'F22', name='builtin.spin')
    bind('Mesh', 'F23', name='builtin.spin').active = False
    bind('Mesh', 'F24', 'wm.tool_set_by_index', index=100000)
    bind('Mesh', 'F21', shift=True, name='builtin.select_lasso', as_fallback=True)
    bind('Mesh', 'F22', shift=True, name='builtin.select_lasso', space_type='IMAGE_EDITOR')
    wm.keyconfigs.update()
    yield from wait()

    yield from start('F15')
    preview = coordinates()
    assert preview != original
    for key, shift, reason in [('F21', False, 'unregistered id'), ('F22', False, 'shadowed binding'),
                               ('F23', False, 'disabled binding'), ('F24', False, 'invalid index'),
                               ('F21', True, 'fallback only'), ('F22', True, 'different editor')]:
        yield from tap(key, shift=shift)
        assert owners() == ['TRANSFORM_OT_translate'] and current() == 'builtin.select_box', (reason, owners())
        assert coordinates() == preview, reason
        print('PASS preserved edit for', reason, flush=True)
    yield from tap('ESC')
    assert not owners() and coordinates() == original

    bpy.utils.register_class(AXISMELD_TEST_OT_private_modal)
    with override():
        assert bpy.ops.axismeld_test.private_modal('INVOKE_DEFAULT') == {'RUNNING_MODAL'}
    yield from tap('F17')
    assert owners() == ['AXISMELD_TEST_OT_private_modal'] and current() == 'builtin.select_box'
    yield from tap('ESC')
    assert not owners()
    bpy.utils.unregister_class(AXISMELD_TEST_OT_private_modal)
    print('PASS private modal retains keyboard ownership', flush=True)

    for source, key, target in [('F15', 'F17', TestTool.bl_idname), ('F13', 'F18', 'builtin.bevel'),
                                ('F14', 'F19', 'builtin.shear'), ('F13', 'F20', 'builtin.spin'),
                                ('F14', 'W', 'builtin.move')]:
        yield from start(source)
        preview = coordinates()
        assert preview != original and current() != target, (source, key)
        yield from transition(key, target)
        assert coordinates() == preview, (source, key, 'lost preview')
        yield from undo()
        print('PASS', source, key, target, 'preserved preview and one undo', flush=True)

    # The new key starts another native modal operator, not a persistent
    # WorkSpaceTool. Esc must cancel only that second operation.
    bind('Mesh', 'F23', 'mesh.bevel')
    wm.keyconfigs.update()
    yield from wait()
    yield from start('F15')
    translated = coordinates()
    assert translated != original
    yield from tap('F23')
    assert owners() == ['MESH_OT_bevel'], owners()
    yield from move(198, 106)
    assert len(coordinates()) > len(translated), 'missing bevel preview'
    yield from tap('ESC')
    assert not owners() and coordinates() == translated
    yield from undo()
    print('PASS translate to native bevel, Esc cancels only bevel, undo restores translation', flush=True)

    # Native Point Normals owns a separate modal keymap and passes unknown
    # events through. A new tool appearing without finishing it is a failure.
    # Compare each new transition with an independent Enter-confirmed edit.
    initial_normals = normals()
    for key, target in [('RET', 'builtin.select_box'), ('F17', TestTool.bl_idname), ('R', 'builtin.scale')]:
        yield from start('F16')
        yield from transition(key, target)
        assert bpy.context.active_object.data.has_custom_normals
        result = normals()
        if key == 'RET':
            reference = result
            assert len(result) == 24 and result != initial_normals
        else:
            assert result == reference, (key, 'different corner normals')
        yield from undo()
        assert normals() == initial_normals
        print('PASS point normals', key, target, 'corner vectors and one undo', flush=True)

    # Exercise both a persistent tool and the direct native knife binding.
    def picked():
        bm = bmesh.from_edit_mesh(bpy.context.active_object.data)
        return sorted(tuple(v.co) for v in bm.verts if v.select)

    bind('Mesh', 'F23', 'mesh.knife_tool', shift=True, use_occlude_geometry=True)
    bind('Mesh', 'F24', 'view3d.select_circle', shift=True, wait_for_input=True, radius=32)
    wm.keyconfigs.update()
    yield from wait()
    for direct in [False, True]:
        with override():
            bpy.ops.wm.tool_set_by_id(name='builtin.select_box')
            bpy.ops.mesh.select_all(action='DESELECT')
            bpy.ops.ed.undo_push(message='Mesh circle selection')
        yield from wait()
        assert not picked()
        pixel = location_3d_to_region_2d(region, region.data, Vector((1, 1, 1)))
        yield from move(round(pixel.x) - region.width // 2, round(pixel.y) - region.height // 2)
        yield from tap('F24', shift=True)
        yield from tap('LEFTMOUSE')
        selected = picked()
        assert owners() == ['VIEW3D_OT_select_circle'] and 0 < len(selected) < len(original)
        if direct:
            yield from tap('F23', shift=True)
            assert owners() == ['MESH_OT_knife_tool'], (current(), owners())
            yield from tap('ESC')
        else:
            # The time slider must not steal a gesture or cycle to the knife.
            yield from tap('K')
            assert current() == 'builtin.select_box' and owners() == ['VIEW3D_OT_select_circle']
            assert picked() == selected
            yield from tap('X', ctrl=True, shift=True)
            assert current() == 'builtin.knife', (current(), owners())
        assert not owners() and picked() == selected
        yield from undo()
        assert not picked()
        print('PASS circle select to', 'direct knife' if direct else 'K (no-op), Ctrl+Shift+X', 'preserves selection and undo', flush=True)
    with override():
        bpy.ops.mesh.select_all(action='SELECT')

    # Circle Select uses a gesture modal map, without OPTYPE_REGISTER or
    # transform callbacks. Keep its change of selection and one undo entry.
    with override():
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        bpy.ops.wm.tool_set_by_id(name='builtin.select_box')
        bpy.ops.ed.undo_push(message='Before circle selection')
    bind('Object Mode', 'F13', 'view3d.select_circle', wait_for_input=True, radius=32)
    bind('Object Mode', 'F18', name='builtin.cursor')
    wm.keyconfigs.update()
    yield from wait()
    assert not any(obj.select_get() for obj in bpy.context.scene.objects)
    yield from move(0, 0)
    yield from tap('F13')
    yield from tap('LEFTMOUSE')
    assert owners() == ['VIEW3D_OT_select_circle'] and bpy.context.active_object.select_get(), owners()
    yield from transition('F18', 'builtin.cursor')
    assert bpy.context.active_object.select_get()
    yield from tap('Z', ctrl=True)
    assert not any(obj.select_get() for obj in bpy.context.scene.objects)
    print('PASS circle selection retained in object mode and undone once', flush=True)

    # Voxel Size Edit reads a raw Enter key in its C++ modal and has no
    # confirmation map. Compare the committed property, without remeshing.
    bind('Object Mode', 'F17', 'object.voxel_size_edit')
    wm.keyconfigs.update()
    bpy.context.active_object.select_set(True)
    yield from wait()
    initial_size = bpy.context.active_object.data.remesh_voxel_size
    for key, target in [('RET', 'builtin.select_box'), ('W', 'builtin.move')]:
        yield from start('F17')
        assert owners() == ['OBJECT_OT_voxel_size_edit']
        yield from transition(key, target)
        size = bpy.context.active_object.data.remesh_voxel_size
        if key == 'RET':
            assert size != initial_size
            confirmed_size = size
        else:
            assert abs(size - confirmed_size) < 1e-6, (size, confirmed_size)
        yield from tap('Z', ctrl=True)
        assert bpy.context.active_object.data.remesh_voxel_size == initial_size
    print('PASS raw Enter voxel size edit to W matches Enter and one undo', flush=True)

    # The existing AxisMeld object adapter has its own undo for entering
    # Edit Mode. It must stay separate from the completed object transform.
    bind('Object Mode', 'F16', 'wm.axismeld_command', command='tool.object_mesh_knife')
    wm.keyconfigs.update()
    bpy.context.active_object.select_set(True)
    yield from wait()

    def matrix():
        return tuple(round(c, 5) for row in bpy.context.active_object.matrix_world for c in row)

    initial_matrix = matrix()
    yield from start('F15')
    preview = matrix()
    assert preview != initial_matrix
    yield from transition('F16', 'builtin.knife')
    assert bpy.context.mode == 'EDIT_MESH' and matrix() == preview
    yield from tap('Z', ctrl=True)
    assert bpy.context.mode == 'OBJECT' and matrix() == preview
    yield from tap('Z', ctrl=True)
    assert matrix() == initial_matrix
    print('PASS object to edit mode separates mode change and transform undo', flush=True)

    # Curve editors have their own keymap and WorkSpaceTool list. A registered
    # edit-mesh tool must not count as a valid destination in this mode.
    with override():
        bpy.ops.curve.primitive_bezier_curve_add(enter_editmode=True)
        bpy.ops.curve.select_all(action='SELECT')
    bind('Curve', 'F18', name='builtin.draw')
    wm.keyconfigs.update()
    yield from wait()

    def curve():
        points = bpy.context.active_object.data.splines[0].bezier_points
        return [tuple(round(c, 5) for c in p.co) for p in points]

    assert bpy.context.mode == 'EDIT_CURVE'
    initial_curve = curve()
    yield from start('F15')
    preview = curve()
    assert preview != initial_curve
    yield from tap('F17')
    assert owners() == ['TRANSFORM_OT_translate'] and curve() == preview
    yield from transition('F18', 'builtin.draw')
    assert curve() == preview
    yield from tap('Z', ctrl=True)
    assert curve() == initial_curve
    print('PASS curve mode skips unavailable mesh tool, keeps edit on curve tool switch and undoes once', flush=True)

    yield from preset('Blender')
    bind('Curve', 'F18', name='builtin.draw')
    wm.keyconfigs.update()
    yield from wait()
    yield from start('F15')
    yield from tap('F18')
    assert owners() == ['TRANSFORM_OT_translate'] and current() == 'builtin.select_box'
    yield from tap('ESC')
    assert not owners() and curve() == initial_curve
    yield from tap('F18')
    assert current() == 'builtin.draw'
    bpy.utils.unregister_tool(TestTool)
    print('PASS Blender preset keeps its modal editing behavior', flush=True)
    print('AXISMELD_TOOL_HANDOFF_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
