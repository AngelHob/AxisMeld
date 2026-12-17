# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Round-trip native Maya panel face bookmarks through an isolated saved AxisMeld scene."""
import argparse
from copy import deepcopy
import math
import os
from pathlib import Path
import shutil
import sys
from uuid import UUID


SCRIPT = Path(__file__).resolve()
HELPER = 'axismeld_maya_bookmark_roundtrip.py'
CASES = ('preserve', 'new', 'edit')
FACES = {'face': [7], 'edge': [1, 2, 3, 6, 7, 8], 'point': [6, 7, 11, 12]}
RENAMED = 'PanelReview'


def expected(evidence, case, *, local=False):
    groups = deepcopy(evidence['groups'])
    if case == 'edit':
        names = evidence['inputs']
        groups[RENAMED] = groups.pop(names['face']['node'])
        groups[names['edge']['node']]['members'] = ['|Patch.f[4]']
        if local:
            del groups[names['point']['node']]
    return groups


def indices(groups):
    return {name: sorted(int(f[9:-1]) for f in item['members']) for name, item in groups.items()}


def local_state(ctx, evidence, case, *, change=False):
    import bpy
    import bmesh
    from axismeld import component_sets, face_bookmarks as fb, quick_sets, view_isolation

    assert fb.available() and ctx.mode == 'OBJECT'
    assert set(ctx.scene.objects.keys()) == {'Patch', 'Control'}
    patch, control = (ctx.scene.objects[n] for n in ('Patch', 'Control'))
    assert len(patch.data.polygons) == 15 and len(patch.data.vertices) == 24
    assert not view_isolation.bookmarks(ctx.scene) and not quick_sets.rows(ctx.scene)
    assert not getattr(control, fb.DIRECTORY)
    for obj in ctx.scene.objects:
        assert obj.type == 'MESH' and not getattr(obj, component_sets.DIRECTORY)
        obj.select_set(obj == patch)
    ctx.view_layer.objects.active = patch
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    ctx.tool_settings.mesh_select_mode = (False, False, True)
    assert not component_sets.rows(ctx)

    def inspect(which):
        want = indices(expected(evidence, which, local=True))
        raw = getattr(patch, fb.DIRECTORY)
        rows = list(fb.rows(ctx))
        assert len(rows) == len(want) and all(domain == 'FACE' for _, _, domain in rows)
        tokens = {name: token for token, name, _ in rows}
        assert tokens.keys() == want.keys() and len(set(tokens.values())) == len(want)
        observed = {}
        for name, token in tokens.items():
            members = fb.members(ctx, token)
            assert members == {patch: {'FACE': tuple(want[name])}}, (name, members, want[name])
            observed[name] = list(members[patch]['FACE'])
        assert raw.startswith('AMFB1:') and getattr(patch, fb.DIRECTORY) == raw
        return dict(raw=raw, tokens=tokens, faces=observed)

    state = inspect(case)
    if change:
        def key(kind):
            return state['tokens'][evidence['inputs'][kind]['node']]

        fb.edit(ctx, 'RENAME', token=key('face'), name=RENAMED)
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        bm = bmesh.from_edit_mesh(patch.data)
        bm.select_mode = {'FACE'}
        bm.faces.ensure_lookup_table()
        bm.faces[4].select_set(True)
        bm.faces.active = bm.faces[4]
        bm.select_flush_mode()
        bmesh.update_edit_mesh(patch.data, loop_triangles=False, destructive=False)
        fb.edit(ctx, 'UPDATE', token=key('edge'))
        fb.edit(ctx, 'DELETE', token=key('point'))
        state = inspect('edit')
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    assert getattr(patch, fb.DIRECTORY) == state['raw']
    return state


def axis(base, folder, ext, evidence, stage):
    import bpy
    from axismeld.exchange import direct, native_scene

    ctx = bpy.context
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(Path.cwd())
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(Path.cwd())
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    ctx.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    source = folder / ('source.' + ext)
    blend = folder / 'original.blend'
    checksum = evidence['sha256']['patch.' + ext]
    assert base.digest(source) == checksum
    if stage == 'load':
        result = native_scene.load(ctx, source)
        base.dump(Path('import.json'), result)
        assert result['objects'] == 2 and result['face_bookmarks'] == 3, result
        assert result['isolate_sets'] == result['quick_sets'] == 0, result
        assert not any('OBJECT_ONLY' in line for line in result.get('warnings', [])), result
        ids = {}
        for obj in ctx.scene.objects:
            tag = direct.source_tag(obj[direct.TAG])
            assert tag and tag['sha'] == checksum and Path(tag['source']).resolve() == source
            ids[obj.name] = tag['id']
        state = local_state(ctx, evidence, 'preserve')
        assert not os.path.lexists(blend)
        assert bpy.ops.wm.save_as_mainfile(filepath=str(blend)) == {'FINISHED'}
        return dict(info=result, ids=ids, state=state, blend=base.digest(blend))

    initial = base.read(folder / 'load/checks.json')
    results = {}
    for case in evidence['cases']:
        assert base.digest(blend) == initial['blend']
        assert bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False) == {'FINISHED'}
        assert local_state(ctx, evidence, 'preserve') == initial['state']
        if case == 'preserve':
            units = ctx.scene.unit_settings
            scale = 1 if units.system == 'NONE' else units.scale_length
            ctx.scene.objects['Patch'].location.x += base.DELTA_CM / (100 * scale)
            ctx.view_layer.update()
        if case == 'edit':
            base.dump(Path('edited.json'), local_state(ctx, evidence, 'preserve', change=True))
        output = folder / (case + '.' + ext)
        assert not os.path.lexists(output)
        info = native_scene.save(ctx, output, selected=False, patch=case != 'new')
        base.dump(Path(case + '.json'), info)
        assert not info.get('copied') and info['quick_sets'] == info['isolate_sets'] == 0, info
        warnings = info.get('warnings', [])
        assert not any('OBJECT_ONLY' in line for line in warnings), info
        retained = [line for line in warnings if 'SOURCE_SET_RETAINED' in line]
        if case == 'edit':
            assert info['patched'] == 0 and len(retained) == 1, info
            assert evidence['inputs']['point']['node'] in retained[0], retained
        else:
            assert not retained and (case != 'preserve' or info['patched'] == 1), info
        assert base.digest(source) == checksum and base.digest(output) != checksum
        results[case] = dict(info=info, sha256=base.digest(output))
    return results


def audit(base, folder, ext, evidence):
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
        for case in ('source', *evidence['cases']):
            path = folder / (case + '.' + ext)
            c.file(new=True, force=True, executeScriptNodes=False)
            c.file(path.as_posix(), open=True, force=True, type=base.FORMATS[ext], prompt=False,
                   executeScriptNodes=False, loadReferenceDepth='none')
            assert Path(c.file(query=True, sceneName=True)).resolve() == path
            groups = expected(evidence, case)
            assert not any(c.sets(n, query=True, text=True) == 'gCharacterSet'
                           for n in c.ls(exactType='objectSet') or [])
            if case == 'new':
                for name, group in groups.items():
                    group['uuid'], = c.ls(name, uuid=True)
                assert len({UUID(row['uuid']) for row in groups.values()}) == 3
            snapshot = snapshots[case] = base.snapshot(c, om, groups)
            base.dump(Path(case + '.json'), snapshot)
            if case == 'source':
                continue
            for name, original in snapshots['source']['meshes'].items():
                current = snapshot['meshes'][name]
                assert current['faces'] == original['faces'], (case, name)
                if case == 'new':
                    continue
                for field in ('uuid', 'shape', 'shape_uuid'):
                    assert current[field] == original[field], (case, name, field)
                assert len(current['points']) == len(original['points'])
                for a, b in zip(current['points'], original['points']):
                    assert all(abs(x - y) < 1e-6 for x, y in zip(a, b)), (case, name, a, b)
                matrix = original['matrix_cm'].copy()
                if case == 'preserve' and name == 'Patch':
                    matrix[12] += base.DELTA_CM
                assert len(matrix) == len(current['matrix_cm']) == 16
                assert all(math.isclose(a, b, rel_tol=0, abs_tol=1e-6)
                           for a, b in zip(matrix, current['matrix_cm'])), (case, name, matrix, current['matrix_cm'])
        return snapshots
    finally:
        maya.standalone.uninitialize()


def run(base, args, root, report, ext):
    from axismeld_exchange_roundtrip import environment
    from axismeld_monitor_runner import run_private

    folder = root / ext
    folder.mkdir()
    evidence = report['evidence']
    source = folder / ('source.' + ext)
    shutil.copyfile(args.seed / ('patch.' + ext), source)
    protected = {source: evidence['sha256']['patch.' + ext],
                 **{args.seed / k: v for k, v in evidence['sha256'].items()}}
    assert all(base.digest(k) == v for k, v in protected.items())
    base.dump(folder / 'evidence.json', evidence)
    stages = report['formats'][ext] = {}
    for stage in ('load', 'write', 'audit'):
        work = folder / stage
        work.mkdir()
        log = work / 'events.log'
        standalone = stage == 'audit'
        local = work / SCRIPT.name
        shutil.copyfile(SCRIPT, local)
        shutil.copyfile(base.__file__, work / HELPER)
        assert base.digest(local) == report['script'] and base.digest(work / HELPER) == report['helper']
        if standalone:
            cmd = [str(args.mayapy), '-B', str(local), '--audit']
        else:
            cmd = [str(args.blender), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
                   '--threads', '2', '--python-exit-code', '1', '--python', str(local), '--', stage]
        print(ext, stage, log, flush=True)
        env = environment(work, args.mayapy, standalone)
        try:
            status = stages[stage] = run_private(cmd, env, log, timeout=1200)
        finally:
            stages['unchanged'] = all(base.digest(k) == v for k, v in protected.items())
            base.dump(root / 'result.json', report)
            assert stages['unchanged'], protected
        text = log.read_bytes()
        assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0, log
        assert b'FACE_TRANSFER_STAGE_OK' in text and b'Traceback' not in text, log
        assert standalone or (text.rstrip().endswith(b'Blender quit') and b'Not freed memory blocks' not in text), log
        checks = status['checks'] = base.read(work / 'checks.json')
        if stage == 'load':
            protected[folder / 'original.blend'] = checks['blend']
        elif stage == 'write':
            for case in evidence['cases']:
                protected[folder / (case + '.' + ext)] = checks[case]['sha256']
        else:
            assert stages['load']['checks']['ids'] == {
                name: obj['uuid'] + ':|' + name for name, obj in checks['source']['meshes'].items()}
        assert all(base.digest(k) == v for k, v in protected.items())
        base.dump(root / 'result.json', report)


def scripts(path, filename):
    path = path.resolve(strict=True)
    for candidate in (path, path / 'tests/python', path / 'stage/tests/python'):
        if (candidate / filename).is_file():
            return candidate
    raise FileNotFoundError(f'{filename} missing under {path}')


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=Path, required=True)
    parser.add_argument('--case', choices=CASES, action='append')
    parser.add_argument('--extension', type=lambda value: value.lower().lstrip('.'), choices=('ma', 'mb'))
    parser.add_argument('--check-only', action='store_true')
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    for key in ('output', 'blender', 'mayapy', 'helpers'):
        parser.add_argument('--' + key, type=Path)
    args = parser.parse_args()
    args.seed = args.seed.resolve(strict=True)
    helpers = scripts(args.helpers or args.fixtures, HELPER)
    sys.path.insert(0, str(helpers))
    import axismeld_maya_bookmark_roundtrip as base

    formats = (args.extension,) if args.extension else tuple(base.FORMATS)
    evidence = base.panel_evidence(args.seed, formats)
    evidence['cases'] = list(dict.fromkeys(args.case or CASES))
    assert RENAMED not in evidence['groups']
    names = evidence['inputs']
    assert indices(evidence['groups']) == {names[k]['node']: v for k, v in FACES.items()}
    for case in evidence['cases']:
        print(case, 'local', indices(expected(evidence, case, local=True)),
              'Maya', indices(expected(evidence, case)), flush=True)
    if args.check_only:
        print('FACE_TRANSFER_SEED_OK', *formats)
        return
    if sys.platform != 'win32' or not (args.output and args.blender and args.mayapy):
        parser.error('Windows runs require --output, --blender and --mayapy')
    fixtures = scripts(args.fixtures, 'axismeld_exchange_roundtrip.py')
    sys.path.insert(0, str(fixtures))
    args.blender = args.blender.resolve(strict=True)
    args.mayapy = args.mayapy.resolve(strict=True)
    assert args.mayapy.name.lower() == 'mayapy.exe'
    root = args.output.resolve()
    assert not any(root.is_relative_to(p) for p in (args.seed, args.blender.parent, args.mayapy.parent,
                                                   helpers, fixtures, SCRIPT.parent))
    root.mkdir(parents=True, exist_ok=False)
    report = dict(passed=False, script=base.digest(SCRIPT), helper=base.digest(Path(base.__file__)),
                  blender=base.digest(args.blender), mayapy=base.digest(args.mayapy), evidence=evidence, formats={})
    base.dump(root / 'result.json', report)
    for ext in formats:
        run(base, args, root, report, ext)
    report['passed'] = True
    base.dump(root / 'result.json', report)
    print('FACE_TRANSFER_OK', *formats, flush=True)


def worker():
    work = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert work == SCRIPT.parent and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    os.chdir(work)
    sys.path.insert(0, str(work))
    import axismeld_maya_bookmark_roundtrip as base

    folder = work.parent
    assert folder.name in base.FORMATS
    evidence = base.read(folder / 'evidence.json')
    assert evidence['cases'] and set(evidence['cases']) <= set(CASES)
    if sys.argv[1:] == ['--audit']:
        assert work.name == 'audit'
        checks = audit(base, folder, folder.name, evidence)
    else:
        assert work.name in ('load', 'write') and sys.argv[-2:] == ['--', work.name]
        checks = axis(base, folder, folder.name, evidence, work.name)
    base.dump(work / 'checks.json', checks)
    print('FACE_TRANSFER_STAGE_OK', work.name, flush=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    if 'bpy' in sys.modules or sys.argv[1:] == ['--audit']:
        worker()
    else:
        launch()
