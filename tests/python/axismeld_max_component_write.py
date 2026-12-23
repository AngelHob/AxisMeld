# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Two private AxisMeld processes. Only use the synthetic visible Twin fixture."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys

SCRIPT = Path(__file__).resolve()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('blender', 'seed', 'output'):
        parser.add_argument('--' + option, type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--bridge-helper', type=Path)
    parser.add_argument('--source-sha256', required=True)
    args = parser.parse_args()
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private, isolated_environment

    exe = args.blender.resolve(strict=True)
    seed = args.seed.resolve(strict=True)
    helper = (args.bridge_helper or fixtures / 'axismeld_max_component_bridge.py').resolve(strict=True)
    source = seed / 'seed/probe.max'
    digest = args.source_sha256.lower()
    if source.resolve(strict=True) != source or hashlib.sha256(source.read_bytes()).hexdigest() != digest:
        raise RuntimeError('Wrong raw sample')
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    statuses = {}
    for step, script in (('bridge', helper), ('patch', SCRIPT)):
        folder = out / step
        folder.mkdir()
        cmd = [str(exe), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--python-exit-code', '1', '--python', str(script), '--', '--seed', str(seed)]
        if step == 'patch':
            cmd.extend(['--bridge-helper', str(helper), '--source-sha256', digest])
        log = folder / 'events.log'
        status = statuses[step] = run_private(cmd, isolated_environment(folder), log, timeout=360)
        if status['returncode'] or status['foreground'] or not status['samples']:
            raise RuntimeError(f'{status}, see {log}')
        if hashlib.sha256(source.read_bytes()).hexdigest() != digest:
            raise RuntimeError('Source changed')
    receipt = json.loads((out / 'patch/updated.json').read_text('utf8'))
    with (out / 'result.json').open('x', encoding='utf8') as f:
        json.dump(dict(passed=True, processes=statuses, receipt=receipt), f, indent=2)
    print('MAX_COMPONENT_WRITE_OK', receipt)


def geometry(owners):
    return {h: (obj.name, tuple(map(tuple, obj.matrix_world)), [tuple(v.co) for v in obj.data.vertices],
                [tuple(e.vertices) for e in obj.data.edges], [tuple(f.vertices) for f in obj.data.polygons])
            for h, obj in owners.items()}


def replace(obj, domain, items):
    import bmesh
    import bpy
    from axismeld import component_sets, menubar_runtime

    c = bpy.context
    token, = [t for t, _, d in component_sets.rows(c) if d == domain
              and list(component_sets.members(c, t)) == [obj]]
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    c.tool_settings.mesh_select_mode = tuple(d == domain for d in ('POINT', 'EDGE', 'FACE'))
    bm = bmesh.from_edit_mesh(obj.data)
    pool = {'POINT': bm.verts, 'EDGE': bm.edges, 'FACE': bm.faces}[domain]
    hits = []
    for entry in pool:
        key = sorted(v.index for v in entry.verts) if domain == 'EDGE' else entry.index
        if key in items:
            entry.select_set(True)
            hits.append(key)
    assert sorted(hits) == items
    bm.select_flush_mode()
    bmesh.update_edit_mesh(obj.data, destructive=False, loop_triangles=False)
    assert bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', action='UPDATE', token=token,
                                         source=menubar_runtime.source_token(c)) == {'FINISHED'}
    return token


def patch():
    import bpy
    from axismeld.exchange import native_scene

    if not __debug__:
        raise RuntimeError('Assertions required')
    parser = argparse.ArgumentParser()
    parser.add_argument('--seed', type=Path, required=True)
    parser.add_argument('--bridge-helper', type=Path, required=True)
    parser.add_argument('--source-sha256', required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    spec = importlib.util.spec_from_file_location('_bridge', args.bridge_helper)
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    c, root = bpy.context, b.ROOT
    assert root.name == 'patch' and bpy.app.background and bpy.app.factory_startup and not bpy.app.online_access
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert not c.preferences.filepaths.use_scripts_auto_execute and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
    assert Path(native_scene.__file__).resolve().is_relative_to(Path(bpy.app.binary_path).resolve().parent)
    c.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    source, digest, handles, expected = b.evidence(args.seed)
    folder = root.parent / 'bridge'
    old = b.read(folder / 'source.json')
    blend, copy = folder / 'local.blend', folder / 'native.max'
    assert old['blend'] == b.sha(blend) and old['source'] == b.sha(copy) == digest == args.source_sha256
    assert bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False) == {'FINISHED'}
    owners, rows = b.inspect(handles, expected)
    assert [list(r) for r in rows] == old['rows'] and expected == old['members']
    before = geometry(owners)
    a, other = handles
    edges = b.read(args.seed / 'result.json')['seed']['observed']['owners'][1]['mesh']['Edge']
    pairs = sorted(sorted(v - 1 for v in edges[i - 1]) for i in (6, 8))
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert set(c.objects_in_mode) == set(owners.values())
    edits = []
    for h, domain, members in ((a, 'POINT', [1, 5]), (other, 'EDGE', pairs), (a, 'FACE', [0])):
        assert expected[h][domain] != members
        token = replace(owners[h], domain, members)
        edits.append(dict(handle=h, domain=domain, token=token, members=members))
        expected[h][domain] = members
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    owners, rows = b.inspect(handles, expected)
    assert geometry(owners) == before
    b.save(root / 'edits.json', dict(edits=edits, rows=rows, members=expected))
    target = root / 'changed.max'
    assert not target.exists()
    report = native_scene.save(c, target, False, True)
    b.save(root / 'patch.json', report)
    assert report['ok'] is True and report['patched'] == 0 and report['max_component_sets'] == 3, report
    assert 'MAX_COMPONENT_UNSUPPORTED' not in json.dumps(report) and not report.get('copied'), report
    assert target.stat().st_size > 0 and b.sha(target) != digest and geometry(owners) == before
    assert old['blend'] == b.sha(blend) and b.sha(source) == b.sha(copy) == digest
    b.save(root / 'updated.json', dict(source=digest, changed=b.sha(target), blend=old['blend']))


if __name__ == '__main__':
    if 'bpy' in sys.modules:
        patch()
    else:
        launch()
