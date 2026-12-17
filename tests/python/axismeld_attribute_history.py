# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Cross edit and MemFile undo in a fresh Windows process with a real drawing area."""
import argparse
import json
import os
from pathlib import Path
import sys
import traceback


CASES = ('plain', 'native', 'quick', 'face', 'dual', 'none', 'new-active')
SCRIPT = Path(__file__).resolve()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case', choices=CASES, required=True)
    parser.add_argument('--flush-control', action='store_true', help='Force a flush before the initial selection step')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Requires Windows with assertions enabled')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    work = args.output.resolve()
    exe = args.blender.resolve(strict=True)
    assert not work.is_relative_to(exe.parent)
    work.mkdir(parents=True, exist_ok=False)
    cmd = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec',
           '--window-geometry', '40', '40', '1360', '850', '--log', 'undo,ed.undo,undo.*',
           '--log-level', 'debug', '--python-exit-code', '1', '--python', str(SCRIPT),
           '--', str(fixtures), args.case, str(int(args.flush_control))]
    log = work / 'events.log'
    report = run_private(cmd, isolated_environment(work), log, timeout=120)
    out = log.read_text('utf8', errors='replace')
    for line in out.splitlines():
        if line.startswith(('CHECK', 'BLI_assert', 'Traceback', '  File', 'AssertionError', 'Error:', 'RuntimeError')):
            print(line)
    count = sum(line.startswith('CHECK ') for line in out.splitlines())
    passed = (report['foreground'] == report['returncode'] == 0 and report['samples'] > 0 and count == 11 and
              'ATTRIBUTE_HISTORY_OK' in out and 'Blender quit' in out and
              all(marker not in out for marker in ('Traceback', 'BLI_assert', 'Not freed memory blocks')))
    report.update(case=args.case, flush=args.flush_control, count=count, passed=passed)
    (work / 'result.json').write_text(json.dumps(report, indent=2), 'utf8')
    if not passed:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bpy
import bmesh

fixtures, KIND, flush = sys.argv[-3:]
sys.path.insert(0, fixtures)
from axismeld_active_attribute_order import new_panels, ART, UV, ROOT, C

assert __debug__ and KIND in CASES
assert not bpy.app.background and not bpy.data.filepath and not bpy.app.online_access
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def choose(*faces):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = mesh()
    bm.select_mode = {'FACE'}
    bm.faces.ensure_lookup_table()
    bm.select_history.clear()
    for i in faces:
        bm.faces[i].select_set(True)
        bm.select_history.add(bm.faces[i])
    bm.faces.active = bm.faces[faces[-1]]
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)


def setup():
    assert C.mode == 'OBJECT' and set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    for old in list(C.scene.objects):
        bpy.data.objects.remove(old, do_unlink=True)
    data = new_panels(KIND)
    obj = bpy.data.objects.new('Source', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (False, False, True)
    if KIND in {'native', 'new-active'}:
        bm = mesh()
        for i in range(2):
            bm.verts.layers.float_vector.new('UserPoint' + str(i))
            bm.faces.layers.float_vector.new('UserFace' + str(i))
        bmesh.update_edit_mesh(data)
        data.attributes.active = data.attributes['UserFace1' if KIND == 'new-active' else ART]
    if KIND in {'quick', 'dual'}:
        from axismeld import component_sets
        choose(0)
        component_sets.edit(C, 'CREATE', name='Panel')
    if KIND in {'face', 'dual'}:
        from axismeld import face_bookmarks
        choose(1)
        face_bookmarks.edit(C, 'CREATE', name='Panel')


def state(stage, count, edits):
    obj = C.edit_object
    data = obj.data
    active = data.attributes.active
    name = active.name if active else None
    expected = {'none': None, 'new-active': 'UserFace1'}.get(KIND, ART)
    record = dict(stage=stage, active=name, index=data.attributes.active_index, layers=list(data.attributes.keys()),
                  faces=len(mesh().faces), edits=obj.get('tick', 0))
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(record), file=stream)
    print('CHECK', stage, name, record['index'], record['faces'], record['edits'], flush=True)
    assert name == expected and (record['index'] == -1) == (name is None), record
    assert (record['faces'], record['edits']) == (count, edits), record
    assert data.uv_layers.active.name == UV and ART in data.attributes


def settle():
    for _ in range(5):
        yield


def window():
    class TEST_OT_copy(bpy.types.Operator):
        bl_idname = 'test.history_copy'
        bl_label = 'Test history copy'
        bl_options = {'INTERNAL', 'UNDO'}

        def execute(self, context):
            # A separate ID update is essential. Mesh-only undo misses the early MemFile.
            context.edit_object['tick'] = context.edit_object.get('tick', 0) + 1
            context.edit_object.update_tag()
            return bpy.ops.mesh.duplicate('EXEC_DEFAULT', False)

    bpy.utils.register_class(TEST_OT_copy)
    yield from settle()
    setup()
    yield from settle()
    for i, face in enumerate((0, 2)):
        choose(face)
        if i == 0 and flush == '1':
            assert bpy.ops.ed.flush_edits() == {'FINISHED'}
        assert bpy.ops.ed.undo_push(message='Select' + str(i)) == {'FINISHED'}
        yield from settle()
        state(f'before-{i}', 3 + i, i)
        assert bpy.ops.test.history_copy('EXEC_DEFAULT', True) == {'FINISHED'}
        yield from settle()
        state(f'after-{i}', 4 + i, 1 + i)
        assert bpy.ops.ed.undo('EXEC_DEFAULT') == {'FINISHED'}
        yield from settle()
        state(f'undo-{i}', 3 + i, i)
        assert bpy.ops.ed.redo('EXEC_DEFAULT') == {'FINISHED'}
        yield from settle()
        state(f'redo-{i}', 4 + i, 1 + i)
    assert bpy.ops.ed.undo('EXEC_DEFAULT') == {'FINISHED'}
    yield from settle()
    state('branch-start', 4, 1)
    choose(1)
    assert bpy.ops.test.history_copy('EXEC_DEFAULT', True) == {'FINISHED'}
    yield from settle()
    state('branch-copy', 5, 2)
    assert bpy.ops.ed.undo('EXEC_DEFAULT') == {'FINISHED'}
    yield from settle()
    state('branch-undo', 4, 1)
    bpy.utils.unregister_class(TEST_OT_copy)


def tick():
    try:
        win = next(w for w in C.window_manager.windows if not w.parent)
        area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with C.temp_override(window=win, area=area, region=region):
            next(steps)
        return .035
    except StopIteration:
        print('ATTRIBUTE_HISTORY_OK', KIND, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


steps = window()
bpy.app.timers.register(tick, first_interval=.6)
