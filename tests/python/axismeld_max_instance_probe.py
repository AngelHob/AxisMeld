# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read only the verified shared probe seed, comparing native Max node relationships."""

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
NONCE = 'AXISMELD_MAX_INSTANCE_PROBE'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    with path.open('x', encoding='utf8') as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False, allow_nan=False)


def optional(query):
    try:
        value = query()
        return value if isinstance(value, (bool, int, list, dict, type(None))) else repr(value)
    except Exception as exc:
        return {'error': str(exc)[:250]}


def measure(rt, folder, job):
    from pymxs import byref

    path = Path(job['seed'])
    assert not path.is_symlink() and digest(path) == job['sha256']
    version = list(rt.maxVersion())
    assert version[0] == 28000
    rt.resetMaxFile(rt.name('noPrompt'))
    assert rt.loadMaxFile(str(path), useFileUnits=True, allowPrompts=False, quiet=True)
    report = dict(version=version, seed=job['sha256'], pairs={})

    def anim(obj):
        if obj is None:
            return None
        return dict(handle=int(rt.getHandleByAnim(obj)), kind=str(rt.classOf(obj)),
                    superClass=str(rt.superClassOf(obj)))

    def refs(node):
        return [optional(lambda: anim(rt.refs.getReference(node, i)))
                for i in range(1, int(rt.refs.getNumRefs(node)) + 1)]

    def describe(node):
        count, group = rt.instanceMgr.getInstances(node, byref(None))
        return dict(name=str(node.name), handle=int(node.handle), base=anim(node.baseObject),
                    modifiers=[anim(m) for m in node.modifiers], instances=sorted(int(n.handle) for n in (group or ())),
                    count=int(count), refs=optional(lambda: refs(node)),
                    objectRef=optional(lambda: anim(node.objectRef)), getObjRef=optional(lambda: anim(rt.getObjRef(node))),
                    getObjectRef=optional(lambda: anim(rt.getObjectRef(node))))

    assert len(rt.objects) == 8
    for case in CASES:
        a, b = [rt.maxOps.getNodeByHandle(h) for h in job['pairs'][case]]
        assert [str(a.name), str(b.name)] == [case + '_A', case + '_B']
        row = report['pairs'][case] = dict(a=describe(a), b=describe(b))
        row['areNodesInstances'] = optional(lambda: rt.areNodesInstances(a, b))
        row['areNodesInstancesReverse'] = optional(lambda: rt.areNodesInstances(b, a))
        row['viaManager'] = optional(lambda: rt.instanceMgr.areNodesInstances(a, b))
        row['sameBase'] = a.baseObject == b.baseObject
        row['sameReferenceSlots'] = []
        if isinstance(row['a']['refs'], list) and isinstance(row['b']['refs'], list):
            row['sameReferenceSlots'] = [i for i, (x, y) in enumerate(zip(row['a']['refs'], row['b']['refs']), 1)
                                         if x and x == y and x.get('handle')]
        assert row['sameBase'] == (case != 'copy')
    assert digest(path) == job['sha256']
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
        measure(rt, folder, job)
    except Exception:
        (folder / 'error.txt').write_text(traceback.format_exc(), encoding='utf8')
    finally:
        rt.quitMax(rt.name('noPrompt'), quiet=True)


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--exchange', type=Path, required=True)
    parser.add_argument('--seed', type=Path, required=True, help='Completed axismeld_max_shared_probe folder')
    args = parser.parse_args()
    source = args.exchange.resolve(strict=True)
    seed = args.seed.resolve(strict=True)
    baseline = json.loads((seed / 'result.json').read_text(encoding='utf8'))
    assert baseline['passed'] is True and baseline['version'][0] == 28000
    pairs = {key: [n['handle'] for n in baseline['steps']['reopened'][key]] for key in CASES}
    path = seed / 'seed.max'
    assert not path.is_symlink() and digest(path) == baseline['hashes']['seed']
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
    nonce = secrets.token_hex(24)
    write(job, dict(nonce=nonce, seed=str(path), sha256=baseline['hashes']['seed'], pairs=pairs))
    env = exchange._environment(folder, job, max_scene=True)
    env[NONCE] = nonce
    code = run_private(exchange._max_command(exe, entry, standalone=True), folder, env, 180)
    if (folder / 'error.txt').exists():
        raise RuntimeError((folder / 'error.txt').read_text(encoding='utf8'))
    result = folder / 'result.json'
    if code or not result.is_file():
        raise RuntimeError(f'3ds Max probe failed ({code}). Check {folder / "max.log"}')
    report = json.loads(result.read_text(encoding='utf8'))
    assert digest(path) == report['seed'] == baseline['hashes']['seed']
    print(result)
    for case, pair in report['pairs'].items():
        print(case, pair['areNodesInstances'], pair['sameReferenceSlots'])


if not __debug__:
    raise SystemExit('Assertions required')
if os.environ.get(NONCE):
    worker()
elif __name__ == '__main__':
    launch()
