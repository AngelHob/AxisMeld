# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reopen only trusted scope fixtures produced by axismeld_excluded_sets.py."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys


SCRIPT = Path(__file__).resolve()
FORMATS = {'ma': 'mayaAscii', 'mb': 'mayaBinary'}


def audit(work, ext):
    path = work / ('scope.' + ext)
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert path.is_file() and not path.is_symlink() and path.resolve() == path
    os.chdir(work)
    import maya.standalone
    maya.standalone.initialize(name='python')
    try:
        import maya.cmds as c
        assert c.about(batch=True) and Path(c.internalVar(userAppDir=True)).resolve() == work / 'MAYA_APP_DIR'
        assert not any(c.pluginInfo(p, query=True, autoload=True)
                       for p in c.pluginInfo(query=True, listPlugins=True) or [])
        c.file(path.as_posix(), open=True, force=True, type=FORMATS[ext], prompt=False,
               executeScriptNodes=False, loadReferenceDepth='none')
        assert Path(c.file(query=True, sceneName=True)).resolve() == path
        assert not c.ls('Private*')
        mesh, = c.ls(type='mesh', long=True)
        assert mesh == '|PublicMesh|PublicMeshShape'
        assert c.polyEvaluate(mesh, vertex=True) == 3 and c.polyEvaluate(mesh, face=True) == 1
        roles = {'PublicPoint': 'gCharacterSet', 'PublicBookmark': 'bookmarkModelView'}
        groups = {g: c.sets(g, query=True, text=True) for g in c.ls(exactType='objectSet') or []}
        assert {g: t for g, t in groups.items() if t in roles.values()} == roles, groups
        members = {}
        for name, component in [('PublicPoint', 'vtx[2]'), ('PublicBookmark', 'f[0]')]:
            item, = c.sets(name, query=True)
            actual, = c.ls(item, long=True, flatten=True, objectsOnly=False)
            assert actual in ('|PublicMesh.' + component, mesh + '.' + component), actual
            members[name] = actual
        data = dict(api=c.about(apiVersion=True), mesh=mesh, roles=roles, members=members)
        (work / 'observed.json').write_text(json.dumps(data, indent=2), encoding='utf8')
    finally:
        maya.standalone.uninitialize()
    print('EXCLUDED_REOPEN_OK', ext, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('seed', 'mayapy', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    args = parser.parse_args()
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_exchange_roundtrip import environment
    from axismeld_monitor_runner import run_private
    from axismeld_maya_bookmark_roundtrip import digest, dump, read

    seed = args.seed.resolve(strict=True)
    mayapy = args.mayapy.resolve(strict=True)
    work = args.output.resolve()
    assert mayapy.name.lower() == 'mayapy.exe' and sys.platform == 'win32'
    assert not any(work.is_relative_to(p) for p in (seed, fixtures, SCRIPT.parent, mayapy.parent))
    source, = [p for ext in FORMATS if (p := seed / ('scope.' + ext)).is_file()]
    assert not source.is_symlink() and source.resolve() == source and source.stat().st_size > 0
    report, plan = read(seed / 'report.json'), read(seed / 'plan.json')
    assert report['ok'] and report['quick_sets'] == report['face_bookmarks'] == report['objects'] == 1
    assert len(plan['warnings']) == 3 and all('OUT_OF_SCOPE' in w and w in report['warnings']
                                              for w in plan['warnings'])
    assert 'Private' not in json.dumps(plan) and len(plan['nodes']) == 1
    work.mkdir(parents=True, exist_ok=False)
    checksum = digest(source)
    target = work / source.name
    local = work / 'check.py'
    shutil.copyfile(source, target)
    shutil.copyfile(SCRIPT, local)
    assert checksum == digest(target) and digest(local) == digest(SCRIPT)
    log = work / 'events.log'
    cmd = [str(mayapy), '-B', str(local), '--audit', source.suffix[1:]]
    status = run_private(cmd, environment(work, mayapy, True), log, timeout=360)
    status.update(passed=False, source=checksum, script=digest(local), mayapy=digest(mayapy))
    dump(work / 'result.json', status)
    assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0, log
    raw = log.read_bytes()
    assert b'EXCLUDED_REOPEN_OK' in raw and b'Traceback' not in raw and digest(source) == digest(target) == checksum
    status.update(passed=True, observed=read(work / 'observed.json'))
    dump(work / 'result.json', status)
    print('REOPEN_PASS', source.suffix, status['observed'], flush=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    if sys.argv[1:2] == ['--audit'] and len(sys.argv) == 3 and sys.argv[2] in FORMATS:
        audit(Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True), sys.argv[2])
    else:
        main()
