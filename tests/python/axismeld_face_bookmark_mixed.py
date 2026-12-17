# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native Maya PATCH with whole, face, unsupported mixed and quick sets in one file."""
import argparse
import math
import os
from pathlib import Path
import shutil
import sys
from uuid import UUID


SCRIPT = Path(__file__).resolve()
HELPER = 'axismeld_maya_bookmark_roundtrip.py'
BOOKMARK = 'bookmarkModelView'
QUICK = 'gCharacterSet'
GROUPS = {
    'BothPanels': (BOOKMARK, ['|Control', '|Patch']),
    'PanelFaces': (BOOKMARK, ['|Control.f[1]', '|Patch.f[0]', '|Patch.f[7]']),
    'QuickFaces': (QUICK, ['|Control.f[0]', '|Patch.f[2]']),
    'MixedKeep': (BOOKMARK, ['|Control.f[0]', '|Patch.f[3]', '|Patch.vtx[23]']),
}


def snapshot(base, c, om, *, edited=False):
    # Never derive expected member lists from the adapter or the output.
    expected = {('PanelReview' if edited and key == 'PanelFaces' else key): value
                for key, value in GROUPS.items()}
    groups = {}
    for node in c.ls(exactType='objectSet') or []:
        role = c.sets(node, query=True, text=True)
        if role not in (QUICK, BOOKMARK):
            continue
        uid, = c.ls(node, uuid=True)
        members = c.sets(node, query=True) or []
        assert members, node
        groups[node] = dict(role=role, uuid=uid, members=sorted(c.ls(members, flatten=True, long=True)))
    assert {k: (v['role'], v['members']) for k, v in groups.items()} == expected, groups
    assert len({UUID(v['uuid']) for v in groups.values()}) == 4
    bookmarks = {name: dict(uuid=item['uuid'], members=item['members'])
                 for name, item in groups.items() if item['role'] == BOOKMARK}
    state = base.snapshot(c, om, bookmarks)
    state['groups']['QuickFaces'] = groups['QuickFaces']
    assert len(state['meshes']['Control']['faces']) == 2
    return state


def compare(base, source, actual, *, edited):
    groups = source['groups'].copy()
    if edited:
        groups['PanelReview'] = groups.pop('PanelFaces')
    assert actual['groups'] == groups, actual['groups']
    for name, old in source['meshes'].items():
        current = actual['meshes'][name]
        for key in ('uuid', 'shape', 'shape_uuid', 'faces'):
            assert current[key] == old[key], (name, key)
        assert len(current['points']) == len(old['points'])
        for left, right in zip(current['points'], old['points']):
            assert all(abs(x - y) < 1e-6 for x, y in zip(left, right)), (name, left, right)
        matrix = old['matrix_cm'].copy()
        if edited and name == 'Patch':
            matrix[12] += base.DELTA_CM
        assert len(matrix) == len(current['matrix_cm']) == 16
        assert all(math.isclose(a, b, rel_tol=0, abs_tol=1e-6)
                   for a, b in zip(matrix, current['matrix_cm'])), (name, matrix, current['matrix_cm'])


def maya(base, root, formats, seed):
    import maya.standalone
    maya.standalone.initialize(name='python')
    try:
        import maya.cmds as c
        import maya.api.OpenMaya as om

        assert c.about(batch=True) and c.about(apiVersion=True) == 20260200
        assert Path(c.internalVar(userAppDir=True)).resolve() == Path.cwd() / 'MAYA_APP_DIR'
        assert not any(c.pluginInfo(p, query=True, autoload=True)
                       for p in c.pluginInfo(query=True, listPlugins=True) or [])
        if seed:
            c.file(new=True, force=True, executeScriptNodes=False)
            c.currentUnit(linear='cm')
            for name, x, y in (('Patch', 5, 3), ('Control', 2, 1)):
                c.polyPlane(name=name, width=x, height=y, subdivisionsX=x, subdivisionsY=y,
                            constructionHistory=False)
            c.setAttr('|Control.translateX', 8.0)
            for name, (role, members) in GROUPS.items():
                assert c.sets(name=name, empty=True, text=role) == name
                c.sets(members, addElement=name)
            c.select(clear=True)
            original = snapshot(base, c, om)
            base.dump(Path('before.json'), original)
            hashes = {}
            for ext in formats:
                target = root / ('source.' + ext)
                assert not os.path.lexists(target)
                c.file(rename=target.as_posix())
                c.file(save=True, force=True, type=base.FORMATS[ext])
                hashes[ext] = base.digest(target)
            return dict(original=original, hashes=hashes)

        original = base.read(root / 'seed/checks.json')['original']
        verified = {}
        for ext in formats:
            for case in ('source', 'changed'):
                path = root / (case + '.' + ext)
                c.file(new=True, force=True, executeScriptNodes=False)
                c.file(path.as_posix(), open=True, force=True, type=base.FORMATS[ext], prompt=False,
                       executeScriptNodes=False, loadReferenceDepth='none')
                assert Path(c.file(query=True, sceneName=True)).resolve() == path
                current = snapshot(base, c, om, edited=case == 'changed')
                base.dump(Path(path.name + '.json'), current)
                compare(base, original, current, edited=case == 'changed')
                verified[path.name] = base.digest(path)
        return verified
    finally:
        maya.standalone.uninitialize()


def axis(base, root, ext):
    import bpy
    from axismeld import component_sets as quick, face_bookmarks as faces, quick_sets, view_isolation
    from axismeld.exchange import direct, native_scene

    ctx = bpy.context
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath and faces.available()
    assert Path(bpy.app.tempdir).resolve().is_relative_to(Path.cwd())
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(Path.cwd())
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    ctx.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    source, target = root / ('source.' + ext), root / ('changed.' + ext)
    seed = base.read(root / 'seed/checks.json')
    checksum = seed['hashes'][ext]
    assert base.digest(source) == checksum and not os.path.lexists(target)
    info = native_scene.load(ctx, source)
    base.dump(Path('import.json'), info)
    assert info['objects'] == 2 and info['isolate_sets'] == info['face_bookmarks'] == info['quick_sets'] == 1
    assert any('MixedKeep' in msg and 'FACE_ONLY' in msg for msg in info['warnings']), info
    assert set(ctx.scene.objects.keys()) == {'Patch', 'Control'}
    assert not quick_sets.rows(ctx.scene)
    (tag, title, count), = view_isolation.bookmarks(ctx.scene)
    assert (title, count) == ('BothPanels', 2)
    patch, control = (ctx.scene.objects[key] for key in ('Patch', 'Control'))
    assert patch.data != control.data
    for obj in (patch, control):
        assert getattr(obj, view_isolation.TAGS).split() == [tag]
        receipt = direct.source_tag(obj[direct.TAG])
        assert receipt['sha'] == checksum and Path(receipt['source']).resolve() == source
        assert receipt['id'] == seed['original']['meshes'][obj.name]['uuid'] + ':|' + obj.name
        obj.select_set(True)
    ctx.view_layer.objects.active = patch
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    ctx.tool_settings.mesh_select_mode = (False, False, True)

    def inspect(provider, title, on_patch, on_control):
        (token, name, domain), = provider.rows(ctx)
        assert (name, domain) == (title, 'FACE')
        actual = provider.members(ctx, token)
        assert actual == {patch: {'FACE': on_patch}, control: {'FACE': on_control}}, actual
        return token

    def other_data():
        return [(getattr(obj, quick.DIRECTORY), getattr(obj, view_isolation.TAGS)) for obj in (patch, control)]

    original = inspect(faces, 'PanelFaces', (0, 7), (1,))
    other = inspect(quick, 'QuickFaces', (2,), (0,))
    unchanged = other_data()
    faces.edit(ctx, 'RENAME', token=original, name='PanelReview')
    assert inspect(faces, 'PanelReview', (0, 7), (1,)) == original
    assert inspect(quick, 'QuickFaces', (2,), (0,)) == other
    assert other_data() == unchanged
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    units = ctx.scene.unit_settings
    scale = 1 if units.system == 'NONE' else units.scale_length
    patch.location.x += base.DELTA_CM / (100.0 * scale)
    ctx.view_layer.update()
    saved = native_scene.save(ctx, target, selected=False, patch=True)
    base.dump(Path('export.json'), saved)
    assert saved['patched'] == saved['face_bookmarks'] == 1 and not saved.get('copied'), saved
    assert not saved['quick_sets'] and not saved['isolate_sets'], saved
    assert base.digest(source) == checksum and base.digest(target) != checksum
    return dict(loaded=info, saved=saved, output=base.digest(target))


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('blender', 'mayapy', 'output'):
        parser.add_argument('--' + key, type=Path, required=True)
    parser.add_argument('--extension', type=lambda text: text.lower().lstrip('.'), choices=('ma', 'mb'))
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--helpers', type=Path)
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('Requires Windows private desktop')
    fixtures = args.fixtures.resolve(strict=True)
    helpers = (args.helpers or fixtures).resolve(strict=True)
    sys.path[:0] = [str(helpers), str(fixtures)]
    import axismeld_maya_bookmark_roundtrip as base
    from axismeld_exchange_roundtrip import environment
    from axismeld_monitor_runner import run_private

    assert Path(base.__file__).resolve() == helpers / HELPER
    formats = (args.extension,) if args.extension else tuple(base.FORMATS)
    exe, mayapy = args.blender.resolve(strict=True), args.mayapy.resolve(strict=True)
    assert mayapy.name.lower() == 'mayapy.exe'
    root = args.output.resolve()
    assert not any(root.is_relative_to(p) for p in (exe.parent, mayapy.parent, fixtures, helpers, SCRIPT.parent))
    root.mkdir(parents=True, exist_ok=False)
    report = dict(passed=False, binary=base.digest(exe), maya=base.digest(mayapy), formats=formats,
                  script=base.digest(SCRIPT), helper=base.digest(helpers / HELPER), stages={})
    hashes = {}
    for stage in ('seed', *formats, 'audit'):
        work = root / stage
        work.mkdir()
        log = work / 'events.log'
        local = work / SCRIPT.name
        shutil.copyfile(SCRIPT, local)
        shutil.copyfile(helpers / HELPER, work / HELPER)
        assert base.digest(local) == report['script'] and base.digest(work / HELPER) == report['helper']
        standalone = stage not in formats
        cmd = ([str(mayapy), '-B', str(local), '--maya', *formats] if standalone else
               [str(exe), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
                '--threads', '2', '--python-exit-code', '1', '--python', str(local), '--', stage])
        print(stage, log, flush=True)
        env = environment(work, mayapy, standalone)
        try:
            status = report['stages'][stage] = run_private(cmd, env, log, timeout=900)
        finally:
            report['unchanged'] = all(base.digest(root / k) == v for k, v in hashes.items())
            base.dump(root / 'result.json', report)
            assert report['unchanged'], stage
        text = log.read_bytes()
        assert status['foreground'] == status['returncode'] == 0 and status['samples'] > 0, log
        assert (f'MIXED_BOOKMARK_OK {stage}'.encode() in text and b'Traceback' not in text), log
        assert standalone or (text.rstrip().endswith(b'Blender quit') and b'Not freed memory blocks' not in text), log
        checks = status['checks'] = base.read(work / 'checks.json')
        if stage == 'seed':
            hashes.update({'source.' + ext: checks['hashes'][ext] for ext in formats})
        elif stage == 'audit':
            assert hashes == checks
        else:
            hashes['changed.' + stage] = checks['output']
        assert all(base.digest(root / k) == v for k, v in hashes.items())
        base.dump(root / 'result.json', report)
    report.update(passed=True, files=hashes)
    base.dump(root / 'result.json', report)
    print('MIXED_BOOKMARK_TRANSFER_OK', *formats)


def worker():
    work = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert work == SCRIPT.parent and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    os.chdir(work)
    sys.path.insert(0, str(work))
    import axismeld_maya_bookmark_roundtrip as base

    stage = work.name
    if sys.argv[1:2] == ['--maya']:
        formats = sys.argv[2:]
        assert stage in ('seed', 'audit') and formats and set(formats) <= set(base.FORMATS)
        checks = maya(base, work.parent, formats, stage == 'seed')
    else:
        assert stage in base.FORMATS and sys.argv[-2:] == ['--', stage]
        checks = axis(base, work.parent, stage)
    base.dump(work / 'checks.json', checks)
    print('MIXED_BOOKMARK_OK', stage, flush=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    if 'bpy' in sys.modules or sys.argv[1:2] == ['--maya']:
        worker()
    else:
        launch()
