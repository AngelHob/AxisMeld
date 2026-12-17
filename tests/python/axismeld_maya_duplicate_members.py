# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Observe component membership after native Maya copies, separately from expanded selection."""

import argparse
import os
from pathlib import Path
import sys


CASES = ('duplicate', 'instance')
GROUPS = {'Vertices': ('.vtx[6]',), 'Edges': ('.e[2]',), 'Faces': ('.f[0]',), 'Whole': ('',)}
GROUPS['Combined'] = GROUPS['Vertices'] + GROUPS['Edges'] + GROUPS['Faces']


def group(cmds, om, name, owners):
    assert cmds.nodeType(name) == 'objectSet' and cmds.sets(name, query=True, text=True) == iso.QUICK
    domains = {om.MFn.kMeshVertComponent: 'vtx', om.MFn.kMeshEdgeComponent: 'e',
               om.MFn.kMeshPolygonComponent: 'f'}
    native = om.MFnSet(om.MSelectionList().add(name).getDependNode(0)).getMembers(False)
    iterator = om.MItSelectionList(native)
    roles = {}
    while not iterator.isDone():
        assert iterator.itemType() == om.MItSelectionList.kDagSelectionItem
        dag, component = iterator.getComponent()
        path = dag.fullPathName()
        role, = [key for key, row in owners.items()
                 if (path == row['path'] if component.isNull() else path in row['shapes'])]
        if component.isNull():
            suffixes = ['']
        else:
            part = om.MFnSingleIndexedComponent(component)
            assert not part.isComplete
            suffixes = [f'.{domains[component.apiType()]}[{index}]' for index in part.getElements()]
        assert suffixes
        roles.setdefault(role, []).extend(suffixes)
        iterator.next()
    roles = {k: sorted(items) for k, items in roles.items()}
    cmds.select(name, replace=True)
    expanded = sorted(cmds.ls(selection=True, long=True, flatten=True) or [])
    cmds.select(clear=True)
    # Preserve the incoming instObjGroups[index] plugs as an independent check.
    # Short source node names alone cannot distinguish paths to a shared shape.
    incoming = sorted(cmds.listConnections(name + '.dagSetMembers', source=True, destination=False,
                                           plugs=True) or [])
    return dict(uuid=iso.uuid(cmds, name), roles=roles, expanded=expanded, incoming=incoming,
                raw=sorted(cmds.sets(name, query=True) or []))


def capture(cmds, om, ids, groups):
    owners = iso.inventory(cmds, ids)
    assert set(owners) == set(ids)
    for row in owners.values():
        shape, = row['shapes']
        row['instanceNumber'] = om.MSelectionList().add(shape).getDagPath(0).instanceNumber()
    return dict(owners=owners, groups={name: group(cmds, om, name, owners) for name in groups})


def measure(cmds, om, root, profile, case):
    cmds.file(new=True, force=True, executeScriptNodes=False)
    cmds.polyCube(name='Panel', constructionHistory=False)
    ids = {'Original': iso.uuid(cmds, '|Panel')}
    for name, items in GROUPS.items():
        assert cmds.sets(['|Panel' + suffix for suffix in items], name=name, text=iso.QUICK) == name
    before = capture(cmds, om, ids, GROUPS)
    ref.write(profile / f'{case}-before.json', before)
    for name, items in GROUPS.items():
        assert before['groups'][name]['roles'] == {'Original': sorted(items)}
    cmds.select(clear=True)
    copy, = getattr(cmds, case)('|Panel')
    ids['Copy'] = iso.uuid(cmds, copy)
    cmds.select(clear=True)
    after = capture(cmds, om, ids, GROUPS)
    ref.write(profile / f'{case}-after.json', after)
    owners = after['owners']
    assert owners['Original'] == before['owners']['Original']
    assert owners['Original']['uuid'] != owners['Copy']['uuid']
    shared = list(owners['Original']['shapes'].values()) == list(owners['Copy']['shapes'].values())
    assert shared == (case == 'instance')
    if shared:
        assert owners['Original']['instanceNumber'] != owners['Copy']['instanceNumber']
    for name, row in after['groups'].items():
        original = before['groups'][name]
        assert row['uuid'] == original['uuid']
        assert row['roles']['Original'] == original['roles']['Original']

    for ext, kind in ref.FORMATS.items():
        path = root / f'{case}.{ext}'
        assert not path.exists()
        cmds.file(rename=path.as_posix())
        cmds.file(save=True, type=kind, prompt=False)
    for ext in ref.FORMATS:
        path = root / f'{case}.{ext}'
        digest = ref.digest(path)
        cmds.file(new=True, force=True, executeScriptNodes=False)
        cmds.file(path.as_posix(), open=True, force=True, prompt=False, executeScriptNodes=False,
                  loadReferenceDepth='none')
        reopened = capture(cmds, om, ids, GROUPS)
        ref.write(profile / f'{case}-{ext}.json', reopened)
        assert digest == ref.digest(path)
        assert reopened['owners'] == owners, (case, ext, 'owners')
        for name, row in reopened['groups'].items():
            for key in ('uuid', 'roles', 'expanded'):
                assert row[key] == after['groups'][name][key], (case, ext, name, key)
    return {name: dict(members=row['roles'], expanded=row['expanded'], incoming=row['incoming'])
            for name, row in after['groups'].items()}


def probe():
    profile = Path(os.environ['MAYA_APP_DIR']).resolve(strict=True).parent
    assert profile.name == 'probe' and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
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
        ref.write(profile / 'environment.json', dict(api=ref.API, plugins=plugins))
        assert not any(plugins.values()), plugins
        observations = {}
        for case in CASES:
            print('BEGIN', case, flush=True)
            observations[case] = measure(cmds, om, profile.parent, profile, case)
            ref.write(profile / 'observations.json', observations)
        print('MAYA_DUPLICATE_MEMBERS_PASS', flush=True)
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
    profile = root / 'probe'
    result = dict(passed=False, api=ref.API, script=ref.digest(script),
                  fixtures={m.__name__: ref.digest(Path(m.__file__)) for m in (ref, iso)})
    ref.write(root / 'result.json', result)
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
    cmd = [str(binary), '-B', str(script), '--probe', '--fixtures', str(args.fixtures.resolve())]
    status = result['stage'] = run_private(cmd, env, log, timeout=150)
    ref.write(root / 'result.json', result)
    assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0, log
    assert b'MAYA_DUPLICATE_MEMBERS_PASS' in log.read_bytes() and b'Traceback' not in log.read_bytes(), log
    result['observations'] = ref.read(profile / 'observations.json')
    assert set(result['observations']) == set(CASES)
    result['files'] = {f'{case}.{ext}': ref.digest(root / f'{case}.{ext}')
                       for case in CASES for ext in ref.FORMATS}
    result['passed'] = True
    ref.write(root / 'result.json', result)
    print('MAYA_DUPLICATE_MEMBERS_COMPLETE', len(result['files']))


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mayapy', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--probe', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    import axismeld_maya_merge as ref
    import axismeld_maya_isolate_members as iso
    if args.probe:
        probe()
    elif args.mayapy and args.output:
        launch(args)
    else:
        parser.error('Provide --mayapy and --output')
