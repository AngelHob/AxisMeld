# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Accept Max hidden-set reading using independently saved synthetic fixtures."""

import argparse
import hashlib
import importlib.util
import os
from pathlib import Path
import secrets
import shutil
import sys
import traceback


FLAG = 'AXISMELD_MAX_HIDDEN_ACCEPT'
# Native Hide Selection effects already observed in the raw visibility probe.
CASES = {'face1': (0, 'Face', 1, [1], [1, 4]), 'vert5': (0, 'Vert', 5, [], [5]),
         'face2': (1, 'Face', 2, [2], [])}


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def truth(record):
    rows = []
    for owner in record['observed']['owners']:
        for stem, domain in (('Vert', 'POINT'), ('Edge', 'EDGE'), ('Face', 'FACE')):
            group = owner['sets'][stem]
            items = (sorted(sorted(i - 1 for i in pair) for pair in group['geometry'])
                     if domain == 'EDGE' else [i - 1 for i in group['ids']])
            rows.append(dict(handle=str(owner['handle']), domain=domain, name=group['name'], items=items))
    return sorted(rows, key=key)


def key(row):
    return row['handle'], row['domain'], row['name']


def masks(rt, nodes, ids):
    return [dict(Face=list(ids(rt.polyOp.getHiddenFaces(n.baseObject))),
                 Vert=list(ids(rt.polyOp.getHiddenVerts(n.baseObject)))) for n in nodes]


def state(rt, probe, nodes, ids, base):
    check(probe.objects(rt, base['handles']) == base['observed']['objects'], 'Object membership changed')
    selection = []
    for n, owner in zip(nodes, base['observed']['owners']):
        check(int(n.handle) == owner['handle'] and str(n.name) == 'Twin'
              and probe.geometry(rt, n) == owner['mesh'], 'Owner or geometry changed')
        selection.append({s: list(ids(getattr(rt.polyOp, 'get' + s + 'Selection')(n.baseObject)))
                          for s in ('Vert', 'Edge', 'Face')})
    return dict(objects=[int(n.handle) for n in rt.selection], selected=selection, hidden=masks(rt, nodes, ids),
                mode=str(rt.getCommandPanelTaskMode()), pin=bool(rt.modPanel.getPinStack()),
                level=rt.subObjectLevel, target=int(rt.getHandleByAnim(rt.modPanel.getCurrentObject())))


def audit(rt, probe, reader, folder, base, case, path, sha, saved):
    i, stem, index, faces, verts = CASES[case]
    check(path.resolve(strict=True) == path and probe.sha(path) == sha, 'Unexpected source')
    check(rt.loadMaxFile(str(path), useFileUnits=True, quiet=True, allowPrompts=False), 'Load failed')
    nodes = [rt.maxOps.getNodeByHandle(h) for h in base['handles']]
    ids = rt.execute('(fn amCheckIDs bits = (bits as array))')
    bits = rt.execute('(fn amCheckBits values = (values as bitarray))')
    level = rt.execute('(fn amCheckLevel n = (subObjectLevel = n; subObjectLevel))')
    initial = masks(rt, nodes, ids)
    probe.event(folder, 'loaded', case=case, hidden=initial)
    expected = [dict(Face=[], Vert=[]) for n in nodes]
    if saved:
        check(initial == saved['hidden'], 'Hidden bits failed to persist')
    else:
        check(initial == expected, 'Unexpected hidden source')
    expected[i] = dict(Face=faces, Vert=verts)
    node = nodes[i]
    rt.select(node)
    rt.execute('max modify mode')
    rt.modPanel.setCurrentObject(node.baseObject)
    target = 4 if stem == 'Face' else 1
    check(level(target) == target and rt.modPanel.getCurrentObject() == node.baseObject, 'Wrong target')
    if not saved:
        getattr(rt.polyOp, 'set' + stem + 'Selection')(node.baseObject, bits(rt.Array(index)))
        check(list(ids(getattr(rt.polyOp, 'get' + stem + 'Selection')(node.baseObject))) == [index],
              'Wrong hide selection')
        node.baseObject.ButtonOp(rt.name('HideSelection'))
    before = state(rt, probe, nodes, ids, base)
    probe.event(folder, 'before', case=case, state=before)
    check(before['hidden'] == expected and before['objects'] == [int(node.handle)]
          and before['level'] == target, 'Wrong hidden fixture or selection')
    if reader is None:
        target_file = folder.parent / case / 'seed/probe.max'
        target_file.parent.mkdir(parents=True, exist_ok=False)
        check(not os.path.lexists(target_file) and rt.saveMaxFile(str(target_file), useNewFile=False, quiet=True),
              'Cannot save new fixture')
        return dict(sha256=probe.sha(target_file), hidden=before['hidden'], before=before)
    warnings = set()
    rows = reader.read(rt, nodes, warnings)
    probe.event(folder, 'read', case=case, warnings=sorted(warnings), rows=rows)
    after = state(rt, probe, nodes, ids, base)
    probe.event(folder, 'after', case=case, state=after)
    check(after == before, 'Reader changed selection, visibility or panel')
    check(not warnings and len(rows) == 6 and sorted(rows, key=key) == truth(base), 'Incomplete named sets')
    check(probe.sha(path) == sha, 'Reader modified source')
    return dict(sha256=sha, initial=initial, before=before, after=after, rows=rows)


def worker():
    import json
    from pymxs import runtime as rt

    job = Path(os.environ['AXISMELD_EXCHANGE_JOB']).resolve(strict=True)
    folder = job.parent
    spec = json.loads(job.read_text(encoding='utf-8'))
    check(job.name == 'job.json' and Path(__file__).resolve() == folder / 'accept.py'
          and Path(rt.getMAXIniFile()).resolve() == folder / '3dsmax.ini'
          and os.environ[FLAG] == spec['nonce'], 'Private process required')
    try:
        helper = folder / 'raw.py'
        check(hashlib.sha256(helper.read_bytes()).hexdigest() == spec['helper'], 'Wrong helper')
        probe = module('_raw', helper)
        probe.empty(rt)
        check(rt.maxVersion()[0] == 28000, 'Requires Max 2026')
        reader = None
        if spec['mode'] == 'READ':
            script = folder / 'max_subobject_sets.py'
            check(probe.sha(script) == spec['reader'], 'Reader mismatch')
            reader = module('max_subobject_sets', script)
        results = {}
        for case in spec['cases']:
            if results:
                rt.resetMaxFile(rt.name('noPrompt'))
            saved = spec['saved'].get(case)
            path = folder.parent / case / 'seed/probe.max' if saved else folder.parent / 'raw.max'
            sha = saved['sha256'] if saved else spec['base']['sha256']
            try:
                results[case] = audit(rt, probe, reader, folder, spec['base'], case, path, sha, saved)
            except Exception:
                results[case] = dict(error=traceback.format_exc())
            probe.write(folder / (case + '.json'), results[case])
        probe.write(folder / 'result.json', results)
    except Exception:
        (folder / 'error.txt').write_text(traceback.format_exc(), encoding='utf-8')
    finally:
        rt.quitMax(rt.name('noPrompt'), quiet=True)


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('seed', 'helper', 'exchange', 'output'):
        parser.add_argument('--' + option, type=Path, required=True)
    parser.add_argument('--edge-partial', action='store_true', help='Also check second node, face 2')
    args = parser.parse_args()
    sys.dont_write_bytecode = True
    check(not os.environ.get('AXISMELD_MAX_SUBOBJECT_PROBE'), 'Conflicting raw probe')
    seed = args.seed.resolve(strict=True)
    probe = module('_raw', args.helper)
    exchange = module('_probe_exchange', args.exchange / '__init__.py')
    from _probe_exchange.max_process import run_private

    exe = exchange.find_program('.max')
    check(exe and exe.name.lower() == '3dsmax.exe', 'Standalone Max required')
    files = dict(source=seed / 'seed/probe.max', result=seed / 'result.json', helper=args.helper,
                 reader=args.exchange / 'max_subobject_sets.py')
    hashes = {name: probe.sha(p) for name, p in files.items()}
    receipt = probe.read(files['result'])
    base = receipt['seed']
    check(receipt['passed'] is True and base == receipt['reopen'] and hashes['source'] == base['sha256'],
          'Unverified seed')
    for stage in ('seed', 'reopen'):
        check(probe.read(seed / stage / 'result.json') == base and probe.sha(seed / stage / 'probe.py')
              == hashes['helper'], 'Incompatible baseline')
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(files['source'], root / 'raw.max')
    cases = ['face1', 'vert5'] + (['face2'] if args.edge_partial else [])

    def run(mode, saved):
        folder = root / mode.lower()
        folder.mkdir()
        entry, job = folder / 'accept.py', folder / 'job.json'
        shutil.copyfile(Path(__file__).resolve(), entry)
        shutil.copyfile(files['helper'], folder / 'raw.py')
        if mode == 'READ':
            shutil.copyfile(files['reader'], folder / 'max_subobject_sets.py')
        nonce = secrets.token_hex(24)
        probe.write(job, dict(nonce=nonce, mode=mode, base=base, cases=cases, saved=saved,
                              helper=hashes['helper'], reader=hashes['reader']))
        env = exchange._environment(folder, job, max_scene=True)
        env.update(AXISMELD_MAX_STANDALONE='1')
        env[FLAG] = nonce
        code = run_private(exchange._max_command(exe, entry, standalone=True), folder, env, 180)
        if (folder / 'error.txt').exists():
            raise RuntimeError((folder / 'error.txt').read_text(encoding='utf-8'))
        check(code == 0 and (folder / 'result.json').exists(), f'{folder} exited {code}')
        return probe.read(folder / 'result.json')

    try:
        saved = run('MAKE', {})
        check(all('sha256' in saved[c] for c in cases), 'See make/*.json')
        verified = run('READ', saved)
    finally:
        after = {name: probe.sha(p) for name, p in files.items()}
        raw = probe.sha(root / 'raw.max')
        probe.write(root / 'hashes.json', dict(before=hashes, after=after, copy=raw))
        check(hashes == after and raw == hashes['source'], 'Changed inputs')
    accepted = []
    for case in cases:
        sha = probe.sha(root / case / 'seed/probe.max')
        check(sha == saved[case]['sha256'] and sha != hashes['source'], 'Changed fixture')
        if verified[case].get('sha256') == sha:
            expected = dict(base, sha256=sha)
            probe.write(root / case / 'result.json', dict(passed=True, seed=expected, reopen=expected,
                        baseline=hashes, saved=saved[case], verified=verified[case]))
            accepted.append(case)
    probe.write(root / 'result.json', dict(passed=accepted == cases, accepted=accepted,
                                           saved=saved, verified=verified))
    check(accepted == cases, 'See read/*.json and read/events.jsonl')
    print('MAX_HIDDEN_ACCEPT_OK', root, accepted)


if os.environ.get(FLAG):
    worker()
elif __name__ == '__main__':
    launch()
