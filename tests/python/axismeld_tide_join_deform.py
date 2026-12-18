# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare a passing Tide07 hose join and an edit-mode duplicate to the animated original."""

import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import sys

SCRIPT = Path(__file__).resolve()
FILES = ('assets/Tide07.blend', 'assets/JoinedReview.blend', 'textures/HullMark.png')
HOSE, REVIEW = 'Flexible hose', 'Tide Join Review'
FRAMES = range(1, 145)
EPS = 1e-5


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('blender', 'seed', 'output'):
        parser.add_argument('--' + key, type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    args = parser.parse_args()
    exe, seed = (p.resolve(strict=True) for p in (args.blender, args.seed))
    fixtures, root = args.fixtures.resolve(strict=True), args.output.resolve()
    if (not __debug__ or sys.platform != 'win32' or os.path.lexists(args.output)
            or any(root.is_relative_to(p) for p in (seed, exe.parent, fixtures, SCRIPT.parent))):
        parser.error('Use Windows with assertions and a fresh independent output directory')
    sys.path.insert(0, str(fixtures))  # Launcher only, never inject product modules into the host.
    from axismeld_join_tide import inventory, read, write
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    passed = read(seed / 'result.json')
    assert passed['passed'] and passed['asset'] == 'hose' and passed['roundtrip']
    assert passed['binary'] == digest(exe) and passed['script'] == digest(fixtures / 'axismeld_join_tide.py')
    first, last = (passed['stages'][name] for name in ('create', 'reopen'))
    assert first['modules'] == last['modules'] and first['review'] == last['review']
    original = read(seed / 'source-before.json')
    assert first['input'] == original[FILES[0]] and first['output'] == last['input']
    expected = original | {FILES[1]: last['input']}
    source, project = seed / 'project', root / 'project'
    assert source.resolve(strict=True) == source and inventory(source) == expected
    root.mkdir(parents=True)
    inputs = {key: expected[key] for key in FILES}
    for key in inputs:
        (project / key).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / key, project / key)
    assert inventory(project) == inputs
    report = dict(binary=passed['binary'], script=digest(SCRIPT), seed=digest(seed / 'result.json'),
                  inputs=inputs, passed=False)
    log = root / 'events.log'
    try:
        cmd = [str(exe), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--threads', '1', '--python-exit-code', '1', '--python', str(SCRIPT)]
        status = report['process'] = run_private(cmd, isolated_environment(root), log, timeout=240)
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-1600:])
        assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0
        assert b'TIDE_DEFORM_OK' in data and data.rstrip().endswith(b'Blender quit')
        assert not any(s in data for s in (b'Traceback', b'Not freed memory blocks', b'BLI_assert failed'))
        checks = report['checks'] = read(root / 'checks.json')
        assert checks['modules'] == last['modules'] and checks['vertices'] == last['review']['counts'][0]
        assert checks['frames'] == len(FRAMES) and max(checks['peak'].values()) <= EPS
        report['complete'] = True
    finally:
        report['unchanged'] = inventory(source) == expected and inventory(project) == inputs
        report['passed'] = bool(report.get('complete') and report['unchanged'] and digest(exe) == report['binary']
                                and digest(SCRIPT) == report['script'])
        write(root / 'result.json', report)
    assert report['passed']


def open_asset(key):
    path = ROOT / 'project' / key
    assert path.resolve(strict=True) == path
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    assert Path(D.filepath).resolve() == path and C.mode == 'OBJECT' and not D.libraries
    assert (C.scene.frame_start, C.scene.frame_end) == (1, 144)
    return D.objects[HOSE]


def check_skin(obj):
    rig = D.objects['RIG_Sub']
    mod, = obj.modifiers
    assert obj.parent == rig and mod.type == 'ARMATURE' and mod.object == rig and mod.show_viewport
    assert mod.use_vertex_groups and not mod.use_deform_preserve_volume


def sample(obj, graph):
    evaluated = obj.evaluated_get(graph)
    vertices = evaluated.data.vertices
    assert len(vertices) == len(obj.data.vertices)
    matrix = evaluated.matrix_world
    points = [tuple(matrix @ v.co) for v in vertices]
    assert all(math.isfinite(x) for point in points for x in point)
    return points, tuple(vertices[-1].co)


def baseline():
    obj = open_asset(FILES[0])
    check_skin(obj)
    assert REVIEW not in D.objects and len(obj.data.vertices) == 132
    mixed = {v.index for v in obj.data.vertices if
             {obj.vertex_groups[g.group].name for g in v.groups if 0 < g.weight < 1} == {'Shoulder', 'Elbow'}}
    assert len(mixed) == 36
    reference, ends = {}, {}
    for frame in FRAMES:
        C.scene.frame_set(frame)
        reference[frame], ends[frame] = sample(obj, C.evaluated_depsgraph_get())
    motion = dict(travel=math.dist(ends[1], ends[96]), home=math.dist(ends[1], ends[144]),
                  mixed=max(math.dist(reference[1][i], reference[96][i]) for i in mixed))
    assert motion['travel'] > .5 and motion['home'] < 1e-4 and motion['mixed'] > EPS, motion
    return reference, mixed, motion


def duplicate(obj):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert set(C.selected_objects) == {obj}
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
    name = 'DeformReview'
    bm = bmesh.from_edit_mesh(obj.data)
    assert name not in obj.data.attributes
    tag = bm.faces.layers.int.new(name)
    for i, face in enumerate(bm.faces):
        face[tag] = 100 + i
    del bm, tag, face
    bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
    obj.data.attributes.active = obj.data.attributes[name]
    C.view_layer.update()
    before = set(D.objects)
    assert bpy.ops.object.axismeld_duplicate_from_edit('EXEC_DEFAULT') == {'FINISHED'}
    C.view_layer.update()
    other, = set(D.objects) - before
    assert C.edit_object == obj and other.data != obj.data and not other.select_get()
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    for target in (other, obj):
        mesh = target.data
        assert mesh.users == 1 and mesh.attributes.active.name == name
        assert [v.value for v in mesh.attributes[name].data] == list(range(100, 100 + len(mesh.polygons)))
    return other


def point_ids(obj):
    attr = obj.data.attributes['ReviewIdPOINT']
    assert (attr.domain, attr.data_type) == ('POINT', 'INT')
    return [v.value for v in attr.data]


def errors(reference, points, ids, mixed, seam):
    deviations = [math.dist(reference[i], xyz) for i, xyz in zip(ids, points, strict=True)]
    worst = max(range(len(ids)), key=deviations.__getitem__)
    return dict(peak=deviations[worst], index=worst, source=ids[worst],
                mixed=max(d for d, i in zip(deviations, ids) if i in mixed),
                seam=max((d for d, i in zip(deviations, ids) if i in seam), default=0.0))


def run():
    assert __debug__ and bpy.app.background and bpy.app.factory_startup and not bpy.app.online_access
    assert not C.preferences.filepaths.use_scripts_auto_execute and not D.filepath
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    for folder in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir):
        assert Path(folder).resolve().is_relative_to(ROOT)
    C.preferences.use_preferences_save = C.preferences.edit.use_global_undo = False
    runtime = Path(bpy.app.binary_path).resolve().parent
    paths = {m.__name__: Path(m.__file__).resolve(strict=True)
             for m in (quick, bookmarks, component_partition, component_join, quick.evidence)}
    assert all(p.is_relative_to(runtime) for p in paths.values())
    reference, mixed, motion = baseline()
    original = open_asset(FILES[1])
    joined = D.objects[REVIEW]
    ids = point_ids(joined)
    other = duplicate(joined)
    assert ids == point_ids(other) == point_ids(joined)
    counts = Counter(ids)
    indices = list(range(len(reference[1])))
    assert sorted(counts) == indices and max(counts.values()) == 2
    seam = {i for i, count in counts.items() if count == 2}
    targets = {'original': (original, indices), 'joined': (joined, ids), 'duplicate': (other, ids)}
    for obj, _ in targets.values():
        check_skin(obj)
    peak = dict.fromkeys(targets, 0.0)
    with (ROOT / 'samples.jsonl').open('x', encoding='utf8') as log:
        for frame in FRAMES:
            C.scene.frame_set(frame)
            graph = C.evaluated_depsgraph_get()
            rows = {}
            for role, (obj, mapping) in targets.items():
                points, _ = sample(obj, graph)
                rows[role] = errors(reference[frame], points, mapping, mixed, seam)
                peak[role] = max(peak[role], rows[role]['peak'])
            print(json.dumps(dict(frame=frame, targets=rows), allow_nan=False), file=log, flush=True)
    checks = dict(frames=len(FRAMES), vertices=len(ids), seam=sorted(seam), mixed=sorted(mixed),
                  peak=peak, motion=motion, modules={key: digest(path) for key, path in paths.items()})
    (ROOT / 'checks.json').write_text(json.dumps(checks, indent=2, allow_nan=False), encoding='utf8')
    assert max(peak.values()) <= EPS, peak
    print('TIDE_DEFORM_OK', peak, flush=True)


if __name__ == '__main__':
    if 'bpy' in sys.modules:
        import bpy
        import bmesh
        from axismeld import component_sets as quick, face_bookmarks as bookmarks, component_partition, component_join

        C, D = bpy.context, bpy.data
        ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
        run()
    else:
        launch()
