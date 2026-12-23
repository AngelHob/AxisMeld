# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise component set rollback and post-commit cleanup on an isolated background and private desktop."""
import argparse
from contextlib import nullcontext
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback
from unittest.mock import patch


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if os.name != 'nt':
        parser.error('Windows private desktop required')
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    results = {}
    for stage in ('background', 'gui'):
        folder = root / stage
        folder.mkdir()
        env = isolated_environment(folder)
        log = folder / 'events.log'
        options = ['--background', '--factory-startup'] if stage == 'background' else [
            '--enable-event-simulate', '--window-border', '--window-geometry', '50', '50', '1440', '900']
        cmd = [str(binary), *options, '--offline-mode', '--disable-autoexec',
               '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
        if stage == 'background':
            with log.open('xb') as stream:
                proc = subprocess.run(cmd, env=env, cwd=folder, timeout=90, stdout=stream, stderr=subprocess.STDOUT)
            result = dict(returncode=proc.returncode)
        else:
            result = run_private(cmd, env, log, timeout=120)
        data = log.read_bytes()
        sys.stdout.buffer.write(data)
        result['cases'] = data.count(b'CLEANUP_CASE ')
        result['warnings'] = [line for line in data.decode('utf8', 'replace').splitlines()
                              if 'Warning: Set saved. Cleanup incomplete. Undo to restore' in line]
        result['passed'] = (result['returncode'] == 0 and result['cases'] == 4 and
                            len(result['warnings']) == 2 and b'CLEANUP_PASS' in data and
                            b'Traceback' not in data and b'Not freed memory blocks' not in data and
                            (stage == 'background' or (not result['foreground'] and bool(result['samples']))))
        results[stage] = result
        (root / 'result.json').write_text(json.dumps(results, indent=2), encoding='utf8')
        if not result['passed']:
            raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy
from axismeld import component_evidence, component_sets, menubar_runtime, set_management
from bl_ui import space_axismeld_sets as editor

C = bpy.context
GUI = not bpy.app.background
LABEL = 'Cleanup'
assert __debug__ and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(Path(os.environ['AXISMELD_TEST_ROOT']).resolve())
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.language = 'en_US'


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def layers():
    bm = mesh()
    result = {}
    for elements, store in ((bm.verts, bm.verts.layers.float_vector),
                            (bm.edges, bm.edges.layers.int), (bm.faces, bm.faces.layers.int)):
        for name in store.keys():
            if name.startswith('.axm_'):
                layer = store[name]
                result[name] = tuple(tuple(e[layer]) if isinstance(e, bmesh.types.BMVert) else e[layer]
                                     for e in elements)
    return result


def snapshot():
    assert C.mode == 'EDIT_MESH'
    bm = mesh()
    rows = list(component_sets.rows(C))
    assert list(component_sets.menu_rows(C)) == rows
    if GUI:
        assert editor.page_rows(C, editor.state(C)) == (rows, len(rows), 0)
    return dict(raw=C.edit_object.axismeld_component_sets, rows=rows, layers=layers(),
                mode=tuple(C.tool_settings.mesh_select_mode),
                selected=tuple(tuple(e.select for e in seq) for seq in (bm.verts, bm.edges, bm.faces)))


def operation(action, token='', expected='FINISHED'):
    result = bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', True, action=action, token=token,
                                            name=LABEL, source=menubar_runtime.source_token(C))
    assert result == {expected}, (action, result)


def panel(action, token=''):
    assert bpy.ops.object.axismeld_set_editor('EXEC_DEFAULT', action=action, token=token,
                                       source=menubar_runtime.source_token(C)) == {'FINISHED'}


def inspector(token, count):
    if GUI:
        state = editor.state(C)
        assert state.token == token, (state.token, token)
        assert state.summary.startswith(str(count)) if count else not state.summary


def prepare():
    if C.mode != 'OBJECT':
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    assert bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 0)) == {'FINISHED'}
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (False, False, True)
    top, = [f for f in mesh().faces if all(v.co.z == 1 for v in f.verts)]
    top.select_set(True)
    bmesh.update_edit_mesh(C.edit_object.data, destructive=False)
    operation('CREATE')
    (token, label, domain), = component_sets.rows(C)
    assert (label, domain) == (LABEL, 'FACE')
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (True, False, False)
    for v in mesh().verts:
        if v.co.x == v.co.y == -1:
            v.select_set(True)
    bmesh.update_edit_mesh(C.edit_object.data, destructive=False)
    assert sum(v.select for v in mesh().verts) == 2
    if GUI:
        panel('INSPECT', token)
        inspector(token, 1)
        assert bpy.ops.ed.undo_push(message='Before cleanup fault') == {'FINISHED'}
    return token


def exercise(action, committed):
    token = prepare()
    before = snapshot()
    assert before['layers']
    calls = []

    def fail_replace(changes):
        (obj, key, value), = changes
        assert obj == C.edit_object and key == component_sets.DIRECTORY and value != before['raw']
        assert getattr(obj, key) == before['raw']
        if action == 'UPDATE':
            assert layers().keys() > before['layers'].keys()
        calls.append('replace')
        raise RuntimeError('Injected before directory write')

    def fail_remove(bm, names):
        assert C.edit_object.axismeld_component_sets != before['raw']
        assert names and set(names) <= before['layers'].keys()
        calls.append('remove')
        raise RuntimeError('Injected after directory write')

    fault = ((component_evidence, 'remove', fail_remove) if committed else
             (set_management, 'replace', fail_replace))
    with patch.object(*fault):
        operation(action, token, 'FINISHED' if committed else 'CANCELLED')
    print('CLEANUP_INJECTION', action, calls, flush=True)
    assert calls == ['remove' if committed else 'replace']
    after = snapshot()
    if not committed:
        assert after == before, (after, before)
        inspector(token, 1)
    else:
        assert after['raw'] != before['raw']
        assert before['layers'].items() <= after['layers'].items()
        assert before['selected'] == after['selected'] and before['mode'] == after['mode']
        if action == 'DELETE':
            assert after['rows'] == [] and after['layers'] == before['layers']
            inspector('', 0)
        else:
            (updated, label, domain), = after['rows']
            assert updated != token and (label, domain) == (LABEL, 'POINT')
            indices = component_sets.members(C, updated)[C.edit_object]['POINT']
            assert set(indices) == {v.index for v in mesh().verts if v.select}
            inspector(updated, 2)
    return before, after


def settle(n=6):
    for _ in range(n):
        yield


def suite():
    def override():
        if not GUI:
            return nullcontext()
        return C.temp_override(window=window, area=area, region=region)

    if GUI:
        window = C.window
        area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in area.regions if r.type == 'WINDOW')
        window.event_simulate(type='MOUSEMOVE', value='NOTHING', x=region.x + region.width // 2,
                              y=region.y + region.height // 2)
        yield from settle()
        with override():
            panel('OPEN')
        yield from settle(15)
    for committed in (False, True):
        for action in ('UPDATE', 'DELETE'):
            with override():
                before, after = exercise(action, committed)
            if GUI and committed:
                yield from settle()
                for op, expected in ((bpy.ops.ed.undo, before), (bpy.ops.ed.redo, after)):
                    with override():
                        assert op() == {'FINISHED'}
                    yield from settle()
                    with override():
                        actual = snapshot()
                        assert actual == expected, (action, op.idname(), actual, expected)
            print('CLEANUP_CASE', action, 'post' if committed else 'pre', flush=True)


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('CLEANUP_PASS gui', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


if GUI:
    steps = suite()
    bpy.app.timers.register(tick, first_interval=.9)
else:
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    bpy.utils.keyconfig_set(str(preset))
    list(suite())
    print('CLEANUP_PASS background', flush=True)
