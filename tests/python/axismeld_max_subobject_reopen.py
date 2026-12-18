# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Audit the trusted native probe's translated copy in a fresh private Max 2026 process."""

import argparse
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import secrets
import shutil
import sys
import traceback


FLAG = 'AXISMELD_MAX_SUBOBJECT_REOPEN'
METERS = dict(inches=.0254, feet=.3048, miles=1609.344, millimeters=.001,
              centimeters=.01, meters=1., kilometers=1000.)


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write(path, data):
    with path.open('x', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False, allow_nan=False)


def digest(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size > 0, f'Invalid input {path.name}')
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def currents(path, handles):
    rows = {str(h): {} for h in handles}
    owner = domain = None
    for line in path.read_text(encoding='utf-8').splitlines():
        event = json.loads(line)
        if event['stage'] == 'enter':
            owner, domain = str(event['handle']), event['domain']
        elif event['stage'] == 'current':
            require(owner in rows and domain not in rows[owner], 'Invalid baseline selection log')
            rows[owner][domain] = event['selected']
            owner = domain = None
    require(all(set(row) == {'Vert', 'Edge', 'Face'} for row in rows.values()), 'Incomplete selections')
    return rows


def inputs(args):
    seed, patch = args.seed.resolve(strict=True), args.patch.resolve(strict=True)
    files = dict(source=seed / 'seed/probe.max', changed=patch / 'changed.max', update=patch / 'updated.json',
                 result=seed / 'result.json', helper=args.helper, events=seed / 'reopen/events.jsonl')
    hashes = {key: digest(file) for key, file in files.items()}
    for expected, key in ((args.seed_sha256, 'source'), (args.result_sha256, 'result'),
                          (args.helper_sha256, 'helper')):
        if expected is not None:
            require(expected.lower() == hashes[key], f'Incorrect {key} SHA-256')
    base, update = read(files['result']), read(files['update'])
    require(base['passed'] is True and base['seed'] == base['reopen'], 'Baseline did not pass')
    for stage in ('seed', 'reopen'):
        require(read(seed / stage / 'result.json') == base[stage], 'Baseline stage mismatch')
        require(digest(seed / stage / 'probe.py') == hashes['helper'], 'Different probe implementation')
    record = base['reopen']
    handles = record['handles']
    require(len(handles) == 2 and all(type(h) is int and h > 0 for h in handles)
            and handles[0] != handles[1], 'Invalid handle inventory')
    require(record['sha256'].lower() == hashes['source'] == update['source'].lower()
            and update['changed'].lower() == hashes['changed'] != hashes['source']
            and update['deltaY'] == .5, 'Invalid patch receipt')
    return files, hashes, record, currents(files['events'], handles)


def positions(rt, handles):
    kind = str(rt.units.SystemType).lower().strip('#')
    scale = float(rt.units.SystemScale)
    factor = METERS[kind] * scale
    require(math.isfinite(factor) and factor > 0, 'Invalid system unit')
    result = dict(system=kind, scale=scale, metersPerUnit=factor, nodes={})
    for index, h in enumerate(handles):
        obj = rt.maxOps.getNodeByHandle(h)
        require(rt.isValidNode(obj) and obj.parent is None, 'Invalid or parented owner')
        p = obj.pos
        coords = [float(p.x), float(p.y), float(p.z)]
        meters = [v * factor for v in coords]
        result['nodes'][str(h)] = dict(native=coords, meters=meters)
        expected = [20 * index * factor, 0. if index else .5, 0.]
        require(all(math.isclose(v, target, rel_tol=0, abs_tol=1e-6) for v, target in zip(meters, expected)),
                f'Unexpected position {h}: {meters} m, expected {expected} m')
    return result


def observe(rt, probe, folder, base):
    handles = base['handles']
    probe.objects(rt, handles)
    transform = positions(rt, handles)
    selected = [int(n.handle) for n in rt.selection]
    ids = rt.execute('(fn amOriginalSelection bits = (bits as array))')
    current = {}
    for h in handles:
        mesh = rt.maxOps.getNodeByHandle(h).baseObject
        current[str(h)] = {domain: list(map(int, ids(getattr(rt.polyOp, 'get' + domain + 'Selection')(mesh))))
                           for domain in ('Vert', 'Edge', 'Face')}
    probe.event(folder, 'beforeRecall', positions=transform, objectSelection=selected, current=current)
    observed = probe.measure(rt, folder, handles, create=False)
    require(observed == base['observed'], 'Owner, topology or named membership changed')
    require(positions(rt, handles) == transform, 'Position changed during recall')
    return dict(positions=transform, objectSelection=selected, current=current, observed=observed)


def worker():
    from pymxs import runtime as rt

    job = Path(os.environ['AXISMELD_EXCHANGE_JOB']).resolve(strict=True)
    folder, spec = job.parent, read(job)
    require(job.name == 'job.json' and Path(__file__).resolve() == folder / 'audit.py'
            and Path(rt.getMAXIniFile()).resolve() == folder / '3dsmax.ini'
            and spec['nonce'] == os.environ[FLAG], 'Private audit process required')
    try:
        helper, scene = folder / 'helper.py', folder / 'changed.max'
        require(digest(helper) == spec['helper'] and scene.resolve(strict=True) == scene
                and digest(scene) == spec['changed'], 'Unexpected audit inputs')
        require(not os.environ.get('AXISMELD_MAX_SUBOBJECT_PROBE'), 'Conflicting probe')
        probe = load('raw_probe', helper)
        version = list(rt.maxVersion())
        require(version[0] == 28000, 'Requires Max 2026')
        probe.empty(rt)
        probe.event(folder, 'opening', version=version, sha256=spec['changed'])
        require(rt.loadMaxFile(str(scene), useFileUnits=True, quiet=True, allowPrompts=False), 'Cannot reopen copy')
        result = observe(rt, probe, folder, spec['base'])
        require(digest(scene) == spec['changed'], 'Audit copy was modified')
        write(folder / 'observed.json', dict(version=version, **result))
    except Exception:
        (folder / 'error.txt').write_text(traceback.format_exc(), encoding='utf-8')
    finally:
        rt.quitMax(rt.name('noPrompt'), quiet=True)


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('seed', 'patch', 'output', 'helper', 'exchange'):
        parser.add_argument('--' + option, type=Path, required=True)
    for option in ('seed', 'result', 'helper'):
        parser.add_argument('--' + option + '-sha256')
    args = parser.parse_args()
    files, hashes, base, before = inputs(args)
    sys.dont_write_bytecode = True
    exchange = load('_probe_exchange', args.exchange.resolve(strict=True) / '__init__.py')
    from _probe_exchange.max_process import run_private

    exe = exchange.find_program('.max')
    require(exe and exe.name.lower() == '3dsmax.exe', 'Standalone 3dsmax.exe required')
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    folder = root / 'audit'
    folder.mkdir()
    entry, job = folder / 'audit.py', folder / 'job.json'
    copy = folder / 'changed.max'
    shutil.copyfile(Path(__file__).resolve(), entry)
    shutil.copyfile(files['helper'], folder / 'helper.py')
    shutil.copyfile(files['changed'], copy)
    require(digest(copy) == hashes['changed'], 'Copy mismatch')
    nonce = secrets.token_hex(24)
    write(job, dict(nonce=nonce, helper=hashes['helper'], changed=hashes['changed'], base=base))
    env = exchange._environment(folder, job, max_scene=True)
    env.pop('AXISMELD_MAX_SUBOBJECT_PROBE', None)
    env[FLAG] = nonce
    try:
        code = run_private(exchange._max_command(exe, entry, standalone=True), folder, env, 180)
    finally:
        after = {key: digest(file) for key, file in files.items()}
        after_copy = digest(copy)
        write(root / 'hashes.json', dict(before=hashes, after=after, copy=after_copy))
        require(hashes == after and after_copy == hashes['changed'], 'Inputs or copy modified')
    if (folder / 'error.txt').is_file():
        raise RuntimeError((folder / 'error.txt').read_text(encoding='utf-8'))
    require(code == 0 and (folder / 'observed.json').is_file(), f'Audit failed ({code}), see {folder}')
    result = read(folder / 'observed.json')
    require(result['observed'] == base['observed'], 'Observation mismatch')
    write(root / 'result.json', dict(passed=True, hashes=hashes, baselineCurrent=before,
                                     currentMatches=before == result['current'], **result))
    print('MAX_SUBOBJECT_REOPEN_OK', root / 'result.json')


if os.environ.get(FLAG):
    worker()
elif __name__ == '__main__':
    launch()
