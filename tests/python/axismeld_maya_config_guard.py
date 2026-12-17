# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One synthetic Maya format, three private mayapy sessions, no existing projects.

Seed an ordinary batch save with one live native reference, two unrelated
local objects, animation and a non-default playback range. Use the unmodified
batch layout so even the source has no exportedFrom entry. PATCH the local
animated transform by its native path through maya_direct.run. Independently
reopen source and copy with script nodes disabled. Compare their persisted
settings as typed values and digests only. The separate UI fixture covers
real panel content. No panel text is evaluated or emitted by this probe.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

SCRIPT = Path(__file__).resolve()
NODES = ('uiConfigurationScriptNode', 'sceneConfigurationScriptNode')
TIMES = (11, 23, 47)
VALUES = (-3.5, 7.25, 1.5)
RANGE = (11, 47, 5, 63)
STAGES = ('seed', 'patch', 'audit')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf8')


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def uuid(c, node):
    value, = c.ls(node, uuid=True)
    assert value
    return value


def config(c, name):
    assert c.nodeType(name) == 'script' and not c.referenceQuery(name, isNodeReferenced=True)
    fields = {}
    for key in ('before', 'after', 'scriptType', 'sourceType'):
        attr = name + '.' + key
        value = c.getAttr(attr)
        kind = c.getAttr(attr, type=True)
        if key in ('before', 'after'):
            assert kind == 'string' and (value is None or isinstance(value, str))
            raw = (value or '').encode('utf8')
            if key == 'before':
                assert raw, name
            value = dict(unset=value is None, length=len(raw), sha256=hashlib.sha256(raw).hexdigest())
        fields[key] = dict(type=kind, value=value)
    return dict(uuid=uuid(c, name), type=c.nodeType(name), fields=fields)


def timeline(c):
    # With script nodes disabled, UI playbackOptions may simply reflect the
    # previous open. Inspect only Maya's persisted four-number record.
    words = (c.getAttr(NODES[1] + '.before') or '').strip().rstrip(';').split()
    assert len(words) == 9 and words[0] == 'playbackOptions'
    assert words[1::2] == ['-min', '-max', '-ast', '-aet']
    try:
        numbers = tuple(map(float, words[2::2]))
    except ValueError:
        raise AssertionError('Invalid numeric playback range') from None
    assert numbers == RANGE, numbers
    unit = c.currentUnit(query=True, time=True)
    assert unit == 'pal', unit
    return dict(unit=unit, playback=list(numbers))


def reference(c, path):
    found, = c.file(query=True, reference=True) or []
    assert Path(found).resolve(strict=True) == path
    ref = c.referenceQuery(found, referenceNode=True)
    assert c.nodeType(ref) == 'reference' and c.referenceQuery(ref, isLoaded=True)
    resolved = c.referenceQuery(ref, filename=True, withoutCopyNumber=True)
    assert Path(resolved).resolve(strict=True) == path
    namespace = c.referenceQuery(ref, namespace=True)
    assert namespace.lstrip(':') == 'Rig'
    members = sorted(c.referenceQuery(ref, nodes=True, dagPath=True) or [])
    expected = ('|Rig:Part', '|Rig:Part|Rig:PartShape')
    for node in expected:
        assert c.objExists(node) and c.referenceQuery(node, isNodeReferenced=True)
        assert c.referenceQuery(node, referenceNode=True) == ref
        assert any(item.split('|')[-1] == node.split('|')[-1] for item in members), members
    assert c.nodeType(expected[1]) == 'mesh' and c.polyEvaluate(expected[0], vertex=True) == 8
    return dict(path=resolved, unresolved=c.referenceQuery(ref, filename=True, unresolvedName=True),
                namespace=namespace, node=ref, members=members)


def animation(c, path):
    plug = path + '.translateX'
    curve, = c.listConnections(plug, source=True, destination=False, type='animCurve') or []
    times = c.keyframe(curve, query=True, timeChange=True)
    values = c.keyframe(curve, query=True, valueChange=True)
    assert tuple(times) == TIMES and tuple(values) == VALUES, (times, values)
    return dict(uuid=uuid(c, curve), type=c.nodeType(curve), times=times, values=values,
                incoming=c.keyTangent(curve, query=True, inTangentType=True),
                outgoing=c.keyTangent(curve, query=True, outTangentType=True),
                samples=[round(c.getAttr(plug, time=t), 7) for t in (11, 18, 23, 34, 47)])


def snapshot(c, path, asset, changed):
    c.file(new=True, force=True, executeScriptNodes=False)
    c.file(path.as_posix(), open=True, force=True, executeScriptNodes=False, prompt=False)
    local = '|Renamed' if changed else '|Mover'
    assert c.objExists(local) and not c.objExists('|Mover' if changed else '|Renamed')
    assert not c.referenceQuery(local, isNodeReferenced=True)
    assert not c.fileInfo('exportedFrom', query=True), 'Unexpected exportedFrom metadata'
    result = dict(local=uuid(c, local), untouched=uuid(c, '|Anchor'), reference=reference(c, asset),
                  animation=animation(c, local), timeline=timeline(c), exportedFrom=False,
                  config={name: config(c, name) for name in NODES})
    assert len({v['uuid'] for v in result['config'].values()}) == 2
    return result


def seed(c, asset, source):
    kind = 'mayaAscii' if source.suffix == '.ma' else 'mayaBinary'

    def save(path):
        assert not path.exists()
        c.file(rename=path.as_posix())
        c.file(save=True, type=kind, prompt=False)
        assert path.stat().st_size > 0

    c.file(new=True, force=True, executeScriptNodes=False)
    c.polyCube(name='Part', constructionHistory=False)
    save(asset)
    c.file(new=True, force=True, executeScriptNodes=False)
    c.file(asset.as_posix(), reference=True, namespace='Rig', type=kind, executeScriptNodes=False, prompt=False)
    c.currentUnit(time='pal')
    c.playbackOptions(minTime=RANGE[0], maxTime=RANGE[1], animationStartTime=RANGE[2], animationEndTime=RANGE[3])
    c.createNode('transform', name='Anchor')
    c.createNode('transform', name='Mover')
    for time, value in zip(TIMES, VALUES):
        c.setKeyframe('Mover', attribute='translateX', time=time, value=value,
                      inTangentType='linear', outTangentType='linear')
    save(source)
    baseline = snapshot(c, source, asset, False)
    assert baseline['local'] == uuid(c, '|Mover')
    return baseline


def probe(args):
    work = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert work.name == args.probe and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    os.chdir(work)
    root = work.parent
    asset, source, target = (root / (n + '.' + args.extension) for n in ('asset', 'source', 'patched'))
    if args.probe == 'patch':
        # The stage is an overlay. Allow only unchanged helpers to come from
        # the repository when maya_worker.py is absent from --exchange.
        fallback = args.fixtures.resolve(strict=True).parents[1] / 'scripts/modules/axismeld/exchange'
        exchange = args.exchange.resolve(strict=True)
        sys.path[:0] = [str(exchange), str(fallback)]
        import maya_direct as direct
        assert Path(direct.__file__).resolve().parent == exchange
        modules = {m.__name__: dict(file=m.__file__, sha256=digest(Path(m.__file__)))
                   for m in (direct, direct.worker, direct.quick)}
        uid = read(root / 'seed/checks.json')['local']
        payload = work / 'payload.json'
        node = dict(id=uid + ':|Mover', type='EMPTY', parent=None, name='Renamed', changes=['name'])
        dump(payload, dict(version=1, fps=25, start=RANGE[0], end=RANGE[1], nodes=[node]))
        job = dict(mode='PATCH', source=str(source), target=str(target), payload=str(payload))
        job_path = work / 'job.json'
        dump(job_path, job)
        os.environ['AXISMELD_EXCHANGE_JOB'] = str(job_path)
        assert not target.exists()
        info = direct.run(job)
        assert target.is_file() and digest(source) != digest(target)
        dump(work / 'checks.json', dict(modules=modules, objects=info['objects'], meshes=info['meshes']))
        return

    import maya.standalone
    maya.standalone.initialize(name='python')
    try:
        import maya.cmds as c
        assert c.about(batch=True) and c.about(apiVersion=True) == 20260200
        assert Path(c.internalVar(userAppDir=True)).resolve() == work / 'MAYA_APP_DIR'
        assert not any(c.pluginInfo(p, query=True, autoload=True) for p in c.pluginInfo(query=True, listPlugins=True) or [])
        if args.probe == 'seed':
            dump(work / 'checks.json', seed(c, asset, source))
        else:
            original = snapshot(c, source, asset, False)
            expected = read(root / 'seed/checks.json')
            dump(work / 'original.json', original)
            assert original == expected, 'Source state changed before independent audit'
            actual = snapshot(c, target, asset, True)
            dump(work / 'checks.json', actual)
            assert original == actual, [key for key in original if original[key] != actual.get(key)]
        c.file(new=True, force=True, executeScriptNodes=False)
    finally:
        maya.standalone.uninitialize()


def launch(args):
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_exchange_roundtrip import environment
    from axismeld_monitor_runner import run_private
    exe = args.mayapy.resolve(strict=True)
    exchange = args.exchange.resolve(strict=True)
    root = args.output.resolve()
    assert sys.platform == 'win32' and exe.name.lower() == 'mayapy.exe'
    assert not any(root.is_relative_to(p) for p in (exe.parent, fixtures, exchange, SCRIPT.parent))
    assert not str(root).startswith('\\\\') and not any(ch in str(root) for ch in ';$%#')
    root.mkdir(parents=True)
    report = dict(passed=False, extension=args.extension, script=digest(SCRIPT), exchange=str(exchange),
                  binary=digest(exe), stages={}, files={})
    for stage in STAGES:
        folder = root / stage
        folder.mkdir()
        local = folder / 'probe.py'
        shutil.copyfile(SCRIPT, local)
        cmd = [str(exe), '-B', str(local), '--probe', stage, '--extension', args.extension,
               '--fixtures', str(fixtures), '--exchange', str(exchange)]
        log = folder / 'events.log'
        print(stage, log, flush=True)
        status = run_private(cmd, environment(folder, exe, True), log, timeout=240)
        report['stages'][stage] = status
        dump(root / 'result.json', report)
        assert all(digest(root / k) == v for k, v in report['files'].items()), 'Native input was changed'
        text = log.read_bytes()
        assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0, log
        assert ('CONFIG_GUARD_OK ' + stage).encode() in text and b'Traceback' not in text, log
        status['checks'] = read(folder / 'checks.json')
        for stem in {'seed': ('asset', 'source'), 'patch': ('patched',), 'audit': ()}[stage]:
            name = stem + '.' + args.extension
            report['files'][name] = digest(root / name)
        dump(root / 'result.json', report)
    report['passed'] = True
    dump(root / 'result.json', report)
    print('CONFIG_GUARD_PASS', args.extension, root, flush=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--exchange', type=Path, required=True)
    parser.add_argument('--extension', choices=('ma', 'mb'), required=True)
    parser.add_argument('--mayapy', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--probe', choices=STAGES, help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.probe:
        probe(options)
        print('CONFIG_GUARD_OK', options.probe, flush=True)
    elif options.mayapy and options.output:
        launch(options)
    else:
        parser.error('Supply --mayapy and --output')
