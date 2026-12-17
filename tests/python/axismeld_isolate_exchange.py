# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Serial Maya isolation bookmark exchange on a fresh synthetic project, one format per run."""

import argparse
import json
import os
from pathlib import Path
import shutil
import sys

SCRIPT = Path(__file__).resolve()
BOXES = ('BoxA', 'BoxB', 'BoxC')
A, B, C = BOXES
ISO = 'bookmarkModelView'
QUICK = 'gCharacterSet'
STAGES = ('seed', 'edit', 'reload', 'audit')


def dump(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding='utf8')


def maya(root, ext, seed):
    import maya.standalone
    maya.standalone.initialize(name='python')
    try:
        import maya.cmds as c
        assert c.about(batch=True) and c.about(apiVersion=True) == 20260200
        assert Path(c.internalVar(userAppDir=True)).resolve() == Path.cwd() / 'MAYA_APP_DIR'
        assert not any(c.pluginInfo(p, query=True, autoload=True)
                       for p in c.pluginInfo(query=True, listPlugins=True) or [])
        kind = 'mayaAscii' if ext == 'ma' else 'mayaBinary'
        if seed:
            c.file(new=True, force=True, executeScriptNodes=False)
            for name in BOXES:
                c.polyCube(name=name, constructionHistory=False)
            for name, marker, members in (('Studio', ISO, [A, B]), ('Finish', QUICK, [B]),
                                          ('Plain', 'gObjectSet', [C]), ('Vacant', ISO, [])):
                node = c.sets(name=name, empty=True, text=marker)
                assert node == name
                if members:
                    c.sets(members, addElement=node)
            assert c.rename(c.cameraView(addBookmark=True, camera='perspShape'), 'PinnedView') == 'PinnedView'
            c.file(rename=(root / ('seed.' + ext)).as_posix())
            c.file(save=True, type=kind, prompt=False)
            return snapshot(c, 'seed')
        records = {}
        original = json.loads((root / 'seed/checks.json').read_text(encoding='utf8'))
        for case in ('seed', 'missing_old', 'missing_new', 'changed', 'fresh'):
            c.file(new=True, force=True, executeScriptNodes=False)
            c.file((root / (case + '.' + ext)).as_posix(), open=True, force=True, type=kind,
                   executeScriptNodes=False, prompt=False)
            current = records[case] = snapshot(c, case)
            if case == 'fresh':
                continue
            if case != 'changed':
                assert current == original, (case, current, original)
                continue
            uid = next(k for k, v in original['sets'].items() if v['node'] == 'Studio')
            assert current['sets'][uid]['node'].startswith('AxisIsolate_')
            assert not c.objExists('Studio')
            expected = dict(original, sets=dict(original['sets']))
            expected['sets'][uid] = dict(node=current['sets'][uid]['node'], text=ISO,
                                         label='Finish', members=[A, C])
            assert current == expected, (current, expected)
        return records
    finally:
        maya.standalone.uninitialize()


def snapshot(c, case):
    """Query native nodes directly, including both instances of the same display name."""
    fresh = case == 'fresh'
    changed = fresh or case == 'changed'
    attributes = {QUICK: 'axismeldQuickSetName', ISO: 'axismeldIsolateSetName'}
    records = {}
    for node in c.ls(exactType='objectSet') or []:
        text = c.sets(node, query=True, text=True)
        if text not in attributes and node != 'Plain':
            continue
        label = node
        for marker, attr in attributes.items():
            if c.attributeQuery(attr, node=node, exists=True):
                assert marker == text
                label = json.loads(c.getAttr(node + '.' + attr))
                assert label != node
        uid, = c.ls(node, uuid=True)
        assert uid and uid not in records
        records[uid] = dict(node=node, text=text, label=label, members=sorted(c.sets(node, query=True) or []))
    expected = [(QUICK, 'Finish', [B]), (ISO, 'Finish' if changed else 'Studio', [A, C] if changed else [A, B])]
    if fresh:
        expected.append((ISO, 'Extra', [C]))
    else:
        expected.extend([('gObjectSet', 'Plain', [C]), (ISO, 'Vacant', [])])
    assert sorted((v['text'], v['label'], v['members']) for v in records.values()) == sorted(expected), records
    result = dict(sets=records, boxes={n: c.ls(n, uuid=True)[0] for n in BOXES})
    if not fresh:
        cameras = sorted(c.listConnections('perspShape.bookmarks') or [])
        assert 'PinnedView' in cameras, (case, cameras)
        result['camera'] = dict(uid=c.ls('PinnedView', uuid=True)[0], connections=cameras)
    return result


def blender(root, ext, edit):
    import bpy
    from axismeld import quick_sets, view_isolation as iso
    from axismeld.exchange import native_scene

    ctx = bpy.context
    result = {}
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(Path.cwd())
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(Path.cwd())

    def path(case):
        return root / (case + '.' + ext)

    def check(case):
        scene = ctx.scene
        assert set(scene.objects.keys()) == set(BOXES)
        (quick, label, _), = quick_sets.rows(scene)
        assert label == 'Finish' and [o.name for o in quick_sets.members(scene, quick)] == [B]
        expected = {'Studio': [A, B]} if case == 'seed' else {'Finish': [A, C]}
        if case == 'fresh':
            expected['Extra'] = [C]
        rows = iso.bookmarks(scene)
        tokens = {name: tok for tok, name, _ in rows}
        assert len(rows) == len(expected) and tokens.keys() == expected.keys(), rows
        assert len(set(tokens.values()) | {quick}) == len(rows) + 1
        for tok, name, count in rows:
            assert count == len(expected[name])
        for obj in scene.objects:
            tags = sorted(getattr(obj, iso.TAGS).split())
            assert tags == sorted(tokens[n] for n, owners in expected.items() if obj.name in owners), tags
        return tokens

    for case in (('seed',) if edit else ('changed', 'fresh')):
        assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
        ctx.preferences.use_preferences_save = False
        assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
        info = result[case] = native_scene.load(ctx, path(case))
        dump(Path('progress.json'), result)
        assert info['objects'] == 3 and info['quick_sets'] == 1 and info['isolate_sets'] == 1 + (case == 'fresh'), info
        if case != 'fresh':
            assert any('Vacant' in msg for msg in info['warnings']), info
        tokens = check(case)
    if not edit:
        return result

    scene = ctx.scene
    old = tokens['Studio']
    # Simulate an add-on copying an isolation tag while losing another.
    # A signed source and an unchanged member count are not an explicit update.
    setattr(scene.objects[B], iso.TAGS, '')
    setattr(scene.objects[C], iso.TAGS, old)
    empty = iso.edit(bpy.data, scene, 'CREATE', name='Blank', members=[])
    blocked = result['missing_proof'] = native_scene.save(ctx, path('missing_proof'), selected=False, patch=True)
    assert blocked.get('copied') and not any(blocked[k] for k in ('patched', 'quick_sets', 'isolate_sets'))
    assert any('Studio' in msg and 'MEMBERS_CHANGED' in msg for msg in blocked['warnings']), blocked
    assert any('Blank' in msg and '(EMPTY)' in msg for msg in blocked['warnings']), blocked
    iso.edit(bpy.data, scene, 'DELETE', token=empty)
    new = iso.edit(bpy.data, scene, 'UPDATE', token=old, members=[scene.objects[A], scene.objects[C]])
    assert new and new != old
    iso.edit(bpy.data, scene, 'RENAME', token=new, name='Finish')
    assert check('changed') == {'Finish': new}
    for case, selected in (('missing_old', (A, C)), ('missing_new', (A, B)), ('changed', BOXES), ('fresh', BOXES)):
        fresh = case == 'fresh'
        if fresh:
            extra = iso.edit(bpy.data, scene, 'CREATE', name='Extra', members=[scene.objects[C]])
            assert extra and check(case) == {'Finish': new, 'Extra': extra}
        for obj in scene.objects:
            obj.select_set(obj.name in selected)
        ctx.view_layer.objects.active = scene.objects[A]
        assert {o.name for o in ctx.selected_objects} == set(selected)
        assert not path(case).exists()
        info = result[case] = native_scene.save(ctx, path(case), selected=True, patch=not fresh)
        dump(Path('progress.json'), result)
        assert info['quick_sets'] == int(fresh), info
        assert info['isolate_sets'] == (2 if fresh else int(case == 'changed')), info
        if not fresh:
            assert info['patched'] == 0, info
            incomplete = len(selected) < 3
            assert bool(info.get('copied')) == incomplete, info
            assert any('Finish' in msg and 'PARTIAL_SELECTION' in msg
                       for msg in info.get('warnings', [])) == incomplete, info
        check('fresh' if fresh else 'changed')
    return result


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('blender', 'mayapy', 'output'):
        parser.add_argument('--' + arg, required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--extension', type=lambda v: v.lower().lstrip('.'), choices=('ma', 'mb'), required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_exchange_roundtrip import digest, environment, read
    from axismeld_monitor_runner import run_private

    binary, mayapy = (p.resolve(strict=True) for p in (args.blender, args.mayapy))
    root = args.output.resolve()
    assert sys.platform == 'win32' and mayapy.name.lower() == 'mayapy.exe'
    assert not any(root.is_relative_to(p.parent) for p in (binary, mayapy, SCRIPT))
    root.mkdir(parents=True)
    ext = args.extension
    folder = root / ext
    folder.mkdir()
    files = {}
    report = dict(passed=False, extension=ext, script=digest(SCRIPT), blender=digest(binary),
                  mayapy=digest(mayapy), files=files, stages={})
    for stage in STAGES:
        work = folder / stage
        work.mkdir()
        log = work / 'events.log'
        standalone = stage in ('seed', 'audit')
        if standalone:
            local = work / 'check.py'
            shutil.copyfile(SCRIPT, local)
            cmd = [str(mayapy), '-B', str(local), '--maya']
        else:
            cmd = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
                   '--threads', '2', '--python-exit-code', '1', '--python', str(SCRIPT), '--', stage]
        print(ext, stage, log, flush=True)
        status = run_private(cmd, environment(work, mayapy, standalone), log, timeout=600)
        report['stages'][stage] = status
        dump(root / 'result.json', report)
        assert all(digest(folder / name) == sha for name, sha in files.items()), files
        text = log.read_bytes()
        assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0, log
        assert b'ISOLATE_EXCHANGE_OK' in text and b'Traceback' not in text, log
        assert standalone or (text.rstrip().endswith(b'Blender quit') and b'Not freed memory blocks' not in text), log
        status['result'] = read(work / 'checks.json')
        if stage == 'seed':
            files['seed.' + ext] = digest(folder / ('seed.' + ext))
        if stage == 'edit':
            for case in ('missing_proof', 'missing_old', 'missing_new', 'changed', 'fresh'):
                name = case + '.' + ext
                files[name] = digest(folder / name)
                assert (files[name] == files['seed.' + ext]) == case.startswith('missing_')
        dump(root / 'result.json', report)
    report['passed'] = True
    dump(root / 'result.json', report)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    if 'bpy' in sys.modules or sys.argv[1:] == ['--maya']:
        work = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
        assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
        os.chdir(work)
        folder, stage = work.parent, work.name
        assert folder.name in ('ma', 'mb') and stage in STAGES
        if sys.argv[1:] == ['--maya']:
            assert stage in ('seed', 'audit')
            checks = maya(folder, folder.name, stage == 'seed')
        else:
            assert stage in ('edit', 'reload') and sys.argv[-2:] == ['--', stage]
            checks = blender(folder, folder.name, stage == 'edit')
        dump(work / 'checks.json', checks)
        print('ISOLATE_EXCHANGE_OK', stage, flush=True)
    else:
        launch()
