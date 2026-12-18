# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Observe native Editable Poly recall while members are hidden, using a private synthetic copy."""

import argparse
import importlib.util
import json
import os
from pathlib import Path
import secrets
import shutil
import sys
import traceback


FLAG = 'AXISMELD_MAX_HIDDEN_PROBE'
LEVEL = {'Vert': 1, 'Edge': 2, 'Face': 4}
CASES = ((0, 'Face', 1), (0, 'Vert', 5), (0, 'Vert', 4), (1, 'Face', 2), (1, 'Vert', 7))


def check(ok, why):
    if not ok:
        raise RuntimeError(why)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def error(exc):
    return f'{type(exc).__name__}: {exc}'[:500]


def classify(expected, actual):
    missing = sorted(set(expected) - set(actual))
    extra = sorted(set(actual) - set(expected))
    if actual == expected:
        status = 'FULL'
    elif not actual:
        status = 'EMPTY'
    elif missing and not extra and sorted(set(actual)) == actual:
        status = 'PARTIAL'
    else:
        status = 'DIFFERENT'
    return dict(status=status, expected=expected, actual=actual, missing=missing, extra=extra)


def hidden(op, base, ids):
    state = {}
    for domain, fn in (('Face', 'getHiddenFaces'), ('Vert', 'getHiddenVerts')):
        try:
            state[domain] = dict(ids=list(map(int, ids(getattr(op, fn)(base)))))
        except Exception as exc:
            state[domain] = dict(error=error(exc))
    return state


def verified(row):
    start = row['before']
    target, index = row['domain'], row['index']
    mask = row['mask']
    if not all(start[d].get('ids') == [] and 'ids' in mask[d] for d in ('Face', 'Vert')):
        return False
    if target and index not in mask[target]['ids']:
        return False
    return (not row.get('error') and set(row['recalls']) == set(LEVEL) and
            all(item['status'] == 'FULL' and item['before'] == item['after'] == mask
                for item in row['recalls'].values()))


def measure(rt, probe, folder, scene, base, owner, target, index):
    h = owner['handle']
    probe.event(folder, 'load', handle=h, domain=target, index=index)
    check(probe.sha(scene) == base['sha256'], 'Copy hash mismatch')
    check(rt.loadMaxFile(str(scene), useFileUnits=True, quiet=True, allowPrompts=False), 'Cannot open copy')
    check(probe.objects(rt, base['handles']) == base['observed']['objects'], 'Scene group mismatch')
    node = rt.maxOps.getNodeByHandle(h)
    check(rt.isValidNode(node) and int(node.handle) == h and str(node.name) == 'Twin', 'Wrong owner')
    check(probe.geometry(rt, node) == owner['mesh'], 'Wrong topology')
    rt.select(node)
    rt.execute('max modify mode')
    mesh, op = node.baseObject, rt.polyOp
    rt.modPanel.setCurrentObject(mesh)
    check(rt.modPanel.getCurrentObject() == mesh and [int(n.handle) for n in rt.selection] == [h], 'Wrong focus')
    call = rt.execute(probe.MANAGED)
    level = rt.execute('(fn amVisLevel n = (subObjectLevel = n; subObjectLevel))')
    ids = rt.execute('(fn amVisIDs bits = (bits as array))')
    bits = rt.execute('(fn amVisBits values = (values as bitarray))')

    def selected(domain):
        return list(map(int, ids(getattr(op, 'get' + domain + 'Selection')(mesh))))

    def choose(domain, values):
        getattr(op, 'set' + domain + 'Selection')(mesh, bits(rt.Array(*values)))
        check(selected(domain) == values, 'Could not establish starting selection')

    row = dict(handle=h, domain=target, index=index, before=hidden(op, mesh, ids), recalls={})
    probe.event(folder, 'before', observation=row)
    if target:
        try:
            check(level(LEVEL[target]) == LEVEL[target], 'Wrong hide level')
            choose(target, [index])
            probe.event(folder, 'hide', selected=selected(target))
            mesh.ButtonOp(rt.name('HideSelection'))
        except Exception as exc:
            row['error'] = error(exc)
    row['mask'] = hidden(op, mesh, ids)
    probe.event(folder, 'masked', observation=row)
    order = sorted(LEVEL, key=lambda d: d != target)
    for domain in order:
        expected = owner['sets'][domain]['ids']
        item = row['recalls'][domain] = dict(status='UNKNOWN', expected=expected)
        try:
            check(level(LEVEL[domain]) == LEVEL[domain], 'Wrong recall level')
            item['names'] = list(map(str, call(h, 0, probe.LABEL)))
            check(item['names'] == [owner['sets'][domain]['name']] == [probe.LABEL], 'Missing named set')
            item['current'] = selected(domain)
            choose(domain, [])
            item['before'] = hidden(op, mesh, ids)
            probe.event(folder, 'activate', domain=domain, before=item['before'])
            call(h, 2, probe.LABEL)
            actual = selected(domain)
            check(rt.modPanel.getCurrentObject() == mesh and [int(n.handle) for n in rt.selection] == [h], 'Focus changed')
            item['after'] = hidden(op, mesh, ids)
            item.update(classify(expected, actual))
            if domain in item['before'] and 'ids' in item['before'][domain]:
                masked = item['before'][domain]['ids']
                visible = [v for v in expected if v not in masked]
                item.update(visible=visible, visibleOnly=actual == visible and visible != expected)
            if domain == 'Edge' and 'ids' in item['before']['Vert']:
                vertices = item['before']['Vert']['ids']
                item['touchHiddenVerts'] = [e for e in expected if set(owner['mesh']['Edge'][e - 1]) & set(vertices)]
        except Exception as exc:
            item.update(status='UNKNOWN', error=error(exc))
        probe.event(folder, 'recalled', domain=domain, observation=item)
    level(0)
    check(probe.geometry(rt, node) == owner['mesh'], 'Topology changed')
    check(probe.objects(rt, base['handles']) == base['observed']['objects'], 'Object group changed')
    row['passed'] = verified(row)
    return row


def observe(rt, probe, folder, scene, base):
    probe.empty(rt)
    version = list(rt.maxVersion())
    check(version[0] == 28000, 'Requires Max 2026')
    owners = base['observed']['owners']
    check([r['handle'] for r in owners] == base['handles'] and len(owners) == 2, 'Unexpected owners')
    rows = []
    for i, target, index in ((0, None, None), (1, None, None), *CASES):
        if rows:
            rt.resetMaxFile(rt.name('noPrompt'))
        row = measure(rt, probe, folder, scene, base, owners[i], target, index)
        rows.append(row)
        probe.write(folder / f'case-{len(rows)}.json', row)
    check(probe.sha(scene) == base['sha256'], 'Copy changed')
    return dict(completed=True, passed=all(r['passed'] for r in rows), version=version, cases=rows)


def worker():
    from pymxs import runtime as rt

    job = Path(os.environ['AXISMELD_EXCHANGE_JOB']).resolve(strict=True)
    folder, spec = job.parent, json.loads(job.read_text(encoding='utf-8'))
    check(Path(__file__).resolve() == folder / 'hidden.py' and job.name == 'job.json'
          and Path(rt.getMAXIniFile()).resolve() == folder / '3dsmax.ini'
          and os.environ[FLAG] == spec['nonce'], 'Private process required')
    try:
        import hashlib

        helper, scene = folder / 'helper.py', folder / 'copy.max'
        check(helper.resolve(strict=True) == helper and scene.resolve(strict=True) == scene
              and hashlib.sha256(helper.read_bytes()).hexdigest() == spec['helper'], 'Unexpected input')
        probe = load('_raw', helper)
        result = observe(rt, probe, folder, scene, spec['base'])
        probe.write(folder / 'observed.json', result)
    except Exception:
        (folder / 'error.txt').write_text(traceback.format_exc(), encoding='utf-8')
    finally:
        rt.quitMax(rt.name('noPrompt'), quiet=True)


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('seed', 'output', 'helper', 'exchange'):
        parser.add_argument('--' + key, type=Path, required=True)
    args = parser.parse_args()
    sys.dont_write_bytecode = True
    check(not os.environ.get('AXISMELD_MAX_SUBOBJECT_PROBE'), 'Conflicting probe')
    helper, seed = args.helper.resolve(strict=True), args.seed.resolve(strict=True)
    probe = load('_raw', helper)
    source, receipt = seed / 'seed/probe.max', seed / 'result.json'
    paths = dict(helper=helper, source=source, receipt=receipt)
    before = {k: probe.sha(p) for k, p in paths.items()}
    report = probe.read(receipt)
    base = report['reopen']
    check(report['passed'] is True and report['seed'] == base and before['source'] == base['sha256'],
          'Wrong baseline')
    for phase in ('seed', 'reopen'):
        check(probe.read(seed / phase / 'result.json') == base
              and probe.sha(seed / phase / 'probe.py') == before['helper'], 'Mismatched probe evidence')
    exchange = load('_probe_exchange', args.exchange.resolve(strict=True) / '__init__.py')
    from _probe_exchange.max_process import run_private

    exe = exchange.find_program('.max')
    check(exe and exe.name.lower() == '3dsmax.exe', 'Requires standalone 3dsmax.exe')
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    folder = root / 'private'
    folder.mkdir()
    entry, job, scene = folder / 'hidden.py', folder / 'job.json', folder / 'copy.max'
    shutil.copyfile(Path(__file__).resolve(), entry)
    shutil.copyfile(helper, folder / 'helper.py')
    shutil.copyfile(source, scene)
    nonce = secrets.token_hex(24)
    probe.write(job, dict(nonce=nonce, helper=before['helper'], base=base))
    env = exchange._environment(folder, job, max_scene=True)
    env[FLAG] = nonce
    try:
        code = run_private(exchange._max_command(exe, entry, standalone=True), folder, env, 180)
    finally:
        after = {k: probe.sha(p) for k, p in paths.items()}
        copied = probe.sha(scene)
        probe.write(root / 'hashes.json', dict(before=before, after=after, copy=copied))
        check(before == after and copied == before['source'], 'Inputs or copy changed')
    if (folder / 'error.txt').is_file():
        raise RuntimeError((folder / 'error.txt').read_text(encoding='utf-8'))
    check(code == 0 and (folder / 'observed.json').is_file(), f'Probe failed ({code}), see {folder}')
    result = probe.read(folder / 'observed.json')
    check(result['completed'] and len(result['cases']) == len(CASES) + 2, 'Incomplete observation')
    probe.write(root / 'result.json', dict(hashes=before, **result))
    print(root / 'result.json', 'complete recall:', result['passed'])
    for row in result['cases']:
        print(row['handle'], row['domain'], row['index'], row['mask'],
              {key: item['status'] for key, item in row['recalls'].items()})


if os.environ.get(FLAG):
    worker()
elif __name__ == '__main__':
    launch()
