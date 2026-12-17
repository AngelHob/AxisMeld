# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native AxisMeld PATCH and independent Maya audit of trusted component-panel seeds."""
import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import shutil
import sys
from uuid import UUID


SCRIPT = Path(__file__).resolve()
ROLE = 'bookmarkModelView'
FORMATS = {'ma': 'mayaAscii', 'mb': 'mayaBinary'}
DELTA_CM = 12.5


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False), encoding='utf8')


def digest(path):
    with path.open('rb') as stream:
        return sha256_stream(stream)


def sha256_stream(stream):
    h = sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
        h.update(chunk)
    return h.hexdigest()


def panel_evidence(seed, formats):
    """Use observed deltas, never derive the saved face list from an input edge or vertex."""
    result = seed / 'result.json'
    assert result.is_file() and not result.is_symlink()
    data = read(result)
    assert data['components'] == 'observed'
    groups, inputs = {}, {}
    for case, segment in (('face', 'f'), ('edge', 'e'), ('point', 'vtx')):
        row = data['cases'][case]
        before = row['before']
        assert before['bookmarks'] == groups and row['bookmarkEnabled']
        selected, = before['selection']
        assert re.fullmatch(r'\|Patch\.' + segment + r'\[\d+\]', selected), selected
        saved = row['saved']['bookmarks']
        name, = saved.keys() - groups.keys()
        assert all(saved[k] == v for k, v in groups.items())
        item = saved[name]
        faces = item['members']
        assert faces == row['on']['panels'][data['primary']]['members']
        assert faces and faces == sorted(set(faces))
        assert all(re.fullmatch(r'\|Patch\.f\[\d+\]', f) for f in faces)
        groups[name] = item
        inputs[case] = dict(selection=selected, node=name, faces=faces)
    assert groups == data['saved'] and len({UUID(x['uuid']) for x in groups.values()}) == 3
    checksums = {'result.json': digest(result)}
    for ext in formats:
        old = data['reopened'][ext]
        source = seed / ('patch.' + ext)
        assert source.is_file() and not source.is_symlink()
        assert old['groups'] == groups and digest(source) == old['sha256'], source
        checksums[source.name] = old['sha256']
    return dict(inputs=inputs, groups=groups, sha256=checksums)


def axis(folder, ext, evidence):
    import bpy
    from axismeld import quick_sets, view_isolation
    from axismeld.exchange import direct, native_scene

    ctx = bpy.context
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(Path.cwd())
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(Path.cwd())
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    ctx.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    source, target = folder / ('source.' + ext), folder / ('changed.' + ext)
    checksum = evidence['sha256']['patch.' + ext]
    assert digest(source) == checksum and not os.path.lexists(target)
    # Exercise the compatibility path even on a newer host. The native capability
    # is only queried when dispatching READ. The real write and reopen stay enabled.
    from unittest.mock import patch
    from axismeld import face_bookmarks
    with patch.object(face_bookmarks, 'available', return_value=False):
        info = native_scene.load(ctx, source)
    assert not info.get('face_bookmarks'), info
    dump(Path('import.json'), info)
    assert info['objects'] == 2 and not info['isolate_sets'] and not info['quick_sets'], info
    assert not view_isolation.bookmarks(ctx.scene) and not quick_sets.rows(ctx.scene)
    assert set(ctx.scene.objects.keys()) == {'Patch', 'Control'}
    for name in evidence['groups']:
        assert '[isolateSets:OBJECT_ONLY] ' + name in info['warnings'], info
    bindings = {}
    for obj in ctx.scene.objects:
        receipt = direct.source_tag(obj[direct.TAG])
        assert obj.type == 'MESH' and receipt and receipt['sha'] == checksum
        assert Path(receipt['source']).resolve() == source
        assert receipt['id'].endswith(':|' + obj.name)
        bindings[obj.name] = receipt['id']
    obj = ctx.scene.objects['Patch']
    units = ctx.scene.unit_settings
    scale = 1.0 if units.system == 'NONE' else units.scale_length
    obj.location.x += DELTA_CM / (100.0 * scale)
    ctx.view_layer.update()
    saved = native_scene.save(ctx, target, selected=False, patch=True)
    dump(Path('export.json'), saved)
    assert saved['patched'] == 1 and not saved.get('copied'), saved
    assert saved['quick_sets'] == saved['isolate_sets'] == 0
    assert digest(source) == checksum and digest(target) != checksum
    return dict(loaded=info, saved=saved, bindings=bindings, output=digest(target))


def snapshot(c, om, expected):
    """Read Maya nodes and expanded native set members, without AxisMeld's set reader."""
    groups = {}
    for node in c.ls(exactType='objectSet') or []:
        role = c.sets(node, query=True, text=True)
        if role != ROLE:
            continue
        uid, = c.ls(node, uuid=True)
        members = c.sets(node, query=True) or []
        assert members
        faces = sorted(c.ls(members, long=True, flatten=True) or [])
        groups[node] = dict(uuid=uid, members=faces, role=role)
    assert groups == {name: dict(item, role=ROLE) for name, item in expected.items()}, groups
    meshes = {}
    for name in ('Patch', 'Control'):
        path = '|' + name
        shape, = c.listRelatives(path, shapes=True, noIntermediate=True, fullPath=True)
        transform_id, = c.ls(path, uuid=True)
        shape_id, = c.ls(shape, uuid=True)
        sel = om.MSelectionList()
        sel.add(shape)
        dag = sel.getDagPath(0)
        fn = om.MFnMesh(dag)
        rings = [list(fn.getPolygonVertices(i)) for i in range(fn.numPolygons)]
        points = [[p.x, p.y, p.z] for p in fn.getPoints(om.MSpace.kObject)]
        meshes[name] = dict(uuid=transform_id, shape=shape, shape_uuid=shape_id,
                            matrix_cm=list(dag.inclusiveMatrix()), faces=rings, points=points)
    assert len(meshes['Patch']['faces']) == 15 and len(meshes['Patch']['points']) == 24
    return dict(groups=groups, meshes=meshes)


def audit(folder, ext, evidence):
    import maya.standalone
    maya.standalone.initialize(name='python')
    try:
        import maya.cmds as c
        import maya.api.OpenMaya as om

        assert c.about(batch=True) and c.about(apiVersion=True) == 20260200
        assert Path(c.internalVar(userAppDir=True)).resolve() == Path.cwd() / 'MAYA_APP_DIR'
        assert not any(c.pluginInfo(p, query=True, autoload=True)
                       for p in c.pluginInfo(query=True, listPlugins=True) or [])
        snapshots = {}
        for case in ('source', 'changed'):
            path = folder / (case + '.' + ext)
            c.file(new=True, force=True, executeScriptNodes=False)
            assert not any(c.sets(node, query=True, text=True) == ROLE for node in c.ls(exactType='objectSet') or [])
            c.file(path.as_posix(), open=True, force=True, type=FORMATS[ext], prompt=False,
                   executeScriptNodes=False, loadReferenceDepth='none')
            assert Path(c.file(query=True, sceneName=True)).resolve() == path
            snapshots[case] = snapshot(c, om, evidence['groups'])
            dump(Path(case + '.json'), snapshots[case])
        for name, old in snapshots['source']['meshes'].items():
            current = snapshots['changed']['meshes'][name]
            for key in ('uuid', 'shape', 'shape_uuid', 'faces'):
                assert current[key] == old[key], (name, key)
            assert len(current['points']) == len(old['points'])
            for a, b in zip(current['points'], old['points']):
                assert all(abs(x - y) < 1e-6 for x, y in zip(a, b)), (name, a, b)
            matrix = old['matrix_cm'].copy()
            if name == 'Patch':
                matrix[12] += DELTA_CM
            assert len(matrix) == len(current['matrix_cm']) == 16
            assert all(math.isclose(a, b, rel_tol=0, abs_tol=1e-6)
                       for a, b in zip(matrix, current['matrix_cm'])), (name, matrix, current['matrix_cm'])
        return snapshots
    finally:
        maya.standalone.uninitialize()


def run_format(args, root, ext, evidence, report):
    from axismeld_exchange_roundtrip import environment
    from axismeld_monitor_runner import run_private

    folder = root / ext
    folder.mkdir()
    source = folder / ('source.' + ext)
    target = folder / ('changed.' + ext)
    checksums = evidence['sha256']
    checksum = checksums['patch.' + ext]
    with (args.seed / ('patch.' + ext)).open('rb') as src, source.open('xb') as out:
        shutil.copyfileobj(src, out)
    assert digest(source) == checksum
    dump(folder / 'evidence.json', evidence)
    stages = report['formats'][ext] = {}
    for stage in ('axis', 'audit'):
        work = folder / stage
        work.mkdir()
        log = work / 'events.log'
        standalone = stage == 'audit'
        if standalone:
            assert digest(target) == stages['axis']['checks']['output']
            local = work / 'check.py'
            shutil.copyfile(SCRIPT, local)
            cmd = [str(args.mayapy), '-B', str(local), '--maya']
        else:
            cmd = [str(args.blender), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
                   '--threads', '2', '--python-exit-code', '1', '--python', str(SCRIPT), '--', 'axis']
        print(ext, stage, log, flush=True)
        env = environment(work, args.mayapy, standalone)
        try:
            status = stages[stage] = run_private(cmd, env, log, timeout=600)
        finally:
            stages['source_intact'] = (digest(source) == checksum and
                                       all(digest(args.seed / k) == v for k, v in checksums.items()))
            dump(root / 'result.json', report)
            assert stages['source_intact'], 'Source checksum changed'
        text = log.read_bytes()
        assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0, log
        assert b'MAYA_BOOKMARK_STAGE_OK' in text and b'Traceback' not in text, log
        assert standalone or (text.rstrip().endswith(b'Blender quit') and b'Not freed memory blocks' not in text), log
        status['checks'] = read(work / 'checks.json')
        assert digest(target) == stages['axis']['checks']['output'] != checksum
        dump(root / 'result.json', report)
    old = stages['audit']['checks']['source']
    assert stages['axis']['checks']['bindings'] == {name: obj['uuid'] + ':|' + name
                                                   for name, obj in old['meshes'].items()}


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=Path, required=True, help='Trusted components panel evidence folder')
    parser.add_argument('--extension', type=lambda value: value.lower().lstrip('.'), choices=FORMATS)
    parser.add_argument('--check-only', action='store_true', help='Only verify panel observations and SHA-256')
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    for key in ('output', 'blender', 'mayapy'):
        parser.add_argument('--' + key, type=Path)
    args = parser.parse_args()
    args.seed = args.seed.resolve(strict=True)
    formats = (args.extension,) if args.extension else tuple(FORMATS)
    evidence = panel_evidence(args.seed, formats)
    print(json.dumps(evidence, indent=2), flush=True)
    if args.check_only:
        return
    if sys.platform != 'win32' or not (args.output and args.blender and args.mayapy):
        parser.error('Windows runs require --output, --blender and --mayapy')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    args.blender = args.blender.resolve(strict=True)
    args.mayapy = args.mayapy.resolve(strict=True)
    assert args.mayapy.name.lower() == 'mayapy.exe'
    root = args.output.resolve()
    assert not any(root.is_relative_to(p) for p in (args.seed, args.blender.parent, args.mayapy.parent,
                                                  fixtures, SCRIPT.parent))
    root.mkdir(parents=True, exist_ok=False)
    report = dict(passed=False, script=digest(SCRIPT), blender=digest(args.blender), mayapy=digest(args.mayapy),
                  evidence=evidence, formats={})
    dump(root / 'result.json', report)
    for ext in formats:
        run_format(args, root, ext, evidence, report)
    report['passed'] = True
    dump(root / 'result.json', report)
    print('MAYA_BOOKMARK_ROUNDTRIP_OK', *formats, flush=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    if 'bpy' in sys.modules or sys.argv[1:] == ['--maya']:
        work = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
        assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
        os.chdir(work)
        folder = work.parent
        assert folder.name in FORMATS
        evidence = read(folder / 'evidence.json')
        if sys.argv[1:] == ['--maya']:
            assert work.name == 'audit'
            checks = audit(folder, folder.name, evidence)
        else:
            assert work.name == 'axis' and sys.argv[-2:] == ['--', 'axis']
            checks = axis(folder, folder.name, evidence)
        dump(work / 'checks.json', checks)
        print('MAYA_BOOKMARK_STAGE_OK', work.name, flush=True)
    else:
        launch()
