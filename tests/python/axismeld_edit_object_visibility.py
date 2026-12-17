# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Only the visible edit mesh with components may be duplicated in the invoking Local View."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--case', choices=('masks', 'hidden'), default='masks')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires assertions and a Windows private desktop')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    binary, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(binary.parent)
    root.mkdir(parents=True)
    script = Path(__file__).resolve()
    cmd = [str(binary), '--offline-mode', '--disable-autoexec', '--window-geometry', '40', '40', '1440', '900',
           '--python-exit-code', '1', '--python', str(script)]
    log = root / 'events.log'
    env = isolated_environment(root)
    env['AXISMELD_VISIBILITY_CASE'] = args.case
    result = run_private(cmd, env, log, timeout=120)
    text = log.read_bytes()
    with binary.open('rb') as stream:
        result['binary'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    passed = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
              and b'EDIT_VISIBILITY_OK' in text and text.rstrip().endswith(b'Blender quit')
              and b'Traceback' not in text and b'Not freed memory blocks' not in text)
    result.update(case=args.case, script=hashlib.sha256(script.read_bytes()).hexdigest(), passed=passed)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(text[-3000:])
    if not passed:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import bpy
import bmesh
from axismeld import modeling_adapter

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True
ACTIVE, SOURCE, OTHER = 'ActiveEmpty', 'LeftSelection', 'RightSelection'


def settle(n=10):
    for _ in range(n):
        yield


def panel(index):
    win, = (w for w in C.window_manager.windows if not w.parent)
    area = sorted((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.x)[index]
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return C.temp_override(window=win, area=area, region=region)


def seed():
    cube = C.active_object
    assert cube.name == 'Cube' and set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    cube.name = ACTIVE
    for i, name in enumerate((SOURCE, OTHER), 1):
        obj = bpy.data.objects.new(name, cube.data.copy())
        C.scene.collection.objects.link(obj)
        obj.location.x = i * 2.5
    C.view_layer.update()
    for obj in C.view_layer.objects:
        obj.select_set(obj.type == 'MESH')
    C.view_layer.objects.active = cube
    assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.5) == {'FINISHED'}


def prepare():
    # First enter with all three visible. The later local masks must not remove edit participants.
    with panel(0):
        assert bpy.ops.ed.undo_push(message='Local view fixtures') == {'FINISHED'}
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert {o.name for o in C.objects_in_mode} == {ACTIVE, SOURCE, OTHER}
        C.tool_settings.mesh_select_mode = (True, False, False)
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        for i, name in enumerate((SOURCE, OTHER), 1):
            data = C.scene.objects[name].data
            bm = bmesh.from_edit_mesh(data)
            bm.verts.ensure_lookup_table()
            vert = bm.verts[i]
            vert.co.z += i * .125
            vert.select_set(True)
            bm.select_flush_mode()
            bm.select_history.add(vert)
            bm.normal_update()
            bmesh.update_edit_mesh(data, destructive=False)


class TEST_OT_local_masks(bpy.types.Operator):
    # Direct ed.undo_push in edit mode records mesh data, not changes to
    # Scene bases. Use the same undo encoding as a real operator.
    bl_idname = 'axismeld.test_local_masks'
    bl_label = 'Prepare Separate Local Views'
    bl_options = {'UNDO', 'INTERNAL'}

    def execute(self, context):
        for index, excluded in enumerate(((ACTIVE, OTHER), (SOURCE,))):
            with panel(index):
                for name in excluded:
                    C.scene.objects[name].local_view_set(C.space_data, False)
                C.view_layer.update()
        return {'FINISHED'}


def read(stage):
    views = []
    for index in (0, 1):
        with panel(index):
            C.view_layer.update()
            view = C.space_data
            assert view.local_view and C.mode == 'EDIT_MESH'
            graph = C.view_layer.depsgraph
            layer = C.view_layer
            bits = sorted(o.name for o in layer.objects if o.evaluated_get(graph).local_view_get(view))
            visible = sorted(o.name for o in layer.objects if o.visible_get(view_layer=layer, viewport=view))
            views.append(dict(bits=bits, visible=visible, editing=sorted(o.name for o in C.objects_in_mode)))
    with panel(0):
        meshes = {}
        for obj in C.scene.objects:
            if obj.type != 'MESH':
                continue
            data = obj.data
            item = dict(mesh=data.name, mode=obj.mode, selected=obj.select_get(), location=tuple(obj.location),
                        hidden=obj.hide_get() or obj.hide_viewport, users=data.users)
            if obj.mode == 'EDIT':
                bm = bmesh.from_edit_mesh(data)
                item.update(points=[tuple(v.co) for v in bm.verts],
                            vertices=[i for i, v in enumerate(bm.verts) if v.select],
                            history=[v.index for v in bm.select_history])
            else:
                item['points'] = [tuple(v.co) for v in data.vertices]
            meshes[obj.name] = item
        state = dict(active=C.active_object.name, edit=C.edit_object.name,
                     mask=tuple(C.tool_settings.mesh_select_mode), views=views, meshes=meshes)
    print('CHECK', stage, state['active'], views, flush=True)
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(stage=stage, **state)), file=stream)
    return state


class TEST_OT_hidden_duplicate(bpy.types.Operator):
    # A script may set hide without clearing select. Restore that transient
    # state before recording any undo step or allowing the next redraw.
    bl_idname = 'axismeld.test_hidden_duplicate'
    bl_label = 'Duplicate Visible Selection Only'
    bl_options = {'UNDO', 'INTERNAL'}

    def execute(self, context):
        data = C.scene.objects[ACTIVE].data
        bm = bmesh.from_edit_mesh(data)
        bm.verts.ensure_lookup_table()
        vert = bm.verts[0]
        assert not vert.select and not vert.hide
        vert.select_set(True)
        vert.hide = True
        try:
            assert vert.select and vert.hide
            available, reason = modeling_adapter.available(C, 'mesh.duplicate_whole')
            assert available, reason
            return bpy.ops.object.axismeld_duplicate_from_edit('EXEC_DEFAULT', False)
        finally:
            vert.hide = False
            vert.select_set(False)


def hidden_test(before):
    # Left view has one participating mesh. Right view includes one more
    # object with a normal selection and the active mesh with hidden flags.
    with panel(0):
        bm = bmesh.from_edit_mesh(C.scene.objects[SOURCE].data)
        vert = bm.select_history.active
        vert.hide = True
        try:
            assert vert.select and vert.hide
            assert not modeling_adapter.available(C, 'mesh.duplicate_whole')[0]
            status = bpy.ops.object.axismeld_duplicate_from_edit('EXEC_DEFAULT', False)
            print('HIDDEN_ONLY', status, flush=True)
            assert status == {'CANCELLED'}
        finally:
            vert.hide = False
    assert read('skipped') == before
    bpy.utils.register_class(TEST_OT_hidden_duplicate)
    try:
        with panel(1):
            assert bpy.ops.axismeld.test_hidden_duplicate('EXEC_DEFAULT', True) == {'FINISHED'}
    finally:
        bpy.utils.unregister_class(TEST_OT_hidden_duplicate)


def suite():
    yield from settle(12)
    with panel(0):
        seed()
    yield from settle(14)
    for index in (0, 1):
        with panel(index):
            assert bpy.ops.view3d.localview(frame_selected=False) == {'FINISHED'}
            assert C.space_data.axismeld_isolate_new_override == 0
        yield from settle()
    prepare()
    yield from settle()
    bpy.utils.register_class(TEST_OT_local_masks)
    try:
        with panel(0):
            assert bpy.ops.axismeld.test_local_masks('EXEC_DEFAULT', True) == {'FINISHED'}
    finally:
        bpy.utils.unregister_class(TEST_OT_local_masks)
    yield from settle()
    before = read('before')
    assert before['active'] == before['edit'] == ACTIVE and before['mask'] == (True, False, False)
    for index, name in enumerate((ACTIVE, SOURCE, OTHER)):
        item = before['meshes'][name]
        assert item['mode'] == 'EDIT' and not item['hidden']
        assert item['vertices'] == item['history'] == ([index] if index else [])
    for view, expected in zip(before['views'], ([SOURCE], sorted((ACTIVE, OTHER)))):
        assert view['bits'] == view['visible'] == view['editing'] == expected

    hidden = os.environ['AXISMELD_VISIBILITY_CASE'] == 'hidden'
    index = int(hidden)
    if hidden:
        hidden_test(before)
    else:
        with panel(0):
            available, reason = modeling_adapter.available(C, 'mesh.duplicate_whole')
            assert available, reason
            assert bpy.ops.object.axismeld_duplicate_from_edit('EXEC_DEFAULT', True) == {'FINISHED'}
    yield from settle()
    after = read('copied')
    name, = after['meshes'].keys() - before['meshes'].keys()
    copy = after['meshes'][name]
    source = before['meshes'][OTHER if hidden else SOURCE]
    assert copy['mode'] == 'OBJECT' and not copy['selected'] and not copy['hidden']
    assert copy['mesh'] != source['mesh'] and copy['users'] == 1
    assert copy['location'] == source['location'] and copy['points'] == source['points']
    views = before['views'].copy()
    visible = sorted([*views[index]['bits'], name])
    views[index] = dict(views[index], bits=visible, visible=visible)
    assert after == dict(before, views=views, meshes={**before['meshes'], name: copy})
    with panel(index):
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from settle()
    assert read('undone') == before
    with panel(index):
        assert bpy.ops.ed.redo() == {'FINISHED'}
    yield from settle()
    assert read('redone') == after


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('EDIT_VISIBILITY_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.7)
