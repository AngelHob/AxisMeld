# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Measure Copy, Instance and Reference edits in one private synthetic Max 2026 session.

Use --guard to skip raw propagation and require safe adapter behavior. Repeat
--case to narrow a follow-up to the affected pairs. No existing scene is accepted.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import secrets
import shutil
import sys
import traceback


SCRIPT = Path(__file__).resolve()
CASES = ('copy', 'instance', 'reference', 'bend')
NONCE = 'AXISMELD_MAX_SHARED_PROBE'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    with path.open('x', encoding='utf8') as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False, allow_nan=False)


def seed(rt, cases):
    pairs = {}
    for i, case in enumerate(cases):
        a = rt.Box(width=10, length=12, height=16, pos=rt.Point3(i * 50, 0, 0))
        rt.convertToPoly(a)
        if case == 'copy':
            b = rt.copy(a)
        elif case == 'instance':
            b = rt.instance(a)
        else:
            b = rt.reference(a)
        a.name, b.name = case + '_A', case + '_B'
        b.pos = rt.Point3(i * 50, 25, 0)
        if case == 'bend':
            rt.addModifier(b, rt.Bend(angle=25))
        pairs[case] = [int(a.handle), int(b.handle)]
    return pairs


def point(v):
    return [float(v.x), float(v.y), float(v.z)]


def vertices(rt, base):
    return [point(rt.polyOp.getVert(base, k)) for k in range(1, rt.polyOp.getNumVerts(base) + 1)]


def inspect(rt, node):
    from pymxs import byref

    base = node.baseObject
    count, instances = rt.instanceMgr.getInstances(node, byref(None))
    state = dict(handle=int(node.handle), name=str(node.name), pos=point(node.pos),
                 base=int(rt.getHandleByAnim(base)), baseClass=str(rt.classOf(base)),
                 modifiers=[str(rt.classOf(m)) for m in node.modifiers],
                 instanceCount=int(count), instances=sorted(int(n.handle) for n in (instances or ())),
                 vertices=vertices(rt, base))
    # Preserve raw observations, even if an optional host query is unavailable.
    for key, options in [('dependents', {}), ('baseOnly', {'baseObjectOnly': True})]:
        try:
            state[key] = sorted(int(n.handle) for n in rt.refs.dependentNodes(base, **options))
        except (AttributeError, TypeError, RuntimeError, ValueError) as exc:
            state[key] = dict(error=str(exc))
    evaluated = node.mesh
    state['evaluated'] = [point(rt.getVert(evaluated, k)) for k in range(1, rt.getNumVerts(evaluated) + 1)]
    return state


def snapshot(rt, pairs):
    assert sorted(int(n.handle) for n in rt.objects) == sorted(h for pair in pairs.values() for h in pair)
    return {case: [inspect(rt, rt.maxOps.getNodeByHandle(h)) for h in pair] for case, pair in pairs.items()}


def stable(rows):
    # Animatable handles identify shared bases within a load only.
    return {case: dict(shared=a['base'] == b['base'],
                       nodes=[{k: v for k, v in n.items() if k != 'base'} for n in (a, b)])
            for case, (a, b) in rows.items()}


def move(rt, adapter, node):
    base = node.baseObject
    offset = node.objectTransform * rt.inverse(node.transform)
    scale = adapter._scale()
    values = [adapter._point(rt.polyOp.getVert(base, k) * offset, scale)
              for k in range(1, rt.polyOp.getNumVerts(base) + 1)]
    values[0][0] += 2 * scale
    faces = [[int(v) - 1 for v in rt.polyOp.getFaceVerts(base, i)]
             for i in range(1, rt.polyOp.getNumFaces(base) + 1)]
    return dict(vertices=values, faces=faces)


def patch(adapter, node, field, value):
    row = dict(id=str(node.handle), type='MESH', parent=None, changes=[field])
    row['mesh' if field == 'vertices' else 'name'] = value
    try:
        adapter._apply(dict(nodes=[row]), True, set())
    except ValueError as exc:
        return dict(status='refused', reason=str(exc))
    return dict(status='applied')


def measure(rt, folder, job):
    sys.path.insert(0, str(folder))
    import max_direct as adapter

    assert Path(adapter.__file__).resolve() == folder / 'max_direct.py'
    assert Path(adapter.named_sets.__file__).resolve() == folder / 'max_named_sets.py'
    version = list(rt.maxVersion())
    if version[0] != 28000:
        raise RuntimeError('Only Max 2026 is supported')
    quiet = rt.name('noPrompt')
    report = dict(version=version, hashes={}, steps={}, checks={}, edits={})
    checks, steps = report['checks'], report['steps']

    def save(key):
        path = folder / (key + '.max')
        if os.path.lexists(path) or not rt.saveMaxFile(str(path), useNewFile=False, quiet=True):
            raise RuntimeError('Cannot save ' + key)
        report['hashes'][key] = digest(path)

    def load(key):
        path = folder / (key + '.max')
        assert not path.is_symlink() and digest(path) == report['hashes'][key]
        rt.resetMaxFile(quiet)
        if not rt.loadMaxFile(str(path), useFileUnits=True, allowPrompts=False, quiet=True):
            raise RuntimeError('Cannot reopen ' + key)

    def capture(key):
        rows = steps[key] = snapshot(rt, pairs)
        write(folder / (key + '.json'), rows)
        return rows

    rt.resetMaxFile(quiet)
    rt.units.SystemType = rt.name('centimeters')
    rt.units.SystemScale = 1.0
    pairs = seed(rt, job['cases'])
    initial = capture('initial')
    save('seed')
    load('seed')
    before = capture('reopened')
    checks['seedReopened'] = stable(initial) == stable(before)
    checks['independentPairs'] = len({a['base'] for a, b in before.values()}) == len(pairs)
    for case, (a, b) in before.items():
        checks[case + '.fixture'] = (
            (a['base'] == b['base']) == (case != 'copy') and a['vertices'] == b['vertices'] and
            not a['modifiers'] and [s.lower() for s in b['modifiers']] == (['bend'] if case == 'bend' else []))
    if not job['guard']:
        for first, _ in pairs.values():
            node = rt.maxOps.getNodeByHandle(first)
            base = node.baseObject
            rt.polyOp.setVert(base, 1, rt.polyOp.getVert(base, 1) + rt.Point3(2, 0, 0))
            rt.update(node)
        del node, base
        raw = capture('propagation')
        for case, (a, b) in raw.items():
            left, right = before[case]
            checks[case + '.propagated'] = (a['vertices'] != left['vertices'] and
                                             (b['vertices'] != right['vertices']) == (case != 'copy'))
        load('seed')
        restored = snapshot(rt, pairs)
        assert stable(restored) == stable(before)
        before = restored

    for case, (first, _) in pairs.items():
        node = rt.maxOps.getNodeByHandle(first)
        edit = report['edits'][case] = dict(expected='applied' if case == 'copy' else 'refused')
        edit['vertices'] = patch(adapter, node, 'vertices', move(rt, adapter, node))
        checks[case + '.guard'] = edit['vertices']['status'] == edit['expected']
    changed = capture('vertices')
    for case, (a, b) in changed.items():
        left, right = before[case]
        expected = [v[:] for v in left['vertices']]
        if case == 'copy':
            expected[0][0] += 2
        edit = report['edits'][case]
        edit['peerBaseChanged'] = b['vertices'] != right['vertices']
        edit['peerEvaluatedChanged'] = b['evaluated'] != right['evaluated']
        target = dict(left, vertices=expected)
        if case == 'copy':
            target['evaluated'] = a['evaluated']
            checks['copy.evaluated'] = a['evaluated'] != left['evaluated']
        checks[case + '.isolated'] = a == target and b == right
        node = rt.maxOps.getNodeByHandle(pairs[case][0])
        edit['rename'] = patch(adapter, node, 'name', case + '_Renamed')
    del node
    renamed = capture('renamed')
    expected_names = {case: [dict(a, name=case + '_Renamed'), b] for case, (a, b) in changed.items()}
    checks['renameOnly'] = renamed == expected_names
    save('candidate')
    load('candidate')
    checks['candidateReopened'] = stable(capture('candidateReopened')) == stable(renamed)
    checks['filesIntact'] = all(digest(folder / (k + '.max')) == v for k, v in report['hashes'].items())
    report['passed'] = all(checks.values())
    write(folder / 'result.json', report)


def worker():
    from pymxs import runtime as rt

    path = Path(os.environ['AXISMELD_EXCHANGE_JOB']).resolve(strict=True)
    folder = path.parent
    job = json.loads(path.read_text(encoding='utf8'))
    if (SCRIPT != folder / 'probe.py' or path.name != 'job.json' or
            Path(rt.getMAXIniFile()).resolve() != folder / '3dsmax.ini' or job['nonce'] != os.environ[NONCE]):
        raise RuntimeError('Expected dedicated test process with private INI')
    try:
        for name in ('max_direct.py', 'max_named_sets.py', 'native_references.py', 'mesh_patches.py',
                     'max_corner_normals.py'):
            assert digest(folder / name) == job['scripts'][name]
        measure(rt, folder, job)
    except Exception:
        (folder / 'error.txt').write_text(traceback.format_exc(), encoding='utf8')
    finally:
        rt.quitMax(rt.name('noPrompt'), quiet=True)


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--exchange', type=Path, required=True)
    parser.add_argument('--case', choices=CASES, action='append')
    parser.add_argument('--guard', action='store_true', help='Skip raw propagation and require safe patch results')
    args = parser.parse_args()
    source = args.exchange.resolve(strict=True)
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('_probe_exchange', source / '__init__.py',
                                                  submodule_search_locations=[str(source)])
    exchange = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = exchange
    spec.loader.exec_module(exchange)
    from _probe_exchange.max_process import run_private

    exe = exchange.find_program('.max')
    if not exe or exe.name.lower() != '3dsmax.exe':
        raise RuntimeError('Requires the standalone 3dsmax.exe')
    folder = args.output.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    entry, job = folder / 'probe.py', folder / 'job.json'
    shutil.copyfile(SCRIPT, entry)
    scripts = {}
    for name in ('max_direct.py', 'max_named_sets.py', 'native_references.py', 'mesh_patches.py',
                 'max_corner_normals.py'):
        shutil.copyfile(source / name, folder / name)
        scripts[name] = digest(folder / name)
    nonce = secrets.token_hex(24)
    write(job, dict(nonce=nonce, cases=list(dict.fromkeys(args.case or CASES)), guard=args.guard, scripts=scripts))
    env = exchange._environment(folder, job, max_scene=True)
    env[NONCE] = nonce
    code = run_private(exchange._max_command(exe, entry, standalone=True), folder, env, 180)
    if (folder / 'error.txt').exists():
        raise RuntimeError((folder / 'error.txt').read_text(encoding='utf8'))
    result = folder / 'result.json'
    if code or not result.is_file():
        raise RuntimeError(f'3ds Max probe failed ({code}). Check {folder / "max.log"}')
    report = json.loads(result.read_text(encoding='utf8'))
    print(result, report['checks'], report['edits'])
    failures = [k for k, v in report['checks'].items() if not v]
    if not args.guard:
        failures = [k for k in failures if not k.endswith(('.guard', '.isolated'))]
    if failures:
        raise SystemExit(f'Failed checks: {failures}')


if not __debug__:
    raise SystemExit('Assertions required')
if os.environ.get(NONCE):
    worker()
elif __name__ == '__main__':
    launch()
