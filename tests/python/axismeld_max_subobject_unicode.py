# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Does one Editable Poly face domain distinguish two 85-character native labels?"""

import argparse
from collections import Counter
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import secrets
import shutil
import sys
import traceback


FLAG = 'AXISMELD_MAX_UNICODE_SETS'
EXTRA = {'组' * 84 + '甲': [1], '组' * 84 + '乙': [3]}


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def observe(rt, helper, folder, base, create):
    call = rt.execute(helper.MANAGED)
    level = rt.execute('(fn amLongLevel n = (subObjectLevel = n; subObjectLevel))')
    ids = rt.execute('(fn amLongIds v = (v as array))')
    bits = rt.execute('(fn amLongBits v = (v as bitarray))')
    result = dict(groups={}, attempts=[], errors=[])
    check(helper.objects(rt, base['handles']) == base['observed']['objects'], 'Object set changed')
    for i, owner in enumerate(base['observed']['owners']):
        h = owner['handle']
        node = rt.maxOps.getNodeByHandle(h)
        check(rt.isValidNode(node) and int(node.handle) == h and str(node.name) == 'Twin'
              and (node.pos.x, node.pos.y, node.pos.z) == (i * 20, 0, 0)
              and helper.geometry(rt, node) == owner['mesh'], 'Wrong owner or topology')
        rt.select(node)
        rt.execute('max modify mode')
        mesh = node.baseObject
        rt.modPanel.setCurrentObject(mesh)
        for n, domain, _, _ in helper.CASES:
            check(level(n) == n and rt.modPanel.getCurrentObject() == mesh
                  and [int(o.handle) for o in rt.selection] == [h], 'Wrong focus')
            get = getattr(rt.polyOp, 'get' + domain + 'Selection')
            put = getattr(rt.polyOp, 'set' + domain + 'Selection')

            def choose(values):
                put(mesh, bits(rt.Array(*values)))
                check(list(ids(get(mesh))) == values, 'Selection mismatch')

            old = list(ids(get(mesh)))
            original = owner['sets'][domain]
            expected = {original['name']: original['ids']}
            if i == 0 and domain == 'Face':
                expected.update(EXTRA)
                if create:
                    check(list(call(h, 0, '')) == [helper.LABEL], 'Unexpected starting names')
                    for label, values in EXTRA.items():
                        choose(values)
                        attempt = dict(requested=label, ids=values)
                        helper.event(folder, 'request', **attempt)
                        try:
                            call(h, 1, label)
                        except Exception:
                            attempt['error'] = traceback.format_exc()
                            result['errors'].append('CREATE')
                        attempt['names'] = list(map(str, call(h, 0, '')))
                        attempt['lengths'] = list(map(len, attempt['names']))
                        helper.event(folder, 'created', **attempt)
                        result['attempts'].append(attempt)
            names = list(map(str, call(h, 0, '')))
            counts = Counter(s.casefold() for s in names)
            actual = {}
            for label in names:
                if not label or counts[label.casefold()] != 1:
                    result['errors'].append('AMBIGUOUS')
                    continue
                choose([])
                try:
                    call(h, 2, label)
                    actual[label] = list(ids(get(mesh)))
                except Exception:
                    result['errors'].append(traceback.format_exc())
            row = dict(names=names, lengths=list(map(len, names)), actual=actual, expected=expected,
                       exact=actual == expected and len(names) == len(expected))
            result['groups'][f'{h}/{domain}'] = row
            helper.event(folder, 'recall', handle=h, domain=domain, **row)
            choose(old)
        level(0)
        check(helper.geometry(rt, node) == owner['mesh'], 'Topology changed')
    check(helper.objects(rt, base['handles']) == base['observed']['objects'], 'Scene membership changed')
    result['passed'] = not result['errors'] and all(r['exact'] for r in result['groups'].values())
    return result


def worker():
    from pymxs import runtime as rt

    job = Path(os.environ['AXISMELD_EXCHANGE_JOB']).resolve(strict=True)
    folder, spec = job.parent, json.loads(job.read_text(encoding='utf-8'))
    check(folder.name in ('write', 'reopen') and job.name == 'job.json'
          and Path(__file__).resolve() == folder / 'audit.py' and spec['nonce'] == os.environ[FLAG]
          and Path(rt.getMAXIniFile()).resolve() == folder / '3dsmax.ini', 'Requires private Max')
    try:
        helper = folder / 'raw.py'
        check(hashlib.sha256(helper.read_bytes()).hexdigest() == spec['helper'], 'Wrong helper')
        probe = load('_raw', helper)
        probe.empty(rt)
        check(rt.maxVersion()[0] == 28000, 'Max 2026 required')
        create = folder.name == 'write'
        dest = folder.parent / 'labels.max'
        source = folder.parent / 'raw.max' if create else dest
        check(source.resolve(strict=True) == source and probe.sha(source) == spec['sha256'], 'Input mismatch')
        check(rt.loadMaxFile(str(source), useFileUnits=True, quiet=True, allowPrompts=False), 'Load failed')
        result = observe(rt, probe, folder, spec['base'], create)
        if create:
            check(not os.path.lexists(dest) and rt.saveMaxFile(str(dest), quiet=True, useNewFile=False),
                  'Could not create output')
        check(probe.sha(source) == spec['sha256'], 'Source changed')
        probe.write(folder / 'result.json', dict(version=list(rt.maxVersion()), sha256=probe.sha(dest), **result))
    except Exception:
        (folder / 'error.txt').write_text(traceback.format_exc(), encoding='utf-8')
    finally:
        rt.quitMax(rt.name('noPrompt'), quiet=True)


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('seed', 'helper', 'exchange', 'output'):
        parser.add_argument('--' + key, type=Path, required=True)
    args = parser.parse_args()
    sys.dont_write_bytecode = True
    check(not os.environ.get('AXISMELD_MAX_SUBOBJECT_PROBE'), 'Conflicting probe')
    probe = load('_raw', args.helper)
    seed = args.seed.resolve(strict=True)
    files = dict(source=seed / 'seed/probe.max', receipt=seed / 'result.json', helper=args.helper)
    hashes = {k: probe.sha(path) for k, path in files.items()}
    receipt = probe.read(files['receipt'])
    base = receipt['seed']
    check(receipt['passed'] is True and receipt['reopen'] == base and base['sha256'] == hashes['source'],
          'Invalid source evidence')
    for stage in ('seed', 'reopen'):
        check(probe.read(seed / stage / 'result.json') == base and
              probe.sha(seed / stage / 'probe.py') == hashes['helper'], 'Baseline implementation mismatch')
    exchange = load('_probe_exchange', args.exchange / '__init__.py')
    from _probe_exchange.max_process import run_private

    exe = exchange.find_program('.max')
    check(exe and exe.name.lower() == '3dsmax.exe', 'Standalone Max required')
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(files['source'], root / 'raw.max')

    def run(phase, sha):
        folder = root / phase
        folder.mkdir()
        entry, job = folder / 'audit.py', folder / 'job.json'
        shutil.copyfile(Path(__file__).resolve(), entry)
        shutil.copyfile(args.helper, folder / 'raw.py')
        nonce = secrets.token_hex(24)
        probe.write(job, dict(nonce=nonce, helper=hashes['helper'], sha256=sha, base=base))
        env = exchange._environment(folder, job, max_scene=True)
        env[FLAG] = nonce
        code = run_private(exchange._max_command(exe, entry, standalone=True), folder, env, 180)
        if (folder / 'error.txt').exists():
            raise RuntimeError((folder / 'error.txt').read_text(encoding='utf-8'))
        check(code == 0 and (folder / 'result.json').is_file(), f'Host failed ({code}), see {folder}')
        return probe.read(folder / 'result.json')

    try:
        first = run('write', hashes['source'])
        second = run('reopen', first['sha256'])
    finally:
        after = {k: probe.sha(path) for k, path in files.items()}
        copied = probe.sha(root / 'raw.max')
        probe.write(root / 'hashes.json', dict(before=hashes, after=after, copy=copied))
        check(after == hashes and copied == hashes['source'], 'Source modified')
    check(first['sha256'] == second['sha256'] == probe.sha(root / 'labels.max'), 'New file changed')
    passed = first['passed'] and second['passed']
    probe.write(root / 'result.json', dict(completed=True, passed=passed, write=first, reopen=second))
    print(root / 'result.json', 'exact long names and memberships:', passed)


if os.environ.get(FLAG):
    worker()
elif __name__ == '__main__':
    launch()
