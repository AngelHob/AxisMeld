# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Repeated component set edits, recall and undo on one private Windows desktop."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import traceback


def launch():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--rounds', type=int, default=120)
    args = parser.parse_args()
    if sys.platform != 'win32' or args.rounds < 100:
        parser.error('Windows and at least 100 rounds required')
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env['AXISMELD_COMPONENT_ROUNDS'] = str(args.rounds)
    command = [str(binary), '--offline-mode', '--disable-autoexec', '--window-border',
               '--window-geometry', '70', '70', '1440', '900', '--python-exit-code', '1',
               '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    start = time.perf_counter()
    try:
        result = run_private(command, env, log, timeout=60 + args.rounds * 3)
    except (RuntimeError, OSError) as error:
        result = {'error': str(error)}
    result['processSeconds'] = round(time.perf_counter() - start, 3)
    result['binarySha256'] = hashlib.sha256(binary.read_bytes()).hexdigest()
    data = log.read_bytes() if log.exists() else b''
    samples = root / 'samples.jsonl'
    completed = []
    if samples.exists():
        for line in samples.read_text(encoding='utf8').splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                result['error'] = 'Incomplete sample'
                break
            completed.append(row)
    result.update(rounds=len(completed), requested=args.rounds,
                  elapsedSeconds=completed[-1]['elapsedSeconds'] if completed else None)
    result['passed'] = ('error' not in result and result.get('returncode') == 0 and
                        result.get('foreground') == 0 and result.get('samples', 0) > 0 and
                        [s['round'] for s in completed] == list(range(1, args.rounds + 1)) and
                        b'AXISMELD_COMPONENT_CYCLES_PASS' in data and
                        b'Traceback' not in data and b'Not freed memory blocks' not in data)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(data)
    print(result)
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy
from axismeld import component_sets, menubar_runtime
from bl_ui import space_axismeld_menubar as bar

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ROUNDS = int(os.environ['AXISMELD_COMPONENT_ROUNDS'])
DOMAINS = ('POINT', 'EDGE', 'FACE')
assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'] and not bpy.app.background
assert not bpy.app.online_access and not bpy.data.filepath and ROUNDS >= 100
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True


def mode(domain):
    return tuple(key == domain for key in DOMAINS)


def expected(domain, side):
    # A corner, a vertical edge or a horizontal face, independent of element indices.
    return sorted((x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)
                  if {'POINT': x == y == z == side, 'EDGE': x == y == side, 'FACE': z == side}[domain])


def pick(domain, side):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = mode(domain)
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    coords = expected(domain, side)
    seq = (bm.verts, bm.edges, bm.faces)[DOMAINS.index(domain)]
    for elem in seq:
        vertices = (elem,) if domain == 'POINT' else elem.verts
        if sorted(tuple(v.co) for v in vertices) == coords:
            elem.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)
    check_selection(domain, side)


def check_selection(domain, side):
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    assert tuple(C.tool_settings.mesh_select_mode) == mode(domain)
    assert sorted(tuple(v.co) for v in bm.verts if v.select) == expected(domain, side)
    assert sum(e.select for e in bm.edges) == {'POINT': 0, 'EDGE': 1, 'FACE': 4}[domain]
    assert sum(f.select for f in bm.faces) == int(domain == 'FACE')


def snapshot():
    assert C.mode == 'EDIT_MESH'
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    assert (len(bm.verts), len(bm.edges), len(bm.faces)) == (8, 12, 6)
    selection = (tuple(C.tool_settings.mesh_select_mode),
                 *(tuple(e.select for e in seq) for seq in (bm.verts, bm.edges, bm.faces)))
    layers = {}
    for seq, store in ((bm.verts, bm.verts.layers.float_vector),
                       (bm.edges, bm.edges.layers.int), (bm.faces, bm.faces.layers.int)):
        for name in store.keys():
            if name.startswith('.axm_'):
                layer = store[name]
                layers[name] = tuple(tuple(e[layer]) if isinstance(e, bmesh.types.BMVert) else e[layer]
                                     for e in seq)
    return selection, C.edit_object.axismeld_component_sets, tuple(component_sets.rows(C)), layers


def step(verb, token='', name=''):
    before = snapshot()
    assert bpy.ops.ed.undo_push(message='Before ' + verb) == {'FINISHED'}
    result = bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', True, source=menubar_runtime.source_token(C),
                                           action=verb, token=token, name=name)
    assert result == {'FINISHED'}, (verb, result)
    after = snapshot()
    assert before != after, verb
    if verb == 'SELECT':
        assert before[1:] == after[1:]
    else:
        assert before[0] == after[0]
    yield
    for op, state in ((bpy.ops.ed.undo, before), (bpy.ops.ed.redo, after)):
        assert op() == {'FINISHED'}
        yield
        actual = snapshot()
        assert actual == state, (verb, op.idname(), actual, state)
    return after


def record(state, name, domain):
    (token, label, kind), = state[2]
    assert (label, kind) == (name, domain)
    suffixes = ['p', 'w'] if domain == 'POINT' else ['p', 'w', domain[0].lower()]
    assert sorted(state[3][f'.axm_{token}_w']) == list(range(1, 7))
    assert set(state[3]) == {f'.axm_{token}_{suffix}' for suffix in suffixes}
    return token


def suite():
    assert bar.enabled(C)
    assert bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 0)) == {'FINISHED'}
    uid = C.active_object.session_uid
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    start = time.perf_counter()
    with (ROOT / 'samples.jsonl').open('x', encoding='utf8', buffering=1) as stream:
        for i in range(ROUNDS):
            began = time.perf_counter()
            domain, updated = DOMAINS[i % 3], DOMAINS[(i + 1) % 3]
            name = f'集 {i + 1}'
            pick(domain, 1)
            state = yield from step('CREATE', name='Start')
            token = record(state, 'Start', domain)
            pick(updated, -1)
            yield from step('SELECT', token)
            check_selection(domain, 1)
            state = yield from step('RENAME', token, name)
            assert record(state, name, domain) == token
            pick(updated, -1)
            state = yield from step('UPDATE', token)
            new = record(state, name, updated)
            assert new != token
            pick(domain, 1)
            yield from step('SELECT', new)
            check_selection(updated, -1)
            state = yield from step('DELETE', new)
            assert not any(state[1:])
            check_selection(updated, -1)
            assert C.edit_object.session_uid == uid
            if (i + 1) % 12 == 0 or i + 1 == ROUNDS:
                assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
                assert not any(k.startswith('.axm_') for k in C.active_object.data.attributes.keys())
                assert not C.active_object.axismeld_component_sets
                assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
                check_selection(updated, -1)
                yield
            now = time.perf_counter()
            sample = {'round': i + 1, 'from': domain, 'to': updated, 'seconds': round(now - began, 6),
                      'elapsedSeconds': round(now - start, 6)}
            print(json.dumps(sample), file=stream)
            if (i + 1) % 12 == 0:
                print('COMPONENT_CYCLE', sample, flush=True)


steps = suite()


def tick():
    try:
        window = C.window
        area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with C.temp_override(window=window, area=area, region=region):
            next(steps)
        return .01
    except StopIteration:
        print('AXISMELD_COMPONENT_CYCLES_PASS', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=.9)
