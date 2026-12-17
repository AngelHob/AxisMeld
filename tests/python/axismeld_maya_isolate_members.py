# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Observe Maya objectSet membership for isolated-view bookmarks, without creating any UI."""

import argparse
import os
from pathlib import Path
import sys


BOOKMARK = 'bookmarkModelView'
QUICK = 'gCharacterSet'
STEPS = ('initial', 'duplicate', 'instance', 'rename', 'reparent', 'replacement', 'deleteOriginal', 'deleteLast')
SETS = {
    'Preexisting': (BOOKMARK, ('Stable',)),
    'PlainSet': ('gObjectSet', ('Stable',)),
    'BookmarkMain': (BOOKMARK, ('Original', 'Stable')),
    'QuickMain': (QUICK, ('Original', 'Stable')),
    'BookmarkOnly': (BOOKMARK, ('Original',)),
    'QuickOnly': (QUICK, ('Original',)),
    'BookmarkLast': (BOOKMARK, ('Victim',)),
    'QuickLast': (QUICK, ('Victim',)),
    'BookmarkEmpty': (BOOKMARK, ()),
    'QuickEmpty': (QUICK, ()),
}


def uuid(cmds, name):
    value, = cmds.ls(name, uuid=True)
    assert value
    return value


def inventory(cmds, roles):
    by_id = {value: role for role, value in roles.items()}
    assert len(by_id) == len(roles)
    paths = cmds.ls(dag=True, type='transform', long=True, allPaths=True) or []
    meshes = cmds.ls(dag=True, type='mesh', long=True, allPaths=True) or []
    objects = {}
    for path in paths:
        key = uuid(cmds, path)
        if key not in by_id:
            continue
        role = by_id[key]
        assert role not in objects
        shapes = {p: uuid(cmds, p) for p in meshes if p.rpartition('|')[0] == path}
        assert len(shapes) == 1, (role, path, shapes)
        objects[role] = dict(path=path, uuid=key, shapes=shapes)
    return objects


def members(cmds, om, name, objects):
    if not cmds.objExists(name):
        return dict(exists=False, uuid=None, roles=[])
    marker = cmds.sets(name, query=True, text=True)
    assert cmds.nodeType(name) == 'objectSet' and marker == SETS[name][0]
    paths = {item['path']: role for role, item in objects.items()}
    selection = om.MSelectionList()
    selection.add(name)
    native = om.MFnSet(selection.getDependNode(0)).getMembers(False)
    iterator = om.MItSelectionList(native)
    entries = {}
    while not iterator.isDone():
        assert iterator.itemType() == om.MItSelectionList.kDagSelectionItem
        dag, component = iterator.getComponent()
        path = dag.fullPathName()
        assert component.isNull() and path in paths and path not in entries, (name, path)
        entries[path] = uuid(cmds, path)
        iterator.next()
    raw = sorted(cmds.sets(name, query=True) or [])
    cmds.select(clear=True)
    cmds.select(name, replace=True)
    expanded = sorted(cmds.ls(selection=True, long=True, flatten=True) or [])
    cmds.select(clear=True)
    return dict(exists=True, uuid=uuid(cmds, name), type=cmds.nodeType(name), text=marker,
                raw=raw, members=entries, roles=sorted(paths[path] for path in entries), expanded=expanded)


def capture(cmds, om, roles):
    objects = inventory(cmds, roles)
    return dict(known=dict(roles), objects=objects,
                sets={name: members(cmds, om, name, objects) for name in SETS})


def validate(step, data, initial):
    objects, groups = data['objects'], data['sets']
    assert groups['Preexisting'] == initial['sets']['Preexisting']
    assert groups['PlainSet'] == initial['sets']['PlainSet']
    assert objects['Stable'] == initial['objects']['Stable']
    for name, row in groups.items():
        if step == 'initial':
            assert row['exists'] and row['roles'] == sorted(SETS[name][1]), (step, name, row)
        if row['exists']:
            assert row['uuid'] == initial['sets'][name]['uuid'], (step, name)
    expected = set(data['known'])
    if step in ('deleteOriginal', 'deleteLast'):
        expected.remove('Original')
    if step == 'deleteLast':
        expected.remove('Victim')
    assert set(objects) == expected, (step, objects.keys(), expected)
    original_shape, = initial['objects']['Original']['shapes'].values()
    for role in ('Original', 'Instance', 'Duplicate', 'SameName', 'OldPath'):
        if role in objects:
            current, = objects[role]['shapes'].values()
            assert (current == original_shape) == (role in ('Original', 'Instance')), (step, role)
    if step == 'replacement':
        assert objects['Original']['path'] == '|Folder|Renamed'
        assert objects['SameName']['path'] == '|Renamed' and objects['OldPath']['path'] == '|SampleA'
    paired = {}
    for suffix in ('Main', 'Only', 'Last', 'Empty'):
        a, b = groups['Bookmark' + suffix], groups['Quick' + suffix]
        paired[suffix] = (a['exists'], a['roles']) == (b['exists'], b['roles'])
    return dict(sameAsQuick=paired, liveObjects=sorted(objects),
                groups={name: dict(uuid=row['uuid'], roles=row['roles'], exists=row['exists'],
                                   expandedMatches=sorted(row['members']) == row['expanded'] if row['exists'] else None)
                        for name, row in groups.items()})


def build(cmds):
    cmds.file(new=True, force=True, executeScriptNodes=False)
    roles = {}
    for role, name in (('Stable', 'Stable'), ('Original', 'SampleA'), ('Victim', 'Victim')):
        cmds.polyCube(name=name, constructionHistory=False)
        roles[role] = uuid(cmds, '|' + name)
    paths = inventory(cmds, roles)
    for name, (marker, owners) in SETS.items():
        if owners:
            node = cmds.sets([paths[key]['path'] for key in owners], name=name, text=marker)
        else:
            node = cmds.sets(empty=True, name=name, text=marker)
        assert node == name
    cmds.select(clear=True)
    return roles


def change(cmds, step, roles):
    if step == 'duplicate':
        root, = cmds.duplicate('|SampleA')
        roles['Duplicate'] = uuid(cmds, root)
    elif step == 'instance':
        root, = cmds.instance('|SampleA')
        roles['Instance'] = uuid(cmds, root)
    elif step == 'rename':
        cmds.rename('|SampleA', 'Renamed')
        assert uuid(cmds, '|Renamed') == roles['Original']
    elif step == 'reparent':
        cmds.createNode('transform', name='Folder', skipSelect=True)
        cmds.parent('|Renamed', '|Folder')
        assert uuid(cmds, '|Folder|Renamed') == roles['Original']
    elif step == 'replacement':
        for name, role in (('Renamed', 'SameName'), ('SampleA', 'OldPath')):
            cmds.polyCube(name=name, constructionHistory=False)
            roles[role] = uuid(cmds, '|' + name)
    elif step == 'deleteOriginal':
        cmds.delete('|Folder|Renamed')
    elif step == 'deleteLast':
        cmds.delete('|Victim')
    else:
        assert step == 'initial'
    cmds.select(clear=True)


def probe(stage):
    profile = Path(os.environ['MAYA_APP_DIR']).resolve(strict=True).parent
    assert stage == profile.name and stage in ('seed', *ref.FORMATS)
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    os.chdir(profile)
    import maya.standalone
    maya.standalone.initialize(name='python')
    try:
        from maya import cmds
        import maya.api.OpenMaya as om
        assert cmds.about(batch=True) and cmds.about(apiVersion=True) == ref.API
        assert Path(cmds.internalVar(userAppDir=True)).resolve() == profile / 'MAYA_APP_DIR'
        plugins = {p: cmds.pluginInfo(p, query=True, autoload=True)
                   for p in cmds.pluginInfo(query=True, listPlugins=True) or []}
        assert not any(plugins.values()), plugins
        ref.write(profile / 'environment.json', dict(api=ref.API, plugins=plugins))
        root = profile.parent
        roles = build(cmds) if stage == 'seed' else {}
        observations = {}
        for step in STEPS:
            print('BEGIN', stage, step, flush=True)
            if stage == 'seed':
                change(cmds, step, roles)
            else:
                roles = ref.read(root / 'seed' / (step + '.json'))['known']
                path = root / (step + '.' + stage)
                cmds.file(path.as_posix(), open=True, force=True, prompt=False, executeScriptNodes=False)
            data = capture(cmds, om, roles)
            ref.write(profile / (step + '.json'), data)
            if step == 'initial':
                initial = data
            observations[step] = validate(step, data, initial)
            ref.write(profile / 'observations.json', observations)
            if stage == 'seed':
                for ext, kind in ref.FORMATS.items():
                    path = root / (step + '.' + ext)
                    assert not path.exists()
                    cmds.file(rename=path.as_posix())
                    cmds.file(save=True, type=kind, prompt=False)
            print('OBSERVED', stage, step, data['sets']['BookmarkOnly']['roles'], flush=True)
        print('MAYA_ISOLATE_MEMBERS_PASS', stage, flush=True)
    finally:
        maya.standalone.uninitialize()


def launch(args):
    from axismeld_monitor_runner import run_private

    binary = args.mayapy.resolve(strict=True)
    root = args.output.resolve()
    assert sys.platform == 'win32' and binary.name.lower() == 'mayapy.exe'
    assert not root.is_relative_to(binary.parent) and not args.output.is_symlink()
    root.mkdir(parents=True, exist_ok=False)
    script = Path(__file__).resolve()
    result = dict(passed=False, api=ref.API, script=ref.digest(script), stages={}, files={},
                  fixture=ref.digest(Path(ref.__file__)))
    for stage in ('seed', *ref.FORMATS):
        profile = root / stage
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('MAYA_', 'PYTHON', 'AXISMELD_'))}
        for name in ('MAYA_APP_DIR', 'MAYA_PROJECT', 'MAYA_SCRIPT_PATH', 'MAYA_MODULE_PATH',
                     'MAYA_PLUG_IN_PATH', 'TEMP'):
            folder = profile / name
            folder.mkdir(parents=True)
            env[name] = str(folder)
        prefs = profile / 'MAYA_APP_DIR/2026/prefs'
        prefs.mkdir(parents=True)
        (prefs / 'pluginPrefs.mel').write_text('// no plug-ins\n', encoding='ascii')
        (profile / 'MAYA_SCRIPT_PATH/userSetup.mel').write_text('// no startup commands\n', encoding='ascii')
        env.update(TMP=env['TEMP'], TMPDIR=env['TEMP'], MAYA_SKIP_USERSETUP_PY='1',
                   MAYA_NO_INITIAL_AUTOLOAD_MT='1', MAYA_DISABLE_CIP='1', MAYA_DISABLE_ADP='1',
                   MAYA_NO_HOME='1', PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
                   PYTHONUTF8='1', PYTHONIOENCODING='utf-8', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1')
        log = profile / 'events.log'
        cmd = [str(binary), '-B', str(script), '--probe', stage, '--fixtures', str(args.fixtures.resolve())]
        status = run_private(cmd, env, log, timeout=150)
        result['stages'][stage] = status
        ref.write(root / 'result.json', result)
        assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0, log
        assert b'MAYA_ISOLATE_MEMBERS_PASS' in log.read_bytes() and b'Traceback' not in log.read_bytes(), log
        rows = ref.read(profile / 'observations.json')
        assert set(rows) == set(STEPS)
        if stage == 'seed':
            result['observations'] = rows
            result['files'] = {f'{name}.{ext}': ref.digest(root / f'{name}.{ext}')
                               for name in STEPS for ext in ref.FORMATS}
        else:
            for name in STEPS:
                file = name + '.json'
                assert ref.read(profile / file) == ref.read(root / 'seed' / file), (stage, name)
            assert result['observations'] == rows
        assert all(ref.digest(root / path) == value for path, value in result['files'].items())
        ref.write(root / 'result.json', result)
    result['passed'] = True
    ref.write(root / 'result.json', result)
    print('MAYA_ISOLATE_MEMBERS_COMPLETE', len(result['files']))


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mayapy', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--probe', choices=('seed', 'ma', 'mb'), help=argparse.SUPPRESS)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    import axismeld_maya_merge as ref
    if args.probe:
        probe(args.probe)
    elif args.mayapy and args.output:
        launch(args)
    else:
        parser.error('Provide --mayapy and --output')
