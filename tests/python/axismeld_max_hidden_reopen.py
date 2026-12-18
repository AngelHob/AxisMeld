# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Audit one pinned synthetic hidden-face Max PATCH independently of the product reader."""
import argparse
import hashlib
import math
import os
from pathlib import Path
import secrets
import shutil
import sys
import traceback

FLAG = 'AXISMELD_MAX_HIDDEN_REOPEN'
SCRIPT = Path(__file__).resolve()
HELPERS = ('axismeld_max_hidden_accept.py', 'axismeld_max_subobject_reopen.py')
# Re-review the independent SDK probe before changing this source-code pin.
RAW_LF_SHA256 = '11984db9a24d68e18961be738317c98ec88362b24cc84780fc5460c390f17998'


def helper_hashes(raw):
    lf = raw.replace(b'\r\n', b'\n')
    crlf = lf.replace(b'\n', b'\r\n')
    if hashlib.sha256(lf).hexdigest() != RAW_LF_SHA256 or raw not in (lf, crlf):
        raise RuntimeError('Unexpected native probe source')
    return {RAW_LF_SHA256, hashlib.sha256(crlf).hexdigest()}


def helpers(folder, expected=None):
    global common, audit, check
    sys.dont_write_bytecode = True
    if any(os.environ.get(flag) for flag in ('AXISMELD_MAX_HIDDEN_ACCEPT', 'AXISMELD_MAX_SUBOBJECT_REOPEN',
                                              'AXISMELD_MAX_SUBOBJECT_PROBE')):
        raise RuntimeError('Conflicting Max probe environment')
    for name in HELPERS:
        path = folder / name
        if path.resolve(strict=True) != path or (expected and hashlib.sha256(path.read_bytes()).hexdigest()
                                                 != expected[name]):
            raise RuntimeError('Unexpected fixture helper ' + name)
    sys.path.insert(0, str(folder))
    import axismeld_max_hidden_accept as common
    import axismeld_max_subobject_reopen as audit
    check = audit.require
    check(all(Path(m.__file__).resolve().parent == folder for m in (common, audit)), 'Wrong helper path')


def inputs(args):
    seed, bridge, patch = (p.resolve(strict=True) for p in (args.seed, args.bridge, args.patch))
    files = dict(receipt=seed / 'result.json', source=seed / 'seed/probe.max', raw=args.helper.absolute(),
                 blend=bridge / 'local.blend', native=bridge / 'native.max', bridge=bridge / 'source.json',
                 summary=bridge / 'import.json', update=patch / 'updated.json', changed=patch / 'changed.max',
                 patch=patch / 'patch.json')
    files.update({name: args.fixtures / name for name in HELPERS})
    check(all(p.resolve(strict=True) == p for p in files.values()), 'Unexpected path redirection')
    hashes = {k: audit.digest(p) for k, p in files.items()}
    check(hashes['source'] == args.source_sha256.lower() and hashes['changed'] == args.changed_sha256.lower()
          and hashes['source'] != hashes['changed'], 'Wrong supplied scene digest')
    raw_hashes = helper_hashes(files['raw'].read_bytes())
    receipt, local, update, summary, report = (audit.read(files[k]) for k in
                                              ('receipt', 'bridge', 'update', 'summary', 'patch'))
    base, verified = receipt['seed'], receipt['verified']
    handles = base['handles']
    check(receipt['passed'] is True and base == receipt['reopen'] and base['version'][0] == 28000
          and len(handles) == len(set(handles)) == 2 and all(type(h) is int and h > 0 for h in handles)
          and [row['handle'] for row in base['observed']['owners']] == handles
          and base['observed']['objects'] == ['ProbeSet', [handles[1]]]
          and receipt['baseline']['helper'] in raw_hashes and hashes['raw'] in raw_hashes, 'Unknown fixture')
    check(hashes['source'] == hashes['native'] == base['sha256'] == verified['sha256'] == local['source']
          == receipt['saved']['sha256'] == update['source'] and hashes['blend'] == local['blend']
          and update['changed'] == hashes['changed'] and update['deltaY'] == .5
          and report['patched'] == 1 and report['ok'] is True, 'Invalid provenance')
    hidden = [dict(Face=[1], Vert=[1, 4]), dict(Face=[], Vert=[])]
    check(verified['before'] == verified['after'] == receipt['saved']['before']
          and verified['initial'] == verified['before']['hidden'] == receipt['saved']['hidden'] == hidden
          and verified['before']['selected'][0]['Edge'] == [3], 'Not the hidden face 1 fixture')
    rows = common.truth(base)
    expected = {str(h): {} for h in handles}
    for row in rows:
        expected[row['handle']][row['domain']] = row['items']
    check(sorted(verified['rows'], key=common.key) == rows and len(rows) == 6 and local['members'] == expected
          and summary['max_component_sets'] == 6 and summary['quick_sets'] == 1 and summary['objects'] == 2,
          'Bridge mismatch')
    return files, hashes, base, verified['before']


def snapshot(rt, probe, folder, base, stage):
    handles = base['handles']
    nodes = [rt.maxOps.getNodeByHandle(h) for h in handles]
    ids = rt.execute('(fn amAuditIDs b = (b as array))')
    selected = [{k: list(ids(getattr(rt.polyOp, 'get' + k + 'Selection')(node.baseObject)))
                 for _, k, _, _ in probe.CASES} for node in nodes]
    result = dict(objects=[int(n.handle) for n in rt.selection], selected=selected,
                  hidden=common.masks(rt, nodes, ids), named=probe.objects(rt, handles),
                  units=[str(rt.units.SystemType), float(rt.units.SystemScale)], matrices={})
    for n, owner in zip(nodes, base['observed']['owners']):
        check(rt.isValidNode(n) and n.parent is None and int(n.handle) == owner['handle'] and str(n.name) == 'Twin'
              and probe.geometry(rt, n) == owner['mesh'], 'Owner or topology mismatch')
        result['matrices'][str(n.handle)] = [
            [[float(v.x), float(v.y), float(v.z)] for v in (m.row1, m.row2, m.row3, m.row4)]
            for m in (n.transform, n.objectTransform)]
    probe.event(folder, 'asLoaded', scene=stage, **result)
    return result


def recall(rt, probe, folder, base):
    # All masks and selections are already recorded. Alter only the disposable in-memory scene.
    nodes = [rt.maxOps.getNodeByHandle(h) for h in base['handles']]
    rt.select(nodes[0])
    rt.execute('max modify mode')
    rt.modPanel.setCurrentObject(nodes[0].baseObject)
    rt.execute('subObjectLevel = 0')
    rt.polyOp.unHideAllFaces(nodes[0].baseObject)
    rt.polyOp.unHideAllVerts(nodes[0].baseObject)
    ids = rt.execute('(fn amVisibleIDs b = (b as array))')
    check(common.masks(rt, nodes, ids) == [dict(Face=[], Vert=[])] * 2, 'Cannot reveal audit mesh')
    return probe.measure(rt, folder, base['handles'], create=False)


def worker():
    from pymxs import runtime as rt
    folder = Path(__file__).resolve().parent
    import json
    job = Path(os.environ['AXISMELD_EXCHANGE_JOB']).resolve(strict=True)
    spec = json.loads(job.read_text(encoding='utf8'))
    if (job != folder / 'job.json' or SCRIPT.name != 'audit.py' or spec['nonce'] != os.environ[FLAG]
            or Path(rt.getMAXIniFile()).resolve() != folder / '3dsmax.ini'
            or os.environ['AXISMELD_MAX_STANDALONE'] != '1'):
        raise RuntimeError('Private Max process required')
    try:
        helpers(folder, spec['hashes'])
        raw = folder / 'raw.py'
        check(rt.maxVersion()[0] == 28000 and raw.resolve(strict=True) == raw
              and audit.digest(raw) == spec['hashes']['raw'] in helper_hashes(raw.read_bytes()), 'Wrong probe')
        probe = audit.load('_raw', folder / 'raw.py')
        probe.empty(rt)
        results = {}
        for stage in ('source', 'changed'):
            if results:
                rt.resetMaxFile(rt.name('noPrompt'))
                probe.empty(rt)
            path = folder / (stage + '.max')
            check(path.resolve(strict=True) == path and audit.digest(path) == spec['hashes'][stage], 'Wrong local copy')
            check(rt.loadMaxFile(str(path), useFileUnits=True, quiet=True, allowPrompts=False), 'Load failed')
            row = results[stage] = snapshot(rt, probe, folder, spec['base'], stage)
            if stage == 'changed':
                row['positions'] = audit.positions(rt, spec['base']['handles'])
            row['observed'] = recall(rt, probe, folder, spec['base'])
            audit.write(folder / (stage + '.json'), row)
        audit.write(folder / 'observed.json', results)
    except Exception:
        (folder / 'error.txt').write_text(traceback.format_exc(), encoding='utf8')
    finally:
        rt.quitMax(rt.name('noPrompt'), quiet=True)


def compare(results, base, expected):
    old, new = results['source'], results['changed']
    for k in ('hidden', 'selected'):
        check(old[k] == new[k] == expected[k], 'Changed ' + k)
    check(old['objects'] == new['objects'], 'Changed object selection')
    check(old['named'] == new['named'] == base['observed']['objects'], 'Changed object set')
    check(old['observed'] == new['observed'] == base['observed'], 'Changed component sets or mesh')
    check(old['units'] == new['units'], 'Unit mismatch')
    scale = new['positions']['metersPerUnit']
    for index, handle in enumerate(base['handles']):
        h = str(handle)
        check(len(old['matrices'][h]) == len(new['matrices'][h]) == 2, 'Missing transform')
        for a, b in zip(old['matrices'][h], new['matrices'][h], strict=True):
            for i in range(4):
                for j in range(3):
                    delta = (b[i][j] - a[i][j]) * (scale if i == 3 else 1)
                    target = .5 if (index, i, j) == (0, 3, 1) else 0
                    check(math.isclose(delta, target, abs_tol=1e-6, rel_tol=0), f'Matrix mismatch {h} {i} {j}')


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--exchange', type=Path, default=SCRIPT.parents[2] / 'scripts/modules/axismeld/exchange')
    parser.add_argument('--source-sha256', required=True)
    parser.add_argument('--changed-sha256', required=True)
    for key in ('seed', 'bridge', 'patch', 'helper', 'output'):
        parser.add_argument('--' + key, type=Path, required=True)
    parser.add_argument('--check-only', action='store_true')
    args = parser.parse_args()
    fixtures = args.fixtures = args.fixtures.resolve(strict=True)
    helpers(fixtures)
    files, hashes, base, expected = inputs(args)
    if args.check_only:
        print('MAX_HIDDEN_INPUTS_OK', hashes['changed'])
        return
    exchange = audit.load('_probe_exchange', args.exchange.resolve(strict=True) / '__init__.py')
    from _probe_exchange.max_process import run_private
    exe = exchange.find_program('.max')
    check(exe and exe.name.lower() == '3dsmax.exe', 'Standalone Max required')
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    folder = root / 'audit'
    folder.mkdir()
    entry, job = folder / 'audit.py', folder / 'job.json'
    shutil.copyfile(Path(__file__).resolve(), entry)
    for name in HELPERS:
        shutil.copyfile(fixtures / name, folder / name)
    shutil.copyfile(files['raw'], folder / 'raw.py')
    for stage in ('source', 'changed'):
        shutil.copyfile(files[stage], folder / (stage + '.max'))
    nonce = secrets.token_hex(24)
    audit.write(job, dict(nonce=nonce, base=base, hashes=hashes))
    env = exchange._environment(folder, job, max_scene=True)
    for flag in (common.FLAG, audit.FLAG, 'AXISMELD_MAX_SUBOBJECT_PROBE'):
        env.pop(flag, None)
    env.update(AXISMELD_MAX_STANDALONE='1')
    env[FLAG] = nonce
    try:
        code = run_private(exchange._max_command(exe, entry, standalone=True), folder, env, 180)
    finally:
        after = {k: audit.digest(p) for k, p in files.items()}
        copies = {k: audit.digest(folder / (k + '.max')) for k in ('source', 'changed')}
        audit.write(root / 'hashes.json', dict(before=hashes, after=after, copies=copies))
        check(after == hashes and copies.items() <= hashes.items(), 'Input or audit file modified')
    if (folder / 'error.txt').is_file():
        raise RuntimeError((folder / 'error.txt').read_text(encoding='utf8'))
    check(code == 0, f'Max exited {code}')
    results = audit.read(folder / 'observed.json')
    compare(results, base, expected)
    audit.write(root / 'result.json', dict(passed=True, hashes=hashes, **results))
    print('MAX_HIDDEN_REOPEN_OK', root / 'result.json')


if os.environ.get(FLAG):
    worker()
elif __name__ == '__main__':
    launch()
