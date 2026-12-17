# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Use both files from the panel persistence test. Never open an artist's project."""
import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

SCRIPT = Path(__file__).resolve()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf8')


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('blender', 'mayapy', 'created', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_exchange_roundtrip import environment
    from axismeld_monitor_runner import run_private
    original, binary, maya = (x.resolve(strict=True) for x in (args.created, args.blender, args.mayapy))
    root = args.output.resolve()
    assert sys.platform == 'win32' and maya.name.lower() == 'mayapy.exe'
    assert not any(root.is_relative_to(x) for x in (original, binary.parent, maya.parent, SCRIPT.parent))
    fixture = read(original / 'result.json')
    assert fixture['persist'] == 'observed' and fixture['created'] == 'Bookmark'
    assert set(fixture['groups']) == {'Bookmark', 'SetA', 'SetB'}
    assert fixture['groups']['Bookmark']['members'] == ['SampleC']
    root.mkdir(parents=True, exist_ok=False)
    save(root / 'fixture.json', fixture)
    report = dict(passed=False, stages={}, fixtureExit='unverified', binary=sha(binary), script=sha(SCRIPT))
    launcher = read(original / 'launcher.json')
    if launcher.get('returncode') == launcher.get('foreground') == 0:
        report['fixtureExit'] = 'normal'
    paths = {}
    for ext in ('ma', 'mb'):
        file = original / ('created-in-panel.' + ext)
        item = fixture['reopened'][ext]
        assert file.is_file() and not file.is_symlink() and sha(file) == item['sha256']
        assert set(item['visible']) == set(item['groups']) and item['groups'] == fixture['groups']
        paths[ext] = file
        shutil.copyfile(file, root / ('origin.' + ext))
    for stage in ('import', 'reopen', 'audit'):
        work = root / stage
        work.mkdir()
        log = work / 'events.log'
        if stage == 'audit':
            local = work / 'review.py'
            shutil.copyfile(SCRIPT, local)
            command = [str(maya), '-B', str(local), '--audit']
        else:
            command = [str(binary), '--background', '--factory-startup', '--offline-mode',
                       '--disable-autoexec', '--threads', '2', '--python-exit-code', '1',
                       '--python', str(SCRIPT), '--', stage]
        status = run_private(command, environment(work, maya, stage == 'audit'), log, timeout=420)
        report['stages'][stage] = status
        save(root / 'result.json', report)
        for ext, file in paths.items():
            assert sha(file) == sha(root / ('origin.' + ext)) == fixture['reopened'][ext]['sha256']
        data = log.read_bytes()
        assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0, log
        assert b'ISOLATE_CHECKPOINT_OK' in data and b'Traceback' not in data, log
        assert stage == 'audit' or (data.rstrip().endswith(b'Blender quit') and
                                    b'Not freed memory blocks' not in data), log
        status['checks'] = read(work / 'checks.json')
        print('PASS', stage, flush=True)
    report['passed'] = True
    save(root / 'result.json', report)


def run_blender(work, root, stage):
    import bpy
    from axismeld import set_origins, view_isolation as iso
    from axismeld.exchange import native_scene

    ctx = bpy.context
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(work)
    assert Path(iso.__file__).resolve().is_relative_to(Path(bpy.app.binary_path).resolve().parent)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ctx.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    blend = root / 'shared.blend'
    result = {}

    def bindings():
        rows = iso.bookmarks(ctx.scene)
        links = set_origins.object_links(ctx.scene)
        owners = {}
        for tok, name, count in rows:
            marked = sorted(o.name for o in ctx.scene.objects if tok in getattr(o, iso.TAGS).split())
            assert len(marked) == count and tok in links, (name, count, marked)
            owners[name] = dict(objects=marked, token=tok, origin=links[tok])
        assert len(rows) == len(links) == len(owners) == 6
        return owners

    if stage == 'import':
        for ext in ('ma', 'mb'):
            info = native_scene.load(ctx, root / ('origin.' + ext))
            assert info['objects'] == 3 and info['isolate_sets'] == 3 and not info['quick_sets'], info
            result[ext] = info
        result['state'] = bindings()
        for name in ('SetA', 'SetB', 'Bookmark'):
            first, second = result['state'][name], result['state'][name + '.001']
            assert first['origin'] != second['origin']
            assert second['objects'] == [v + '.001' for v in first['objects']]
        assert len(ctx.scene.objects) == 6
        assert bpy.ops.wm.save_as_mainfile(filepath=str(blend), compress=True) == {'FINISHED'}
        result['blend'] = sha(blend)
        return result

    earlier = read(root / 'import/checks.json')
    assert stage == 'reopen' and sha(blend) == earlier['blend']
    assert bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False) == {'FINISHED'}
    before = bindings()
    assert before == earlier['state']
    a = ctx.scene.objects['SampleA']
    c = ctx.scene.objects['SampleC']
    new = iso.edit(bpy.data, ctx.scene, 'UPDATE', token=before['Bookmark']['token'], members=(a, c))
    iso.edit(bpy.data, ctx.scene, 'RENAME', token=new, name='Hero')
    state = bindings()
    assert state['Hero']['origin'] == before['Bookmark']['origin']
    assert state['Hero']['objects'] == ['SampleA', 'SampleC']
    assert all(state[k] == v for k, v in before.items() if k != 'Bookmark')
    for ext, suffix in (('ma', ''), ('mb', '.001')):
        for obj in ctx.scene.objects:
            obj.select_set(obj.name in {'Sample' + letter + suffix for letter in 'ABC'})
        ctx.view_layer.objects.active = ctx.scene.objects['SampleC' + suffix]
        assert len(ctx.selected_objects) == 3
        path = root / ('result.' + ext)
        info = native_scene.save(ctx, path, selected=True, patch=True)
        assert info['patched'] == info['quick_sets'] == 0 and info['isolate_sets'] == int(ext == 'ma'), info
        assert not info.get('warnings'), info
        assert bool(info.get('copied')) == (ext == 'mb')
        assert (sha(path) == sha(root / ('origin.' + ext))) == (ext == 'mb')
        assert bindings() == state
        result[ext] = dict(report=info, sha256=sha(path))
    # Exercise an actual binary rewrite as well as the byte-identical, unchanged second import.
    b = ctx.scene.objects['SampleB.001']
    new = iso.edit(bpy.data, ctx.scene, 'UPDATE', token=state['Bookmark.001']['token'], members=(b,))
    iso.edit(bpy.data, ctx.scene, 'RENAME', token=new, name='Other')
    latest = bindings()
    assert latest['Other']['origin'] == before['Bookmark.001']['origin']
    assert latest['Other']['objects'] == ['SampleB.001']
    assert all(latest[k] == v for k, v in state.items() if k != 'Bookmark.001')
    path = root / 'updated.mb'
    info = native_scene.save(ctx, path, selected=True, patch=True)
    assert info['patched'] == info['quick_sets'] == 0 and info['isolate_sets'] == 1, info
    assert not info.get('warnings') and not info.get('copied'), info
    assert sha(path) != sha(root / 'origin.mb') and bindings() == latest
    result['binary'] = dict(report=info, sha256=sha(path))
    assert sha(blend) == earlier['blend']
    result['state'] = latest
    return result


def audit(work, root):
    import maya.standalone
    maya.standalone.initialize(name='python')
    try:
        import maya.cmds as c
        assert c.about(batch=True) and c.about(apiVersion=True) == 20260200
        assert Path(c.internalVar(userAppDir=True)).resolve() == work / 'MAYA_APP_DIR'
        assert not any(c.pluginInfo(x, query=True, autoload=True)
                       for x in c.pluginInfo(query=True, listPlugins=True) or [])
        def configs(path):
            c.file(new=True, force=True, executeScriptNodes=False)
            c.file(path.as_posix(), open=True, force=True, executeScriptNodes=False, loadReferenceDepth='none')
            assert not c.fileInfo('exportedFrom', query=True)
            saved = {}
            for node in c.ls(exactType='script') or []:
                row = saved[node] = dict(uid=c.ls(node, uuid=True)[0], kind=c.getAttr(node + '.scriptType'),
                                         source=c.getAttr(node + '.sourceType'))
                for name in ('before', 'after'):
                    value = (c.getAttr(node + '.' + name) or '').encode('utf8')
                    row[name] = (len(value), hashlib.sha256(value).hexdigest())
            assert saved['uiConfigurationScriptNode']['before'][0] > 1000
            assert saved['sceneConfigurationScriptNode']['kind'] == 6
            return saved

        originals = {ext: configs(root / ('origin.' + ext)) for ext in ('ma', 'mb')}
        result = {}
        for key in ('ma', 'mb', 'binary'):
            ext = 'mb' if key == 'binary' else key
            path = root / ('updated.mb' if key == 'binary' else 'result.' + key)
            expected = deepcopy(read(root / 'fixture.json')['groups'])
            if key == 'ma':
                expected['Hero'] = dict(expected.pop('Bookmark'), members=['SampleA', 'SampleC'])
            elif key == 'binary':
                expected['Other'] = dict(expected.pop('Bookmark'), members=['SampleB'])
            configuration = configs(path)
            assert configuration == originals[ext], (key, configuration, originals[ext])
            rows = {node: dict(uid=c.ls(node, uuid=True)[0], members=sorted(c.sets(node, query=True) or []))
                    for node in c.ls(exactType='objectSet') or []
                    if c.sets(node, query=True, text=True) == 'bookmarkModelView'}
            assert rows == expected, (rows, expected)
            assert sha(path) == read(root / 'reopen/checks.json')[key]['sha256']
            result[key] = dict(groups=rows, scripts=configuration)
        return result
    finally:
        maya.standalone.uninitialize()


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    if 'bpy' in sys.modules or sys.argv[1:] == ['--audit']:
        work = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
        assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
        os.chdir(work)
        if sys.argv[1:] == ['--audit']:
            assert work.name == 'audit'
            result = audit(work, work.parent)
        else:
            assert work.name in ('import', 'reopen') and sys.argv[-2:] == ['--', work.name]
            result = run_blender(work, work.parent, work.name)
        save(work / 'checks.json', result)
        print('ISOLATE_CHECKPOINT_OK', work.name, flush=True)
    else:
        launch()
