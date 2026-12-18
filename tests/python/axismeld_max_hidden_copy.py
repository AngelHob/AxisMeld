# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Does an independent Editable Poly copy recover named sets without changing the hidden source?"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sys
import traceback


FLAG = 'AXISMELD_MAX_HIDDEN_COPY'
COMMON = Path(__file__).with_name('axismeld_max_hidden_accept.py')
sys.dont_write_bytecode = True
sys.path.insert(0, str(COMMON.resolve().parent))
from axismeld_max_hidden_accept import check, masks, module, state


def observe(rt, probe, folder, spec):
    probe.empty(rt)
    check(rt.maxVersion()[0] == 28000, 'Requires Max 2026')
    scene = folder / 'copy.max'
    base = spec['base']
    check(scene.resolve(strict=True) == scene and probe.sha(scene) == spec['hashes']['source'], 'Wrong scene')
    check(rt.loadMaxFile(str(scene), useFileUnits=True, quiet=True, allowPrompts=False), 'Load failed')
    nodes = [rt.maxOps.getNodeByHandle(h) for h in base['handles']]
    source = nodes[0]
    expected = base['observed']['owners'][0]
    ids = rt.execute('(fn amCloneIds v = (v as array))')
    level = rt.execute('(fn amCloneLevel v = (subObjectLevel = v; subObjectLevel))')
    activate = rt.execute(probe.MANAGED)
    checkpoints = []

    def sample(step):
        selected = [{stem: list(ids(getattr(rt.polyOp, 'get' + stem + 'Selection')(n.baseObject)))
                     for _, stem, _, _ in probe.CASES} for n in nodes]
        snap = dict(step=step, selected=selected, hidden=masks(rt, nodes, ids))
        checkpoints.append(snap)
        probe.event(folder, 'source', **snap)

    sample('loaded')
    rt.select(source)
    rt.execute('max modify mode')
    rt.modPanel.setCurrentObject(source.baseObject)
    check(level(4) == 4, 'Cannot enter face level')
    before = state(rt, probe, nodes, ids, base)
    probe.event(folder, 'before', state=before)
    check(before['hidden'] == [{'Face': [1], 'Vert': [1, 4]}, {'Face': [], 'Vert': []}]
          and before['selected'][0]['Edge'] == [3] and before['objects'] == [source.handle]
          and before['target'] == int(rt.getHandleByAnim(source.baseObject)), 'Not the edge-3 case')
    sample('active')
    level(0)
    sample('leaveFace')
    clone = rt.copy(source)
    sample('copy')
    h, poly = int(clone.handle), clone.baseObject
    orig = [int(rt.getHandleByAnim(n.baseObject)) for n in nodes]
    fresh = int(rt.getHandleByAnim(poly))
    probe.event(folder, 'clone', handle=h, baseHandle=fresh, originals=orig, hidden=masks(rt, [clone], ids))
    check(h > 0 and h not in base['handles'] and rt.maxOps.getNodeByHandle(h) == clone
          and len(rt.objects) == 3 and fresh > 0 and fresh not in orig, 'Not independent')
    check(probe.geometry(rt, clone) == expected['mesh'], 'Copied topology mismatch')
    rt.select(clone)
    rt.modPanel.setCurrentObject(poly)
    check(rt.modPanel.getCurrentObject() == poly and [n.handle for n in rt.selection] == [h], 'Wrong focus')
    sample('focusCopy')
    rt.polyOp.unHideAllFaces(poly)
    rt.polyOp.unHideAllVerts(poly)
    check(masks(rt, [clone], ids) == [dict(Face=[], Vert=[])], 'Cannot reveal clone')
    sample('revealCopy')
    groups = {}
    for number, stem, _, _ in probe.CASES:
        check(level(number) == number and rt.modPanel.getCurrentObject() == poly, 'Wrong level')
        labels = list(map(str, activate(h, 0, probe.LABEL)))
        item = groups[stem] = dict(names=labels, expected=expected['sets'][stem]['ids'], actual=None)
        if labels == [expected['sets'][stem]['name']]:
            get = getattr(rt.polyOp, 'get' + stem + 'Selection')
            getattr(rt.polyOp, 'set' + stem + 'Selection')(poly, rt.execute('#{}'))
            check(not len(ids(get(poly))), 'Could not clear clone')
            activate(h, 2, probe.LABEL)
            item['actual'] = list(map(int, ids(get(poly))))
        probe.event(folder, 'recall', domain=stem, **item)
        sample('recall' + stem)
    check(probe.geometry(rt, clone) == expected['mesh'], 'Clone changed')
    level(0)
    check(rt.maxOps.getNodeByHandle(h) == clone and int(rt.getHandleByAnim(clone.baseObject)) == fresh,
          'Temporary node identity changed')
    rt.delete(clone)
    sample('deleteCopy')
    rt.select(source)
    rt.modPanel.setCurrentObject(source.baseObject)
    level(4)
    sample('restorePanel')
    after = state(rt, probe, nodes, ids, base)
    changed = [c['step'] for c in checkpoints if any(c[k] != before[k] for k in ('selected', 'hidden'))]
    full = all(row['actual'] == row['expected'] for row in groups.values())
    return dict(passed=full and before == after and not changed, copyComplete=full, restored=before == after,
                firstChange=changed[0] if changed else None, changed=changed, before=before, after=after,
                groups=groups, checkpoints=checkpoints)


def worker():
    from pymxs import runtime as rt

    job = Path(os.environ['AXISMELD_EXCHANGE_JOB']).resolve(strict=True)
    folder = job.parent
    spec = json.loads(job.read_text(encoding='utf-8'))
    check(Path(__file__).resolve() == folder / 'probe.py' and job.name == 'job.json'
          and Path(rt.getMAXIniFile()).resolve() == folder / '3dsmax.ini'
          and os.environ[FLAG] == spec['nonce'], 'Private process required')
    try:
        helper = folder / 'raw.py'
        check(hashlib.sha256(helper.read_bytes()).hexdigest() == spec['hashes']['helper'], 'Wrong helper')
        probe = module('_raw', helper)
        result = observe(rt, probe, folder, spec)
        probe.write(folder / 'observed.json', result)
    except Exception:
        (folder / 'error.txt').write_text(traceback.format_exc(), encoding='utf-8')
    finally:
        rt.quitMax(rt.name('noPrompt'), quiet=True)


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('seed', 'hidden', 'helper', 'output', 'exchange'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    check(not os.environ.get('AXISMELD_MAX_SUBOBJECT_PROBE'), 'Conflicting probe')
    probe = module('_raw', args.helper)
    files = dict(helper=args.helper, source=args.hidden / 'face1/seed/probe.max', raw=args.seed / 'seed/probe.max',
                 receipt=args.seed / 'result.json', saved=args.hidden / 'make/face1.json')
    hashes = {k: probe.sha(path) for k, path in files.items()}
    receipt, previous = probe.read(files['receipt']), probe.read(args.hidden / 'hashes.json')
    base = receipt['seed']
    check(receipt['passed'] is True and receipt['reopen'] == base and previous['before'] == previous['after']
          and hashes['raw'] == base['sha256'] == previous['before']['source']
          and hashes['helper'] == previous['before']['helper'] == probe.sha(args.seed / 'seed/probe.py')
          and hashes['receipt'] == previous['before']['result']
          and hashes['source'] == probe.read(files['saved'])['sha256'], 'Unverified synthetic fixture')
    exchange = module('_probe_exchange', args.exchange / '__init__.py')
    from _probe_exchange.max_process import run_private

    exe = exchange.find_program('.max')
    check(exe and exe.name.lower() == '3dsmax.exe', 'Requires standalone Max')
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    folder = root / 'private'
    folder.mkdir()
    entry, job = folder / 'probe.py', folder / 'job.json'
    shutil.copyfile(Path(__file__).resolve(), entry)
    shutil.copyfile(COMMON, folder / COMMON.name)
    shutil.copyfile(args.helper, folder / 'raw.py')
    shutil.copyfile(files['source'], folder / 'copy.max')
    nonce = secrets.token_hex(24)
    probe.write(job, dict(nonce=nonce, hashes=hashes, base=base))
    env = exchange._environment(folder, job, max_scene=True)
    env[FLAG] = nonce
    try:
        code = run_private(exchange._max_command(exe, entry, standalone=True), folder, env, 180)
    finally:
        after = {k: probe.sha(path) for k, path in files.items()}
        copied = probe.sha(folder / 'copy.max')
        probe.write(root / 'hashes.json', dict(before=hashes, after=after, copied=copied))
        check(after == hashes and copied == hashes['source'], 'Files changed')
    if (folder / 'error.txt').exists():
        raise RuntimeError((folder / 'error.txt').read_text(encoding='utf-8'))
    check(code == 0 and (folder / 'observed.json').is_file(), f'Max failed ({code}), see {folder}')
    result = probe.read(folder / 'observed.json')
    probe.write(root / 'result.json', dict(hashes=hashes, **result))
    print(root / 'result.json', {k: result[k] for k in ('passed', 'copyComplete', 'restored', 'firstChange')})


if os.environ.get(FLAG):
    worker()
elif __name__ == '__main__':
    launch()
