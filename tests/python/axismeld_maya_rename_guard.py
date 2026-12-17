# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Observe native rename guards on one generated Maya file per private session.

Build valid aliases via the chosen adapter before connecting or locking them.
Use the pristine payload for each rename so filtering a protected row on read
cannot accidentally turn its test into a no-op. Start each case by reopening
the same hashed source. Compare native UUIDs, roles, members, plug values,
locks and both directions of connections before and after saving each copy.
An explicit protective rejection must leave the live graph intact. Ordinary
aliases must still rename. Without --guard, record regressions without making
them infrastructure failures. --guard also requires bookmark support.
"""

import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

SCRIPT = Path(__file__).resolve()
ROLES = {'quickSets': ('gCharacterSet', 'axismeldQuickSetName'),
         'isolateSets': ('bookmarkModelView', 'axismeldIsolateSetName')}
CASES = ('input', 'output', 'locked', 'normal')
ORIGINAL = 'axismeldOriginalName'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf8')


def snapshot(c, specs):
    """Compare plugs by identity so renaming does not look like disconnection."""
    def uid(node):
        value, = c.ls(node, uuid=True)
        return value

    def links(plug, incoming):
        result = []
        for remote in c.listConnections(plug, source=incoming, destination=not incoming, plugs=True) or []:
            node, name = remote.split('.', 1)
            result.append(uid(node) + '.' + name)
        return sorted(result)

    def attr(node, name):
        plug = node + '.' + name
        if not c.objExists(plug):
            return None
        return dict(value=c.getAttr(plug), type=c.getAttr(plug, type=True), locked=c.getAttr(plug, lock=True),
                    inputs=links(plug, True), outputs=links(plug, False))

    result = {}
    for kind in ('objectSet', 'transform', 'network'):
        for node in c.ls(exactType=kind) or []:
            key = uid(node)
            if key not in specs:
                continue
            assert key not in result
            row = result[key] = dict(name=node, type=kind, attr=attr(node, specs[key]))
            if kind == 'objectSet':
                row['text'] = c.sets(node, query=True, text=True)
                row['members'] = sorted(uid(o) for o in c.sets(node, query=True) or [])
    return result


def exercise(c, om, folder, extension, direct):
    worker, quick = direct.worker, direct.quick
    source = folder / ('seed.' + extension)
    c.file(new=True, force=True, executeScriptNodes=False)
    body = c.createNode('transform', name='Body')
    c.addAttr(body, longName=ORIGINAL, attributeType='double')
    c.setAttr(body + '.' + ORIGINAL, 37.25)
    body_id, = c.ls(body, uuid=True)
    specs = {body_id: ORIGINAL}
    graph = direct._Scene(c, om, folder)
    paths, nodes = graph._objects()
    owner = paths['|Body']
    available = {}
    quick.read(graph, nodes, available)
    roles = [key for key in ROLES if key in available]
    assert 'quickSets' in roles
    request = dict(nodes=[])
    for key in roles:
        request[key + 'Version'] = 1
        request[key] = [dict(id='', name=key + ' ' + mode,
                             members=[dict(id=owner, domain='OBJECT', items=[])]) for mode in CASES]
    graph.patch(request)
    catalog = {}
    quick.read(graph, nodes, catalog)
    targets = [('numeric', body_id, 'RenamedBody', dict(nodes=[
        dict(id=owner, name='RenamedBody', type='EMPTY', parent=None, changes=['name'])]))]
    for key in roles:
        marker, field = ROLES[key]
        rows = {g['name']: g for g in catalog[key]}
        assert len(rows) == len(CASES)
        for mode in CASES:
            case = key + '_' + mode
            row = rows[key + ' ' + mode]
            token = row['id']
            node, = [n for n in c.ls(exactType='objectSet') if c.ls(n, uuid=True) == [token]]
            plug = node + '.' + field
            assert c.sets(node, query=True, text=True) == marker
            raw = c.getAttr(plug)
            assert json.loads(raw) == row['name']
            specs[token] = field
            if mode in ('input', 'output'):
                helper = c.createNode('network', name='Artist_' + case)
                c.addAttr(helper, longName='artistLabel', dataType='string')
                helper_uid, = c.ls(helper, uuid=True)
                specs[helper_uid] = 'artistLabel'
                other = helper + '.artistLabel'
                c.setAttr(other, raw, type='string')
                if mode == 'input':
                    c.connectAttr(other, plug)
                else:
                    c.connectAttr(plug, other)
            elif mode == 'locked':
                c.setAttr(plug, lock=True)
            dest = 'Changed_' + case
            targets.append((case, token, dest, {'nodes': [], key + 'Version': 1, key: [dict(row, name=dest)]}))
    before = snapshot(c, specs)
    assert before.keys() == specs.keys()
    assert before[body_id]['attr']['value'] == 37.25
    for case, token, _, _ in targets[1:]:
        entry = before[token]
        assert entry['members'] == [body_id]
        for field, suffix in (('inputs', '_input'), ('outputs', '_output'), ('locked', '_locked')):
            assert bool(entry['attr'][field]) == case.endswith(suffix), entry
    assert not source.exists()
    worker._write(c, None, source)
    checksum = digest(source)
    report = dict(roles=roles, original=checksum, before=before, cases={})
    for case, token, dest, patch in targets:
        worker._read(c, None, source)
        assert snapshot(c, specs) == before, case
        graph = direct._Scene(c, om, folder)
        normal = case.endswith('_normal')
        expected = deepcopy(before)
        expected[token]['name'] = dest
        if normal:
            expected[token]['attr'] = None
        path = folder / (case + '.' + extension)
        assert not path.exists()
        try:
            graph.patch(deepcopy(patch))
        except (ValueError, RuntimeError) as exc:
            after = snapshot(c, specs)
            error = str(exc)
            explicit = any(word in error.lower() for word in (
                'protect', 'attr', 'connect', 'lock', 'name_conflict', 'alias', 'originalname',
                'read-only', 'readonly', '属性', '保护', '冲突', '连接', '锁定'))
            record = dict(outcome='rejected', error=error, unchanged=after == before,
                          safe=not normal and explicit and after == before)
            assert not path.exists()
        else:
            live = snapshot(c, specs)
            worker._write(c, None, path)
            copy_hash = digest(path)
            worker._read(c, None, path)
            after = snapshot(c, specs)
            assert digest(path) == copy_hash
            record = dict(outcome='saved', sha256=copy_hash, safe=live == expected == after)
            if live != after:
                record['live'] = live
        if not record['safe']:
            record['observed'] = after
        assert digest(source) == checksum
        report['cases'][case] = record
        dump(folder / 'checks.json', report)
        print(case, record['outcome'], record['safe'], record.get('error', ''), flush=True)
    worker._read(c, None, source)
    assert digest(source) == checksum and snapshot(c, specs) == before
    report['safe'] = all(item['safe'] for item in report['cases'].values())
    dump(folder / 'checks.json', report)


def probe(args):
    folder = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert folder.name == args.extension and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    os.chdir(folder)
    # Stage overlays may omit the unchanged file I/O helper. Both reviewed
    # adapter modules must still come from --exchange, never from the fallback.
    exchange = args.exchange.resolve(strict=True)
    sys.path[:0] = [str(exchange), str(args.fixtures.resolve(strict=True).parents[1] / 'scripts/modules/axismeld/exchange')]
    import maya_direct as direct
    for module in (direct, direct.quick):
        assert Path(module.__file__).resolve().parent == exchange
    dump(folder / 'modules.json', {m.__name__: dict(path=m.__file__, sha256=digest(Path(m.__file__)))
                                   for m in (direct, direct.quick, direct.worker)})
    import maya.standalone
    maya.standalone.initialize(name='python')
    try:
        import maya.cmds as c
        import maya.api.OpenMaya as om
        assert c.about(batch=True) and c.about(apiVersion=True) == 20260200
        assert Path(c.internalVar(userAppDir=True)).resolve() == folder / 'MAYA_APP_DIR'
        assert not any(c.pluginInfo(p, query=True, autoload=True) for p in c.pluginInfo(query=True, listPlugins=True) or [])
        exercise(c, om, folder, args.extension, direct)
    finally:
        maya.standalone.uninitialize()
    print('RENAME_PROBE_COMPLETE', flush=True)


def launch(args):
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_exchange_roundtrip import environment, read
    from axismeld_monitor_runner import run_private
    binary = args.mayapy.resolve(strict=True)
    exchange = args.exchange.resolve(strict=True)
    root = args.output.resolve()
    assert sys.platform == 'win32' and binary.name.lower() == 'mayapy.exe'
    assert not any(root.is_relative_to(p) for p in (binary.parent, exchange, fixtures, SCRIPT.parent))
    root.mkdir(parents=True)
    folder = root / args.extension
    folder.mkdir()
    local = folder / 'probe.py'
    shutil.copyfile(SCRIPT, local)
    log = folder / 'events.log'
    cmd = [str(binary), '-B', str(local), '--probe', '--extension', args.extension,
           '--exchange', str(exchange), '--fixtures', str(fixtures)]
    status = run_private(cmd, environment(folder, binary, True), log, timeout=240)
    report = dict(completed=False, guard=args.guard, extension=args.extension, status=status,
                  script=digest(local), exchange=str(exchange))
    dump(root / 'result.json', report)
    assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0, log
    assert b'RENAME_PROBE_COMPLETE' in log.read_bytes() and b'Traceback' not in log.read_bytes(), log
    checks = read(folder / 'checks.json')
    failed = [k for k, value in checks['cases'].items() if not value['safe']]
    report.update(completed=True, roles=checks['roles'], unsafe=failed, modules=read(folder / 'modules.json'),
                  guarded=checks['safe'] and set(checks['roles']) == set(ROLES))
    dump(root / 'result.json', report)
    print(root, 'roles', checks['roles'], 'unsafe', failed, 'guarded', report['guarded'])
    if args.guard and not report['guarded']:
        raise SystemExit('Rename guard failed, see ' + str(folder / 'checks.json'))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--exchange', type=Path, required=True)
    parser.add_argument('--extension', choices=('ma', 'mb'), default='ma')
    parser.add_argument('--mayapy', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--guard', action='store_true')
    parser.add_argument('--probe', action='store_true', help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.probe:
        probe(options)
    elif options.mayapy and options.output:
        launch(options)
    else:
        parser.error('Supply --mayapy and --output')
