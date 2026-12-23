# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare non-modal loop cuts without a region against a 3D region in background mode."""
import argparse
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stock', action='store_true', help='Only run native mesh tests without AxisMeld sets')
    args = parser.parse_args()
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env['AXISMELD_LOOPCUT_STOCK'] = str(int(args.stock))
    command = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--threads', '1', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    with log.open('xb') as stream:
        process = subprocess.run(command, env=env, cwd=root, stdout=stream, stderr=subprocess.STDOUT, timeout=120)
    data = log.read_bytes()
    sys.stdout.buffer.write(data)
    cases = data.count(b'LOOPCUT_CASE ')
    report = dict(binarySha256=hashlib.sha256(binary.read_bytes()).hexdigest(), returncode=process.returncode,
                  stock=args.stock, cases=cases, passed=False)
    if (not process.returncode and cases == (4 if args.stock else 8) and b'LOOPCUT_PASS' in data and
            b'Traceback' not in data and b'Not freed memory blocks' not in data):
        report['checks'] = json.loads((root / 'checks.json').read_text(encoding='utf8'))
        report['passed'] = len(report['checks']) == cases
    (root / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    if not report['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
STOCK = os.environ['AXISMELD_LOOPCUT_STOCK'] == '1'
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
DOMAINS = ('POINT', 'EDGE', 'FACE')
CORNERS = ((-1, -1), (1, -1), (1, 1), (-1, 1))
if not STOCK:
    from axismeld import component_sets, menubar_runtime
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    bpy.utils.keyconfig_set(str(preset))


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def ring(points):
    points = tuple(points)
    return min(seq[i:] + seq[:i] for seq in (points, points[::-1]) for i in range(len(points)))


def coords(item):
    verts = (item,) if isinstance(item, bmesh.types.BMVert) else item.verts
    return ring(tuple(round(c, 6) for c in v.co) for v in verts)


def geometry(selected=False):
    bm = mesh()
    return tuple(sorted(coords(e) for e in seq if not selected or e.select)
                 for seq in (bm.verts, bm.edges, bm.faces))


def expected(cuts):
    # Sweep the square cross-section along X; include both end caps.
    xs = [-1 + i * 2 / (cuts + 1) for i in range(cuts + 2)]
    sections = [[(x, y, z) for y, z in CORNERS] for x in xs]
    points = [(v,) for section in sections for v in section]
    edges = []
    faces = [ring(sections[0]), ring(sections[-1])]
    for section in sections:
        edges.extend(ring((section[i], section[i - 1])) for i in range(4))
    for a, b in zip(sections, sections[1:]):
        edges.extend(ring((a[i], b[i])) for i in range(4))
        faces.extend(ring((a[i], b[i], b[i - 1], a[i - 1])) for i in range(4))
    return tuple(sorted(seq) for seq in (points, edges, faces))


def members(shape):
    return ([((1, 1, 1),)],
            [e for e in shape[1] if all(y == z == 1 for _, y, z in e)],
            [f for f in shape[2] if all(z == 1 for _, _, z in f)])


def pick(index):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = tuple(i == index for i in range(3))
    bm = mesh()
    bm.select_history.clear()
    bm.faces.active = None
    seq = (bm.verts, bm.edges, bm.faces)[index]
    seq.index_update()
    wanted, = members(expected(0))[index]
    item, = [e for e in seq if coords(e) == wanted]
    item.select_set(True)
    bm.select_history.add(item)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)
    return item.index


def set_action(action, **kwargs):
    result = bpy.ops.mesh.axismeld_component_set(action=action, source=menubar_runtime.source_token(C), **kwargs)
    assert result == {'FINISHED'}, (action, kwargs, result)


def tracking():
    bm = mesh()
    values = {}
    for seq, store in ((bm.verts, bm.verts.layers.float_vector), (bm.edges, bm.edges.layers.int),
                       (bm.faces, bm.faces.layers.int)):
        for name in store.keys():
            if name.startswith('.axm_'):
                values[name] = [tuple(e[store[name]]) if isinstance(e, bmesh.types.BMVert)
                                else e[store[name]] for e in seq]
    return getattr(C.edit_object, 'axismeld_component_sets', ''), values


def state():
    bm = mesh()
    return (geometry(), geometry(True), tuple(C.tool_settings.mesh_select_mode), tracking(),
            [coords(e) for e in bm.select_history], coords(bm.faces.active) if bm.faces.active else None)


def trial(cuts, marked, explicit):
    assert bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 0)) == {'FINISHED'}
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert len(C.objects_in_mode) == 1 and geometry() == expected(0)
    if marked:
        for i, domain in enumerate(DOMAINS):
            pick(i)
            set_action('CREATE', name=domain)
        assert len(component_sets.rows(C)) == 3
    edge_index = pick(1)
    before = state()
    assert bool(before[3][0]) == marked and bool(before[3][1]) == marked

    # No area or region override, including during the operator call, on the default path.
    context = nullcontext()
    if explicit:
        area = next(a for a in C.window.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in area.regions if r.type == 'WINDOW')
        context = C.temp_override(window=C.window, area=area, region=region)
    with context:
        if explicit:
            assert C.area.type == 'VIEW_3D' and C.region.type == 'WINDOW'
        else:
            assert C.area is None and C.region is None, (C.area, C.region)
        invalid = ((0, -1), (0, len(mesh().edges)), (-1, edge_index), (1, edge_index))
        for obj, edge in invalid:
            result = bpy.ops.mesh.loopcut('EXEC_DEFAULT', object_index=obj, edge_index=edge, number_cuts=cuts)
            assert result == {'CANCELLED'} and state() == before, (obj, edge, result)
        print('LOOPCUT_START', cuts, marked, explicit, edge_index, flush=True)
        result = bpy.ops.mesh.loopcut('EXEC_DEFAULT', object_index=0, edge_index=edge_index, number_cuts=cuts)
        assert result == {'FINISHED'}, result
    shape = expected(cuts)
    result = geometry(), geometry(True), tuple(C.tool_settings.mesh_select_mode)
    assert result[0] == shape, (cuts, result[0], shape)
    assert tracking()[0] == before[3][0]
    if marked:
        assert set(tracking()[1]) == set(before[3][1])
        wanted = members(shape)
        by_domain = {domain: token for token, _, domain in component_sets.rows(C)}
        for i, domain in enumerate(DOMAINS):
            assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
            set_action('SELECT', token=by_domain[domain])
            assert tuple(C.tool_settings.mesh_select_mode) == tuple(j == i for j in range(3))
            assert geometry(True)[i] == wanted[i] and len(wanted[i]) == (cuts + 1 if i else 1)
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    return result


print('LOOPCUT_BINARY', bpy.app.version_string, flush=True)
checks = []
for cuts in (1, 3):
    baseline = None
    for marked in ((False,) if STOCK else (False, True)):
        for explicit in (True, False):
            result = trial(cuts, marked, explicit)
            if baseline is None:
                baseline = result
            assert result == baseline, (cuts, marked, explicit)
            checks.append(dict(cuts=cuts, marked=marked, explicit=explicit, rejected=4,
                               geometry=list(map(len, result[0])), selection=list(map(len, result[1])),
                               mode=result[2]))
            print('LOOPCUT_CASE', checks[-1], flush=True)
            (ROOT / 'checks.json').write_text(json.dumps(checks, indent=2), encoding='utf8')
print('LOOPCUT_PASS', flush=True)
