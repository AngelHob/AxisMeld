# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Measure native object named sets in one private 3ds Max 2026 process, using synthetic files only."""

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


def write(path, data):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def handles(nodes):
    return [int(n.handle) for n in nodes]


def indexed(rt):
    return [[str(rt.getNamedSelSetName(i)),
             [int(rt.getNamedSelSetItem(i, j).handle)
              for j in range(1, rt.getNamedSelSetItemCount(i) + 1)]]
            for i in range(1, rt.getNumNamedSelSets() + 1)]


def measure(rt, folder):
    report = {'version': list(rt.maxVersion()), 'steps': {}}
    if report['version'][0] != 28000:
        raise RuntimeError('Only Max 2026 is supported')
    quiet = rt.name('noPrompt')
    rt.resetMaxFile(quiet)
    put = rt.execute('(fn amProbePut label nodes = (selectionSets[label] = nodes; true))')
    rename = rt.execute('(fn amProbeRename oldLabel newLabel = (local grp = selectionSets[oldLabel]; '
                        'grp.name = newLabel; true))')

    def save(key):
        state = report['steps'][key] = {'before': indexed(rt)}
        state['by_label'] = [[str(group.name), handles(group)] for group in rt.selectionSets]
        path = folder / (key + '.max')
        if os.path.lexists(path) or not rt.saveMaxFile(str(path), useNewFile=False, quiet=True):
            raise RuntimeError('Cannot create probe fixture')
        state['sha256'] = digest(path)
        rt.resetMaxFile(quiet)
        if not rt.loadMaxFile(str(path), useFileUnits=True, allowPrompts=False, quiet=True):
            raise RuntimeError('Could not reload the fixture')
        state['after'] = indexed(rt)
        state['nodes'] = sorted([int(n.handle), str(n.name)] for n in rt.objects)
        state['identity'] = all(rt.isValidNode(rt.getNamedSelSetItem(i, j)) and
                                rt.getNamedSelSetItem(i, j) == rt.maxOps.getNodeByHandle(handle)
                                for i, (_, members) in enumerate(state['after'], 1)
                                for j, handle in enumerate(members, 1))
        assert state['sha256'] == digest(path)
        with (folder / 'events.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps([key, state], ensure_ascii=False) + '\n')
        return state['after']

    nodes = [rt.Box(pos=rt.Point3(i * 40, 0, 0)) for i in range(4)]
    for n, name in zip(nodes, ('Twin', 'Twin', '独立 "A"', 'Sentinel')):
        n.name = name
    a, b, c, d = handles(nodes)
    assert put('A_Left', rt.Array(nodes[0], nodes[3]))
    assert put('M_Core', rt.Array(nodes[1], nodes[2], nodes[0]))
    assert put('T_Right', rt.Array(nodes[2], nodes[1]))
    assert put('m_core', rt.Array(nodes[3]))
    assert put('Empty', rt.Array())
    assert put('中文 "轴承" $', rt.Array(nodes[3], nodes[1]))
    del nodes
    baseline = [['A_Left', [a, d]], ['M_Core', [b, c, a]], ['T_Right', [c, b]],
                ['m_core', [d]], ['Empty', []], ['中文 "轴承" $', [d, b]]]
    assert indexed(rt) == baseline
    assert save('seed') == baseline
    assert rename('M_Core', 'T_Right')
    expected = [['T_Right' if name == 'M_Core' else name, ids] for name, ids in baseline]
    first = save('collision')
    rt.select(rt.maxOps.getNodeByHandle(d))
    assert rename('A_Left', 'Separate')
    assert put('Separate', rt.Array(rt.maxOps.getNodeByHandle(c), rt.maxOps.getNodeByHandle(a)))
    assert handles(rt.selection) == [d]
    second = save('unrelated')
    expected_after = [['Separate', [c, a]], *expected[1:]]
    checks = report['checks'] = dict(
        indexed_duplicate_retained=first == expected, separate_edit_safe=second == expected_after,
        native_reopen=all(s['before'] == s['after'] for s in report['steps'].values()),
        native_identity=all(s['identity'] for s in report['steps'].values()),
        duplicate_objects=all(s['nodes'] == report['steps']['seed']['nodes'] for s in report['steps'].values()))
    write(folder / 'result.json', report)
    if not checks['native_identity'] or not checks['duplicate_objects']:
        raise RuntimeError('Could not establish unambiguous node identity')


def worker():
    from pymxs import runtime as rt

    job = Path(os.environ['AXISMELD_EXCHANGE_JOB']).resolve(strict=True)
    folder = job.parent
    if (Path(__file__).resolve() != folder / 'probe.py' or
            Path(rt.getMAXIniFile()).resolve() != folder / '3dsmax.ini' or
            json.loads(job.read_text(encoding='utf-8'))['nonce'] != os.environ['AXISMELD_MAX_NAMED_PROBE']):
        raise RuntimeError('Expected dedicated test process with private INI')
    try:
        measure(rt, folder)
    except Exception:
        (folder / 'error.txt').write_text(traceback.format_exc(), encoding='utf-8')
    finally:
        rt.quitMax(rt.name('noPrompt'), quiet=True)


def launch():
    script = Path(__file__).resolve()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--exchange', type=Path, default=script.parents[2] / 'scripts/modules/axismeld/exchange')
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
    shutil.copyfile(script, entry)
    nonce = secrets.token_hex(24)
    write(job, {'nonce': nonce})
    env = exchange._environment(folder, job, max_scene=True)
    env['AXISMELD_MAX_NAMED_PROBE'] = nonce
    cmd = exchange._max_command(exe, entry, standalone=True)
    code = run_private(cmd, folder, env, 180)
    if (folder / 'error.txt').exists():
        raise RuntimeError((folder / 'error.txt').read_text(encoding='utf-8'))
    result = folder / 'result.json'
    if code or not result.is_file():
        raise RuntimeError(f'3ds Max probe failed ({code}). Check {folder / "max.log"}')
    print(result, json.loads(result.read_text(encoding='utf-8'))['checks'])


if not __debug__:
    raise SystemExit('Assertions required')
if os.environ.get('AXISMELD_MAX_NAMED_PROBE'):
    worker()
elif __name__ == '__main__':
    launch()
