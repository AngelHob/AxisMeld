# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reopen two synthetic Max copies and activate all six native sets independently."""
import argparse
import copy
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
FLAG = 'AXISMELD_MAX_COMPONENT_REOPEN'
TARGETS = {(0, 'Vert'): [2, 6], (1, 'Edge'): [6, 8], (0, 'Face'): [1]}


def setup(path, fixtures, hashes=None):
    global hidden, audit, check
    sys.dont_write_bytecode = True
    if (os.environ.get('AXISMELD_MAX_HIDDEN_REOPEN') or path.resolve(strict=True) != path
            or (hashes and hashlib.sha256(path.read_bytes()).hexdigest() != hashes['hidden'])):
        raise RuntimeError('Invalid audit helper')
    spec = importlib.util.spec_from_file_location('_hidden', path)
    hidden = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hidden)
    hidden.helpers(fixtures, hashes)
    audit, check = hidden.audit, hidden.check


def expected(base):
    result = copy.deepcopy(base['observed'])
    for (i, domain), ids in TARGETS.items():
        owner = result['owners'][i]
        group = owner['sets'][domain]
        check(group['ids'] != ids, 'Expected an actual edit')
        group.update(ids=ids, geometry=[owner['mesh'][domain][j - 1] for j in ids])
    return result


def inputs(args):
    seed, batch = args.seed.resolve(strict=True), args.patch.resolve(strict=True)
    bridge, patch = batch / 'bridge', batch / 'patch'
    files = dict(source=seed / 'seed/probe.max', changed=patch / 'changed.max', receipt=seed / 'result.json',
                 raw=args.helper.absolute(), hidden=args.hidden_helper, events=seed / 'reopen/events.jsonl',
                 update=patch / 'updated.json', report=patch / 'patch.json', local=bridge / 'source.json',
                 blend=bridge / 'local.blend', native=bridge / 'native.max', batch=batch / 'result.json')
    for stage in ('seed', 'reopen'):
        files[stage] = seed / stage / 'result.json'
        files[stage + '_script'] = seed / stage / 'probe.py'
    files.update({name: args.fixtures / name for name in hidden.HELPERS})
    check(all(p.resolve(strict=True) == p for p in files.values()), 'Unexpected path redirection')
    hashes = {k: audit.digest(p) for k, p in files.items()}
    trusted = hidden.helper_hashes(files['raw'].read_bytes())
    check(all(hashes[key] in trusted for key in ('raw', 'seed_script', 'reopen_script')), 'Wrong native probe')
    receipt, local, report, update, run = (audit.read(files[k]) for k in
                                           ('receipt', 'local', 'report', 'update', 'batch'))
    base = receipt['seed']
    handles = base['handles']
    check(receipt['passed'] is True and base == receipt['reopen'] == audit.read(files['seed'])
          == audit.read(files['reopen']) and base['version'][0] == 28000 and len(set(handles)) == len(handles) == 2
          and all(type(h) is int and h > 0 for h in handles)
          and handles == [row['handle'] for row in base['observed']['owners']], 'Unverified sample')
    check(args.source_sha256.lower() == hashes['source'] == hashes['native'] == base['sha256']
          == local['source'] == update['source'] and hashes['blend'] == local['blend'] == update['blend']
          and args.changed_sha256.lower() == hashes['changed'] == update['changed'] != hashes['source']
          and run['passed'] is True and run['receipt'] == update, 'Wrong files or receipt')
    check(report['ok'] is True and report['patched'] == 0 and report['max_component_sets'] == 3
          and 'MAX_COMPONENT_UNSUPPORTED' not in json.dumps(report) and not report.get('copied'), 'Wrong PATCH')
    before = audit.currents(files['events'], handles)
    return files, hashes, base, [before[str(h)] for h in handles]


def worker():
    from pymxs import runtime as rt

    folder = SCRIPT.parent
    job = Path(os.environ['AXISMELD_EXCHANGE_JOB']).resolve(strict=True)
    spec = json.loads(job.read_text(encoding='utf8'))
    if (job != folder / 'job.json' or SCRIPT.name != 'audit.py' or spec['nonce'] != os.environ[FLAG]
            or Path(rt.getMAXIniFile()).resolve() != folder / '3dsmax.ini'
            or os.environ['AXISMELD_MAX_STANDALONE'] != '1'):
        raise RuntimeError('Private Max process required')
    try:
        hashes, base = spec['hashes'], spec['base']
        setup(folder / 'hidden.py', folder, hashes)
        raw = folder / 'raw.py'
        check(rt.maxVersion()[0] == 28000 and raw.resolve(strict=True) == raw
              and audit.digest(raw) == hashes['raw'] in hidden.helper_hashes(raw.read_bytes()), 'Wrong SDK probe')
        probe = audit.load('_raw', raw)
        results = {}
        for stage in ('source', 'changed'):
            if results:
                rt.resetMaxFile(rt.name('noPrompt'))
            probe.empty(rt)
            path = folder / (stage + '.max')
            check(path.resolve(strict=True) == path and audit.digest(path) == hashes[stage], 'Wrong copy')
            check(rt.loadMaxFile(str(path), useFileUnits=True, quiet=True, allowPrompts=False), 'Cannot load')
            row = results[stage] = hidden.snapshot(rt, probe, folder, base, stage)
            if stage == 'changed':
                # Only the expected IDs change. The native activation and disjoint decoys stay intact.
                probe.CASES = tuple((level, domain, tuple(TARGETS.get((i, domain), ids)
                                                          for i, ids in enumerate(groups)), decoy)
                                    for level, domain, groups, decoy in probe.CASES)
            row['observed'] = probe.measure(rt, folder, base['handles'], create=False)
            audit.write(folder / (stage + '.json'), row)
        audit.write(folder / 'observed.json', results)
    except Exception:
        (folder / 'error.txt').write_text(traceback.format_exc(), encoding='utf8')
    finally:
        rt.quitMax(rt.name('noPrompt'), quiet=True)


def compare(results, base, before):
    source, changed = results['source'], results['changed']
    check(source['observed'] == base['observed'], 'Raw sample changed')
    check(changed['observed'] == expected(base), 'Named members, owner or topology mismatch')
    check(source['selected'] == changed['selected'] == before, 'Preselection changed')
    check(source['hidden'] == changed['hidden'] == [dict(Vert=[], Face=[])] * 2, 'Unexpected hidden elements')
    for key in ('objects', 'named', 'units', 'matrices'):
        check(source[key] == changed[key], 'Changed ' + key)
    check(source['named'] == base['observed']['objects'], 'Wrong object set')


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--exchange', type=Path, default=SCRIPT.parents[2] / 'scripts/modules/axismeld/exchange')
    parser.add_argument('--hidden-helper', type=Path)
    for key in ('source', 'changed'):
        parser.add_argument('--' + key + '-sha256', required=True)
    for key in ('seed', 'patch', 'helper', 'output'):
        parser.add_argument('--' + key, type=Path, required=True)
    parser.add_argument('--check-only', action='store_true')
    args = parser.parse_args()
    fixtures = args.fixtures = args.fixtures.resolve(strict=True)
    args.hidden_helper = (args.hidden_helper or fixtures / 'axismeld_max_hidden_reopen.py').resolve(strict=True)
    setup(args.hidden_helper, fixtures)
    files, hashes, base, before = inputs(args)
    if args.check_only:
        print('MAX_COMPONENT_INPUTS_OK', hashes['changed'])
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
    shutil.copyfile(SCRIPT, entry)
    for name in hidden.HELPERS:
        shutil.copyfile(files[name], folder / name)
    for name in ('hidden', 'raw', 'source', 'changed'):
        shutil.copyfile(files[name], folder / (name + files[name].suffix))
    nonce = secrets.token_hex(24)
    audit.write(job, dict(nonce=nonce, hashes=hashes, base=base))
    env = exchange._environment(folder, job, max_scene=True)
    for flag in (hidden.FLAG, hidden.common.FLAG, audit.FLAG, 'AXISMELD_MAX_SUBOBJECT_PROBE'):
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
    compare(results, base, before)
    audit.write(root / 'result.json', dict(passed=True, hashes=hashes, **results))
    print('MAX_COMPONENT_REOPEN_OK', root / 'result.json')


if os.environ.get(FLAG):
    worker()
elif __name__ == '__main__':
    launch()
