# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Serial installed AxisMeld/Maya quick-set round trips on the synthetic two-box seeds."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

SCRIPT = Path(__file__).resolve()
STAGES = ('load', 'edit', 'patch', 'changed', 'partial', 'new', 'audit')
BOXES = ('BoxA', 'BoxB')
RENAMED = {'Whole': 'WholeUpdated', 'Parts': 'PartsUpdated'}
ADDED = {'partial': ('PickA', 'BoxA'), 'new': ('PickB', 'BoxB')}
KEEP = ('User', 'Plain', 'Unsupported', 'Mixed', 'Special')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def dump(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf8')


def environment(work, mayapy, audit):
    from axismeld_test_environment import isolated_environment

    env = {k: v for k, v in isolated_environment(work).items()
           if not k.upper().startswith(('MAYA_', 'PYTHON', 'AXISMELD_'))}
    env.update(AXISMELD_TEST_ROOT=str(work), AXISMELD_MAYAPY=str(mayapy),
               PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
               MAYA_SKIP_USERSETUP_PY='1', MAYA_NO_INITIAL_AUTOLOAD_MT='1',
               MAYA_DISABLE_CIP='1', MAYA_DISABLE_ADP='1', MAYA_NO_HOME='1',
               OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1')
    if audit:
        for key in ('MAYA_APP_DIR', 'MAYA_PROJECT', 'MAYA_SCRIPT_PATH', 'MAYA_MODULE_PATH', 'MAYA_PLUG_IN_PATH'):
            path = work / key
            path.mkdir()
            env[key] = str(path)
        prefs = work / 'MAYA_APP_DIR/2026/prefs'
        prefs.mkdir(parents=True)
        (prefs / 'pluginPrefs.mel').write_text('// no plug-ins', encoding='ascii')
        (work / 'MAYA_SCRIPT_PATH/userSetup.mel').write_text('// empty startup', encoding='ascii')
        env.update(PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
    return env


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('blender', 'mayapy', 'seed', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--extension', type=lambda text: text.lower().lstrip('.'), choices=('ma', 'mb'))
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private

    blender, mayapy, seed = (p.resolve(strict=True) for p in (args.blender, args.mayapy, args.seed))
    root = args.output.resolve()
    assert sys.platform == 'win32' and mayapy.name.lower() == 'mayapy.exe'
    assert not any(root.is_relative_to(path) for path in (blender.parent, mayapy.parent, seed))
    root.mkdir(parents=True)
    reference = read(seed / 'result.json')['files']
    synthetic = read(seed / 'seed/catalog.json')
    assert set(synthetic) == set(KEEP) | set(RENAMED)
    assert sorted(synthetic['Parts']['items']) == ['BoxA.e[2]', 'BoxA.vtx[3]', 'BoxB.f[1]']
    assert sorted(synthetic['Whole']['items']) == list(BOXES)
    result = dict(passed=False, script=digest(SCRIPT), blender=digest(blender), mayapy=digest(mayapy), formats={})
    for ext in (args.extension,) if args.extension else ('ma', 'mb'):
        folder = root / ext
        folder.mkdir()
        path = seed / ('seed.' + ext)
        checksum = reference[path.name]
        assert not path.is_symlink() and digest(path) == checksum
        source = folder / path.name
        shutil.copyfile(path, source)
        dump(folder / 'catalog.json', synthetic)
        current = result['formats'][ext] = dict(source=checksum, stages={})
        for stage in STAGES:
            work = folder / stage
            work.mkdir()
            log = work / 'events.log'
            audit = stage == 'audit'
            if audit:
                local = work / 'check.py'
                shutil.copyfile(SCRIPT, local)
                cmd = [str(mayapy), '-B', str(local), '--audit']
            else:
                cmd = [str(blender), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
                       '--threads', '2', '--python-exit-code', '1', '--python', str(SCRIPT), '--', stage]
            print(ext, stage, str(log), flush=True)
            status = run_private(cmd, environment(work, mayapy, audit), log, timeout=600)
            current['stages'][stage] = status
            dump(root / 'result.json', result)
            assert digest(path) == digest(source) == checksum
            text = log.read_bytes()
            assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0, log
            assert b'ROUNDTRIP_OK' in text and b'Traceback' not in text, log
            assert audit or (text.rstrip().endswith(b'Blender quit') and b'Not freed memory blocks' not in text), log
            status['result'] = read(work / 'checks.json')
        current['files'] = {p.name: digest(p) for p in folder.iterdir() if p.suffix in {'.blend', '.' + ext}}
        assert current['files']['same.' + ext] == current['files']['excluded.' + ext] == checksum
        assert all(current['files'][k + '.' + ext] != checksum for k in ('changed', 'partial', 'new'))
        dump(root / 'result.json', result)
    result['passed'] = True
    dump(root / 'result.json', result)


def audit(work, root, ext):
    """Ask Maya directly; do not call the transfer reader for this oracle."""
    import maya.standalone
    maya.standalone.initialize(name='python')
    try:
        import maya.cmds as c
        import maya.api.OpenMaya as om

        assert c.about(batch=True) and c.about(apiVersion=True) == 20260200
        assert Path(c.internalVar(userAppDir=True)).resolve() == work / 'MAYA_APP_DIR'
        assert not any(c.pluginInfo(p, query=True, autoload=True) for p in c.pluginInfo(query=True, listPlugins=True) or [])
        catalog = read(root / 'catalog.json')
        expected = {k: dict(v, items=sorted(v['items'] or [])) for k, v in catalog.items()}
        records = {}
        for case in ('seed', 'changed', 'partial', 'new'):
            path = root / (case + '.' + ext)
            original = digest(path)
            c.file(new=True, force=True, executeScriptNodes=False)
            c.file(path.as_posix(), open=True, force=True, type='mayaAscii' if ext == 'ma' else 'mayaBinary',
                   executeScriptNodes=False, prompt=False)
            geometry = {}
            for box in BOXES:
                selection = om.MSelectionList()
                selection.add('|' + box)
                shape = selection.getDagPath(0)
                shape.extendToShape()
                mesh = om.MFnMesh(shape)
                assert sorted(mesh.getEdgeVertices(2)) == [4, 5]
                geometry[box] = dict(uuid=c.ls(box, uuid=True)[0], points=[list(p) for p in mesh.getPoints()],
                                     faces=[list(mesh.getPolygonVertices(i)) for i in range(mesh.numPolygons)])
            names = {node for node in c.ls(exactType='objectSet') or []
                     if c.sets(node, query=True, text=True) == 'gCharacterSet'}
            targets = dict(expected)
            if case == 'changed':
                for old, new in RENAMED.items():
                    targets[new] = targets.pop(old)
                    assert not c.objExists(old)
                targets['WholeUpdated'] = dict(targets['WholeUpdated'], items=['BoxA'])
            if case in ADDED:
                name, box = ADDED[case]
                targets[name] = dict(type='objectSet', text='gCharacterSet', items=[box])
            assert names == {k for k, v in targets.items() if v['type'] == 'objectSet' and v['text'] == 'gCharacterSet'}, names
            actual = {k: dict(type=c.nodeType(k), text=c.sets(k, query=True, text=True),
                              items=sorted(c.sets(k, query=True) or [])) for k in targets}
            assert actual == targets, (case, actual, targets)
            ids = {k: c.ls(k, uuid=True)[0] for k in targets}
            assert len(set(ids.values())) == len(ids)
            if case != 'seed':
                assert records['seed']['geometry'] == geometry
                for name, uid in records['seed']['ids'].items():
                    dest = RENAMED.get(name, name) if case == 'changed' else name
                    assert ids[dest] == uid, (case, dest, ids[dest], uid)
            assert digest(path) == original
            records[case] = dict(ids=ids, geometry=geometry, members=actual, sha=original)
        return records
    finally:
        maya.standalone.uninitialize()


def blender(work, root, ext, stage):
    import bpy
    import bmesh
    from axismeld import component_sets, quick_sets
    from axismeld.exchange import native_scene

    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(work)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(work)
    ctx = bpy.context
    ctx.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    source = root / ('seed.' + ext)
    checksum = digest(source)
    result = {}

    def select(names):
        for obj in ctx.scene.objects:
            obj.select_set(obj.name in names)
        ctx.view_layer.objects.active = ctx.scene.objects[names[0]]
        assert sorted(o.name for o in ctx.selected_objects) == sorted(names)

    def check(case):
        assert set(ctx.scene.objects.keys()) == set(BOXES)
        geometry, objects, components, tokens = {}, {}, {}, {}
        for token, label, _ in quick_sets.rows(ctx.scene):
            owners = quick_sets.members(ctx.scene, token)
            objects[label] = sorted(o.name for o in owners)
            tokens[label] = token
        for name in BOXES:
            obj = ctx.scene.objects[name]
            mesh = obj.data
            geometry[name] = dict(points=[list(v.co) for v in mesh.vertices],
                                  faces=[list(p.vertices) for p in mesh.polygons],
                                  uv=[[list(value.vector) for value in layer.uv] for layer in mesh.uv_layers])
            bm = bmesh.new()
            try:
                bm.from_mesh(mesh)
                bm.verts.index_update()
                pairs = [sorted(v.index for v in edge.verts) for edge in bm.edges]
                rows = component_sets._read(obj)
                assert len(rows) == 1, rows
                for token, label, slot, size, record in rows:
                    assert size == 2 and slot in (0, 1) and tokens.setdefault(label, token) == token
                    domains = component_sets._resolve(bm, token, record)
                    components.setdefault(label, {})[name] = {
                        kind: sorted(pairs[i] for i in values) if kind == 'EDGE' else sorted(values)
                        for kind, values in domains.items()}
            finally:
                bm.free()
        expected = {'WholeUpdated': ['BoxA']} if case == 'changed' else {'Whole': list(BOXES)}
        if case in ADDED:
            label, name = ADDED[case]
            expected[label] = [name]
        assert objects == expected, objects
        label = 'PartsUpdated' if case == 'changed' else 'Parts'
        assert components == {label: {'BoxA': {'POINT': [3], 'EDGE': [[4, 5]]}, 'BoxB': {'FACE': [1]}}}, components
        assert len(set(tokens.values())) == len(tokens)
        if stage != 'load':
            assert geometry == read(root / 'load/checks.json')['state']['geometry']
        return dict(objects=objects, components=components, geometry=geometry, tokens=tokens)

    def save(case, count):
        path = root / (case + '.' + ext)
        assert not path.exists()
        info = native_scene.save(ctx, path, selected=True, patch=True)
        result[case] = info
        dump(work / 'progress.json', result)
        assert info['patched'] == 0 and info['quick_sets'] == count, info
        assert (info.get('copied', False) is True) == (count == 0), info
        assert digest(source) == checksum and (digest(path) == checksum) == (count == 0)
        warnings = info.get('warnings', [])
        assert isinstance(warnings, list) and all(isinstance(msg, str) for msg in warnings)
        if case in ('partial', 'excluded'):
            for label in RENAMED.values():
                assert any(label in w and 'PARTIAL_SELECTION' in w for w in warnings), info
        else:
            assert not any('Quick set skipped' in w or '[quickSets:' in w for w in warnings), info

    def reopen(name, prior, expected):
        assert bpy.ops.wm.open_mainfile(filepath=str(root / name), load_ui=False, use_scripts=False) == {'FINISHED'}
        assert check(expected) == read(root / prior / 'checks.json')['state']

    if stage == 'edit':
        reopen('baseline.blend', 'load', 'seed')
        select(BOXES)
        save('same', 0)
        tokens = check('seed')['tokens']
        updated = quick_sets.edit(bpy.data, ctx.scene, 'UPDATE', token=tokens['Whole'],
                                  members=(ctx.scene.objects['BoxA'],))
        assert updated and updated != tokens['Whole']
        quick_sets.edit(bpy.data, ctx.scene, 'RENAME', token=updated, name='WholeUpdated')
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        try:
            component_sets.edit(ctx, 'RENAME', token=tokens['Parts'], name='PartsUpdated')
        finally:
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        result['state'] = check('changed')
        assert result['state']['tokens'] == {'WholeUpdated': updated, 'PartsUpdated': tokens['Parts']}
        assert bpy.ops.wm.save_as_mainfile(filepath=str(root / 'edited.blend')) == {'FINISHED'}
    elif stage == 'patch':
        reopen('edited.blend', 'edit', 'changed')
        select(BOXES)
        save('changed', 2)
        select(('BoxA',))
        save('excluded', 0)
        quick_sets.edit(bpy.data, ctx.scene, 'CREATE', name='PickA', members=(ctx.scene.objects['BoxA'],))
        save('partial', 1)
        reopen('baseline.blend', 'load', 'seed')
        select(BOXES)
        quick_sets.edit(bpy.data, ctx.scene, 'CREATE', name='PickB', members=(ctx.scene.objects['BoxB'],))
        save('new', 1)
    else:
        case = 'seed' if stage == 'load' else stage
        assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
        ctx.preferences.use_preferences_save = False
        assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
        path = root / (case + '.' + ext)
        before = digest(path)
        info = native_scene.load(ctx, path)
        result['import'] = info
        dump(work / 'progress.json', result)
        assert digest(path) == before
        assert info['objects'] == 2 and info['quick_sets'] == 2 + int(case in ADDED), info
        for name in ('Mixed', 'Unsupported'):
            assert any(name in w for w in info['warnings']), info
        result['state'] = check(case)
        if stage == 'load':
            assert bpy.ops.wm.save_as_mainfile(filepath=str(root / 'baseline.blend')) == {'FINISHED'}
    assert digest(source) == checksum
    return result


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    if 'bpy' in sys.modules or sys.argv[1:] == ['--audit']:
        work = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
        assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
        os.chdir(work)
        root, stage = work.parent, work.name
        assert root.name in ('ma', 'mb') and stage in STAGES
        if stage == 'audit':
            assert sys.argv[1:] == ['--audit']
            checks = audit(work, root, root.name)
        else:
            assert sys.argv[-2:] == ['--', stage]
            checks = blender(work, root, root.name, stage)
        dump(work / 'checks.json', checks)
        print('ROUNDTRIP_OK', stage, flush=True)
    else:
        launch()
