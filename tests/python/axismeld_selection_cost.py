# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Background selection checks. Pass -- --scope all|big|small|multi --repeats 3.

Times include Python BMesh wrapper creation and destruction. The requirement
suite shares one fresh menu cache per call. No operator or UI drawing is timed.
"""
import argparse
import gc
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns

import bmesh
import bpy
from axismeld import modeling_adapter as adapter


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
LOG = ROOT / 'events.jsonl'
RESULT = ROOT / 'result.json'
assert not LOG.exists() and not RESULT.exists()
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--scope', choices=('all', 'big', 'small', 'multi'), default='all')
parser.add_argument('--repeats', type=int, choices=range(1, 4), default=3)
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
DOMAINS = ('vertices', 'edges', 'faces')
SIZES = {'big': (400, 250), 'small': (8, 6)}
CASES = ('empty', 'point', 'edge', 'face', 'all', 'hidden', 'hidden-selected',
         'history', 'history-hidden', 'history-deselected')
MULTI = ('point', 'edge', 'face', 'secondary-only', 'secondary-pair')
FLAGS = ('selection', *DOMAINS, *('two_' + d for d in DOMAINS), 'merge_history', 'face_projection')


def event(stage, **fields):
    with LOG.open('a', encoding='utf8') as stream:
        stream.write(json.dumps(dict(stage=stage, **fields), allow_nan=False) + '\n')
    print('SELECTION_COST', stage, fields.get('scope'), fields.get('case'), fields.get('timing', ''), flush=True)


def grid(label):
    x, y = SIZES[label]
    data = bpy.data.meshes.new(label)
    bm = bmesh.new()
    try:
        bmesh.ops.create_grid(bm, x_segments=x - 1, y_segments=y - 1, size=10)
        bm.to_mesh(data)
    finally:
        bm.free()
    assert (len(data.vertices), len(data.edges), len(data.polygons)) == (
        x * y, x * (y - 1) + y * (x - 1), (x - 1) * (y - 1))
    obj = bpy.data.objects.new(label, data)
    C.scene.collection.objects.link(obj)
    return obj


def clear():
    # Explicitly reveal the previous case, including raw script-set hide flags.
    bpy.ops.mesh.reveal(select=False)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}


def setup(objects, case):
    clear()
    slot = 1 if case == 'edge' else 2 if case in ('face', 'hidden', 'hidden-selected', 'secondary-only') else 0
    C.tool_settings.mesh_select_mode = tuple(i == slot for i in range(3))
    if case == 'all':
        assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
    for obj in objects:
        bm = bmesh.from_edit_mesh(obj.data)
        bm.select_history.clear()
        if case in ('empty', 'all') or (case == 'secondary-only' and obj == C.active_object):
            continue
        seq = (bm.verts, bm.edges, bm.faces)[slot]
        seq.ensure_lookup_table()
        count = 1
        if case == 'history' or (case == 'secondary-pair' and obj != C.active_object):
            count = 2
        elif case in ('history-hidden', 'history-deselected'):
            count = 3
        # Leave gaps to avoid selecting a connecting edge in vertex mode.
        for i in range(count):
            seq[3 * i].select_set(True)
        bm.select_flush_mode()
        if case.startswith('history') or case == 'secondary-pair':
            bm.select_history.add(seq[3 * (count - 1)])
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
        if case == 'hidden-selected':
            # Raw .hide retains BM_ELEM_SELECT. Include the downward closure so
            # a single leaked edge or vertex would also enable 'selection'.
            face = seq[0]
            for item in (*face.verts, *face.edges, face):
                assert item.select
                item.hide = True
                assert item.select and item.hide
        elif case == 'history-hidden':
            seq[6].hide = True
        elif case == 'history-deselected':
            seq[6].select = False
    if case == 'hidden':
        assert bpy.ops.mesh.hide(unselected=False) == {'FINISHED'}


def restore_script_flags(objects):
    # Do not pass an intentionally inconsistent selection to the next operator.
    for obj in objects:
        bm = bmesh.from_edit_mesh(obj.data)
        for elements in (bm.verts, bm.edges, bm.faces):
            for item in elements:
                if item.hide:
                    item.hide = False


def reference(obj):
    """Return numbers and plain history fields only. No BMesh survives this frame."""
    data = obj.data
    bm = bmesh.from_edit_mesh(data)
    visible, selected, hidden, sizes = [], [], [], []
    for elements in (bm.verts, bm.edges, bm.faces):
        sizes.append(len(elements))
        chosen = filtered = masked = 0
        for item in elements:
            if item.select:
                chosen += 1
                if not item.hide:
                    filtered += 1
            if item.hide:
                masked += 1
        visible.append(filtered)
        selected.append(chosen)
        hidden.append(masked)
    history = [(type(item).__name__, item.index, item.select, item.hide) for item in bm.select_history]
    current = bm.select_history.active
    valid = isinstance(current, bmesh.types.BMVert) and current.select and not current.hide
    return dict(name=obj.name, size=sizes, visible=tuple(visible), selected=selected, hidden=hidden,
                totals=[data.total_vert_sel, data.total_edge_sel, data.total_face_sel],
                history=history, validHistory=valid, merge=visible[0] >= 2 and valid)


def expected(rows, case):
    by_name = {row['name']: row for row in rows}
    active = by_name[C.active_object.name]
    counts = [row['visible'] for row in rows]
    checks = dict(selection=any(any(c) for c in counts), merge_history=active['merge'], face_projection=False)
    for i, domain in enumerate(DOMAINS):
        checks[domain] = any(c[i] for c in counts)
        checks['two_' + domain] = any(c[i] >= 2 for c in counts)
    for row in rows:
        actual = row['visible']
        if case in ('empty', 'hidden', 'hidden-selected'):
            assert actual == (0, 0, 0)
            if case == 'empty':
                assert not any(row['selected']) and not any(row['hidden'])
            elif case == 'hidden':
                assert row['hidden'][2] == 1 and not any(row['selected'])
            else:
                assert row['selected'] == [4, 4, 1] and row['hidden'] == [4, 4, 1]
        elif case in ('point', 'edge', 'face'):
            assert actual == {'point': (1, 0, 0), 'edge': (2, 1, 0), 'face': (4, 4, 1)}[case]
        elif case == 'all':
            assert actual == tuple(row['size'])
        elif case.startswith('history'):
            assert actual == (2, 0, 0) and row['history']
            assert row['validHistory'] == (case == 'history')
            if case == 'history-hidden':
                assert row['history'][-1][2:] == (True, True)
            elif case == 'history-deselected':
                assert not row['history'][-1][2]
        elif case == 'secondary-only':
            assert actual == ((0, 0, 0) if row is active else (4, 4, 1))
        elif case == 'secondary-pair':
            assert actual == ((1, 0, 0) if row is active else (2, 0, 0))
            assert row['validHistory']
    if case == 'secondary-pair':
        assert checks['two_vertices'] and not checks['merge_history']
    return counts, checks


def menu():
    cache = {}
    return {flag: adapter._requirement(C, flag, cache) for flag in FLAGS}


def measure(fn, wanted):
    # Setup and reference have returned. Neither this frame nor its callers
    # own BMesh elements. The timed call must also release its own wrappers.
    gc.collect()
    elapsed = []
    for _ in range(1 + args.repeats):
        start = perf_counter_ns()
        value = fn()
        elapsed.append((perf_counter_ns() - start) / 1e6)
        assert value == wanted, (value, wanted)
    return dict(firstMs=elapsed[0], repeatMs=elapsed[1:], medianMs=median(elapsed[1:]))


def run(scope, case, objects):
    event('setup', scope=scope, case=case)
    setup(objects, case)
    ordered = list(C.objects_in_mode_unique_data)
    assert C.mode == 'EDIT_MESH' and C.active_object == objects[0]
    assert set(ordered) == set(objects) and set(C.selected_objects) <= set(objects)
    rows = [reference(o) for o in ordered]
    event('reference', scope=scope, case=case, rows=rows)
    counts, checks = expected(rows, case)
    selection = measure(lambda: adapter._mesh_selection(C), counts)
    event('mesh_selection', scope=scope, case=case, timing=selection)
    requirements = measure(menu, checks)
    event('requirements', scope=scope, case=case, timing=requirements, expected=checks)
    assert [reference(o) for o in ordered] == rows
    if case in ('hidden-selected', 'history-hidden'):
        restore_script_flags(objects)
    event('verified', scope=scope, case=case)
    return dict(scope=scope, case=case, rows=rows, requirements=checks,
                meshSelectionMs=selection, requirementSuiteMs=requirements)


assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
C.preferences.use_preferences_save = False
scopes = ('big', 'small', 'multi') if args.scope == 'all' else (args.scope,)
objects = {name: grid(name) for name in SIZES if name in scopes or 'multi' in scopes}
C.view_layer.update()
results = []
event('start', scopes=scopes, repeats=args.repeats)
for scope in scopes:
    owners = list(objects.values()) if scope == 'multi' else [objects[scope]]
    for obj in objects.values():
        obj.select_set(obj in owners)
    C.view_layer.objects.active = owners[0]
    C.view_layer.update()
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    for case in MULTI if scope == 'multi' else CASES:
        results.append(run(scope, case, owners))
    clear()
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
report = dict(passed=True, cases=results, repeats=args.repeats, version=bpy.app.version_string,
              adapter=sha256(Path(adapter.__file__).read_bytes()).hexdigest(),
              script=sha256(Path(__file__).read_bytes()).hexdigest(),
              timing='Milliseconds. First measured call then median of fresh repeats. One new cache per suite.')
with RESULT.open('x', encoding='utf8') as out:
    json.dump(report, out, indent=2, allow_nan=False)
print('SELECTION_COST_OK', len(results), flush=True)
