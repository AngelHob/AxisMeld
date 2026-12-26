# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""#86 only commands that previously lacked valid input or commit evidence."""
import json
import os
from pathlib import Path
import sys
import traceback
from unittest.mock import patch

import bmesh
import bpy
from axismeld import menubar_runtime as menu, vertex_bake_sets as sets

C = bpy.context
assert __debug__ and bpy.app.factory_startup and not bpy.app.background and not bpy.app.online_access
assert not bpy.data.filepath and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True))
report = Path(os.environ['AXISMELD_TEST_ARTIFACTS']) / 'polygon-extra-012.json'
only = os.environ.get('AM_POLY_012', '').split()
records = []


def wait(n=5):
    yield from range(n)


def normals():
    mesh = bpy.data.meshes.new('Inspect')
    bm = bmesh.from_edit_mesh(C.edit_object.data).copy()
    try:
        bm.to_mesh(mesh)
        return tuple(tuple(n.vector) for n in mesh.corner_normals)
    finally:
        bm.free()
        bpy.data.meshes.remove(mesh)


def state(command):
    obj = C.active_object
    if command == 'normals.rotate.options':
        return normals()
    if command == 'color.key_selected':
        return tuple((m.type, bool(m.node_group.animation_data and m.node_group.animation_data.action))
                     for m in obj.modifiers if m.type == 'NODES')
    if command.startswith('color.bake_set'):
        record = sets.assigned(C.scene, obj)
        return record.name if record else ''
    colors = obj.data.color_attributes
    layer = colors.active_color
    return layer.name, layer.domain, layer.data_type, len(colors)


CASES = {
    'color.attribute_active': ('MESH_OT_axismeld_m3_color_active', {'name': 'Other'}),
    'color.attribute_rename': ('MESH_OT_axismeld_m3_color_rename', {'name': 'After'}),
    'color.attribute_convert': ('MESH_OT_axismeld_m3_color_convert', {'domain': 'POINT', 'data_type': 'BYTE_COLOR'}),
    'color.bake_set_assign': ('MESH_OT_axismeld_vertex_bake_set', {}),
    'color.bake_set_edit': ('MESH_OT_axismeld_vertex_bake_set', {'set_name': 'Changed'}),
    'color.key_selected': ('ANIM_OT_axismeld_vertex_keys', {}),
    'normals.rotate.options': ('MESH_OT_axismeld_rotate_normal_options', {'angle': .5}),
    'color.prelight': ('MESH_OT_axismeld_vertex_prelight', {}),
    'color.prelight_options': ('MESH_OT_axismeld_vertex_prelight', {'mode': 'EMIT', 'output': 'Light', 'domain': 'POINT'}),
}


def run():
    win, = C.window_manager.windows
    C.preferences.use_preferences_save = False
    C.preferences.view.show_splash = False
    C.preferences.edit.use_global_undo = True
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(24)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')

    def view():
        return C.temp_override(window=win, area=area, region=region)

    with view():
        bpy.ops.mesh.primitive_cube_add(location=(8, 0, 0))
        sets.edit(C.scene, 'CREATE', name='Initial', objects=(C.active_object,))
        bpy.ops.mesh.primitive_cube_add()
        colors = C.active_object.data.color_attributes
        for name in ('Other', 'Before'):
            colors.active_color = colors.new(name=name, type='FLOAT_COLOR', domain='CORNER')
        del colors
    yield from wait()
    assert set(only) <= set(CASES)
    for command in only or CASES:
        print('CASE', command, flush=True)
        cls_name, params = CASES[command]
        bake = command.startswith('color.prelight')
        with view():
            if C.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            if command == 'color.bake_set_edit':
                sets.edit(C.scene, 'ASSIGN', token=sets.rows(C.scene)[0].token, objects=(C.active_object,))
            if command in {'color.key_selected', 'normals.rotate.options'}:
                bpy.ops.object.mode_set(mode='EDIT')
                bpy.ops.mesh.select_mode(type='VERT')
                bpy.ops.mesh.select_all(action='SELECT')
            if bake:
                C.scene.render.engine = 'CYCLES'
                C.scene.cycles.device = 'CPU'
                C.scene.cycles.samples = 1
                if not C.active_object.data.materials:
                    C.active_object.data.materials.append(bpy.data.materials.new('Bake'))
        yield from wait()
        with view():
            token = menu.source_token(C)
            ok, reason = menu.available(C, 'command', command, token)
            assert ok, (command, reason)
            before = state(command)
            bpy.ops.ed.undo_push(message=command)
            cls = getattr(bpy.types, cls_name)
            invoke = cls.invoke
            seen = []

            def configure(op, context, event):
                # Set test input once after the live operator has captured its source.
                result = invoke(op, context, event)
                for field, value in params.items():
                    setattr(op, field, value)
                seen.append(result)
                return result

            with patch.object(cls, 'invoke', configure):
                submitted = menu.run(C, 'command', command, token)
            assert seen and 'CANCELLED' not in submitted, (command, seen, submitted)
        yield from wait()
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type='RET', value=value)
        yield from wait(10)
        if bake:
            for _ in range(750):
                if not bpy.app.is_job_running('OBJECT_BAKE') and not bpy.app.is_job_running('RENDER'):
                    break
                yield
            else:
                raise TimeoutError(command)
            yield from wait()
        with view():
            after = state(command)
            assert after != before, (command, before, after)
            if bake:
                layer = C.active_object.data.color_attributes[params.get('output', 'Prelight')]
                assert layer.domain == params.get('domain', 'CORNER') and layer.data_type == 'FLOAT_COLOR'
                assert after[3] == before[3] + 1
                del layer
            elif command == 'color.attribute_active':
                assert after[0] == 'Other'
            elif command == 'color.attribute_rename':
                assert after[0] == 'After'
            elif command == 'color.attribute_convert':
                assert after[1:3] == ('POINT', 'BYTE_COLOR')
            elif command == 'color.key_selected':
                assert after == (('NODES', True),)
            elif command.startswith('color.bake_set'):
                assert after == params.get('set_name', 'Initial')
            print('COMMITTED', command, after, flush=True)
            assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from wait(8)
        with view():
            restored = state(command)
            assert restored == before, (command, before, restored)
        records.append(dict(command=command, parameters=params, before=before, after=after, undo=True))
        report.write_text(json.dumps(records, indent=2), encoding='utf8')
    print('AXISMELD_POLYGON_EXTRA_012_PASS', flush=True)


steps = run()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1)
