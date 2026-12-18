# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native, single-domain Editable Poly named-set experiments on synthetic copies only."""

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


FLAG = 'AXISMELD_MAX_SUBOBJECT_WRITE'
ACTIONS = ('rename', 'remove', 'update', 'rebuild')
# Subobject level, new membership, independent sibling.
DOMAINS = {'Vert': (1, [2, 6], [3]), 'Edge': (2, [3, 8], [9]), 'Face': (4, [2, 3], [1])}
NAME, SIBLING, RENAMED = 'ProbeSet', 'Witness', 'Review'

# The managed interface takes ref string. Pass the label as data, not expression text.
CHANGE = """(fn amChangeSet h idx textValue = (
    local api = (dotNetClass "Autodesk.Max.GlobalInterface").Instance
    local inode = api.COREInterface.GetINodeByHandle h
    if inode == undefined or inode.Handle != h do throw "Unexpected owner"
    local obj = inode.ObjectRef
    local iface = (obj.GetType()).GetInterface "Autodesk.Max.IBaseObject"
    local methodName = if idx < 0 then "RemoveSubSelSet" else "SetNamedSelSetName"
    local methodInfo = iface.GetMethod methodName
    if methodInfo == undefined do throw "Unknown method"
    local n = if idx < 0 then 1 else 2
    local args = dotNetObject "System.Object[]" n
    if idx >= 0 do args.SetValue idx 0
    args.SetValue textValue (n - 1)
    methodInfo.Invoke obj args
    true
))"""


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def truth(base, domain, action):
    result = {}
    for owner in base['observed']['owners']:
        result[str(owner['handle'])] = {d: {g['name']: g['ids']} for d, g in owner['sets'].items()}
    target = result[str(base['handles'][0])][domain]
    target[SIBLING] = DOMAINS[domain][2]
    if action == 'rename':
        target[RENAMED] = target.pop(NAME)
    elif action == 'remove':
        del target[NAME]
    elif action in ('update', 'rebuild'):
        target[NAME] = DOMAINS[domain][1]
    return result


def matches(observation, base, domain, action):
    return (not observation['issues'] and observation['groups'] == truth(base, domain, action)
            and observation['scene'] == [base['observed']['objects']])


class Scene:
    def __init__(self, rt, helper, folder, record, case):
        self.rt, self.probe, self.folder, self.base, self.case = rt, helper, folder, record, case
        self.call = rt.execute(helper.MANAGED)
        self.level = rt.execute('(fn amDomain v = (subObjectLevel = v; subObjectLevel))')
        self.ids = rt.execute('(fn amIds v = (v as array))')
        self.bits = rt.execute('(fn amBits v = (v as bitarray))')

    def log(self, stage, **fields):
        self.probe.event(self.folder, stage, case=self.case, **fields)

    def focus(self, handle, domain):
        rt = self.rt
        node = rt.maxOps.getNodeByHandle(handle)
        require(rt.isValidNode(node) and int(node.handle) == handle, 'Wrong node')
        rt.select(node)
        rt.execute('max modify mode')
        rt.modPanel.setCurrentObject(node.baseObject)
        n = DOMAINS[domain][0]
        require(self.level(n) == n and rt.modPanel.getCurrentObject() == node.baseObject
                and [int(o.handle) for o in rt.selection] == [handle], 'Wrong editor focus')
        self.handle, self.mesh = handle, node.baseObject
        self.get = getattr(rt.polyOp, 'get' + domain + 'Selection')
        self.put = getattr(rt.polyOp, 'set' + domain + 'Selection')

    def names(self):
        return list(map(str, self.call(self.handle, 0, NAME)))

    def current(self):
        return list(map(int, self.ids(self.get(self.mesh))))

    def choose(self, values):
        self.put(self.mesh, self.bits(self.rt.Array(*values)))
        require(self.current() == values, 'Could not set exact selection')

    def snapshot(self, stage):
        rt = self.rt
        require(len(rt.objects) == 2, 'Unexpected scene nodes')
        result = dict(groups={}, scene=[], issues=[], current={}, names={})
        for i in range(1, rt.getNumNamedSelSets() + 1):
            result['scene'].append([str(rt.getNamedSelSetName(i)),
                                    [int(rt.getNamedSelSetItem(i, j).handle)
                                     for j in range(1, rt.getNamedSelSetItemCount(i) + 1)]])
        for index, owner in enumerate(self.base['observed']['owners']):
            h = owner['handle']
            node = rt.maxOps.getNodeByHandle(h)
            require(str(node.name) == 'Twin' and (node.pos.x, node.pos.y, node.pos.z) == (index * 20, 0, 0)
                    and self.probe.geometry(rt, node) == owner['mesh'], 'Geometry or node changed')
            groups = result['groups'][str(h)] = {}
            for domain in DOMAINS:
                self.focus(h, domain)
                label = f'{h}/{domain}'
                names = result['names'][label] = self.names()
                old = result['current'][label] = self.current()
                items = groups[domain] = {}
                counts = Counter(name.casefold() for name in names)
                for name in names:
                    if not name or counts[name.casefold()] != 1:
                        result['issues'].append([label, 'AMBIGUOUS', name])
                        continue
                    self.choose([])
                    self.call(h, 2, name)
                    ids = items[name] = self.current()
                    if not ids:
                        result['issues'].append([label, 'EMPTY', name])
                self.choose(old)
                self.level(0)
        self.log(stage, observation=result)
        return result

    def edit(self, domain, action):
        h = self.base['handles'][0]
        self.probe.objects(self.rt, self.base['handles'])
        self.focus(h, domain)
        require(self.names() == [NAME], 'Unexpected starting labels')
        self.choose(DOMAINS[domain][2])
        self.call(h, 1, SIBLING)
        self.level(0)
        require(matches(self.snapshot('witness'), self.base, domain, 'witness'), 'Unsafe witness')
        self.focus(h, domain)
        before = self.names()
        change = self.rt.execute(CHANGE) if action != 'update' else None
        self.log('attempt', names=before, selection=self.current())
        try:
            if action == 'rename':
                change(h, before.index(NAME), RENAMED)
            if action in ('remove', 'rebuild'):
                change(h, -1, NAME)
                self.log('removed', names=self.names(), selection=self.current())
                if action == 'rebuild':
                    require(self.names() == [SIBLING], 'Removal did not preserve the sibling')
            if action in ('update', 'rebuild'):
                self.choose(DOMAINS[domain][1])
                self.call(h, 1, NAME)
            error = None
        except Exception:
            error = traceback.format_exc()
        self.log('edited', names=self.names(), selection=self.current(), error=error)
        self.level(0)
        return error


def run_cases(rt, helper, folder, spec):
    base, files = spec['base'], spec['saved']
    helper.empty(rt)
    require(rt.maxVersion()[0] == 28000, 'Requires Max 2026')
    root = folder.parent
    cases = list(files) if files is not None else [
        a + '-' + d for a in (spec['only'] or ACTIONS[:-1]) for d in DOMAINS]
    results = {}
    for case in cases:
        action, domain = case.split('-')
        require(action in ACTIONS and domain in DOMAINS, 'Invalid case')
        source = root / 'raw.max' if files is None else root / 'new' / (case + '.max')
        sha = base['sha256'] if files is None else files[case]
        require(source.resolve(strict=True) == source and helper.sha(source) == sha, 'Wrong input')
        if results:
            rt.resetMaxFile(rt.name('noPrompt'))
        helper.event(folder, 'opening', case=case)
        require(rt.loadMaxFile(str(source), quiet=True, useFileUnits=True, allowPrompts=False), 'Load failed')
        scene = Scene(rt, helper, folder, base, case)
        row = results[case] = {}
        try:
            if files is None:
                row['error'] = scene.edit(domain, action)
            obs = row['observed'] = scene.snapshot('observed')
            row['exact'] = not row.get('error') and matches(obs, base, domain, action)
            if files is None:
                target = root / 'new' / (case + '.max')
                require(not os.path.lexists(target)
                        and rt.saveMaxFile(str(target), useNewFile=False, quiet=True), 'Save failed')
                row['sha256'] = helper.sha(target)
        except Exception:
            row.update(exact=False, failure=traceback.format_exc())
        if files is None and action == 'update' and not spec['only'] and not row['exact']:
            cases.append('rebuild-' + domain)
        require(helper.sha(source) == sha, 'Unexpected input mutation')
        helper.write(folder / (case + '.json'), row)
    helper.write(folder / 'result.json', results)


def worker():
    from pymxs import runtime as rt

    job = Path(os.environ['AXISMELD_EXCHANGE_JOB']).resolve(strict=True)
    spec, folder = json.loads(job.read_text(encoding='utf-8')), job.parent
    require(job.name == 'job.json' and folder.name in ('write', 'reopen')
            and Path(__file__).resolve() == folder / 'audit.py'
            and (spec['saved'] is None) == (folder.name == 'write')
            and Path(rt.getMAXIniFile()).resolve() == folder / '3dsmax.ini'
            and os.environ[FLAG] == spec['nonce'], 'Dedicated private process required')
    try:
        helper = folder / 'raw.py'
        require(hashlib.sha256(helper.read_bytes()).hexdigest() == spec['helper'], 'Wrong helper')
        run_cases(rt, load('_raw', helper), folder, spec)
    except Exception:
        (folder / 'error.txt').write_text(traceback.format_exc(), encoding='utf-8')
    finally:
        rt.quitMax(rt.name('noPrompt'), quiet=True)


def compare(before, after):
    results = {}
    for case, row in before.items():
        other = after.get(case, {})
        observed, reopened = row.get('observed'), other.get('observed')
        same = bool(observed and reopened and all(observed[k] == reopened[k] for k in ('groups', 'scene', 'issues')))
        results[case] = dict(passed=bool(row['exact'] and other.get('exact') and same),
                             persisted=same, write=row, reopen=other)
    return results


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('seed', 'output', 'helper', 'exchange'):
        parser.add_argument('--' + option, type=Path, required=True)
    parser.add_argument('--only', choices=ACTIONS, action='append')
    args = parser.parse_args()
    sys.dont_write_bytecode = True
    require(not os.environ.get('AXISMELD_MAX_SUBOBJECT_PROBE'), 'Conflicting probe')
    helper = load('_raw', args.helper)
    seed = args.seed.resolve(strict=True)
    paths = dict(source=seed / 'seed/probe.max', receipt=seed / 'result.json', helper=args.helper)
    hashes = {name: helper.sha(path) for name, path in paths.items()}
    receipt = helper.read(paths['receipt'])
    base = receipt['seed']
    require(receipt['passed'] is True and base == receipt['reopen']
            and hashes['source'] == base['sha256'], 'Unverified synthetic scene')
    for stage in ('seed', 'reopen'):
        require(helper.read(seed / stage / 'result.json') == base
                and helper.sha(seed / stage / 'probe.py') == hashes['helper'], 'Wrong helper or receipt')
    exchange = load('_probe_exchange', args.exchange / '__init__.py')
    from _probe_exchange.max_process import run_private

    exe = exchange.find_program('.max')
    require(exe and exe.name.lower() == '3dsmax.exe', 'Standalone Max required')
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    (root / 'new').mkdir()
    shutil.copyfile(paths['source'], root / 'raw.max')

    def run(stage, files):
        folder = root / stage
        folder.mkdir()
        entry, job = folder / 'audit.py', folder / 'job.json'
        shutil.copyfile(Path(__file__).resolve(), entry)
        shutil.copyfile(args.helper, folder / 'raw.py')
        nonce = secrets.token_hex(24)
        helper.write(job, dict(nonce=nonce, base=base, saved=files, helper=hashes['helper'],
                               only=list(dict.fromkeys(args.only or []))))
        env = exchange._environment(folder, job, max_scene=True)
        env[FLAG] = nonce
        code = run_private(exchange._max_command(exe, entry, standalone=True), folder, env, 180)
        if (folder / 'error.txt').exists():
            raise RuntimeError((folder / 'error.txt').read_text(encoding='utf-8'))
        require(code == 0 and (folder / 'result.json').is_file(), f'Private process failed ({code}), see {folder}')
        return helper.read(folder / 'result.json')

    files = {}
    try:
        written = run('write', None)
        files = {name: row['sha256'] for name, row in written.items() if 'sha256' in row}
        reopened = run('reopen', files) if files else {}
    finally:
        after = {name: helper.sha(path) for name, path in paths.items()}
        actual = {name: helper.sha(root / 'new' / (name + '.max')) for name in files}
        copy = helper.sha(root / 'raw.max')
        helper.write(root / 'hashes.json', dict(before=hashes, after=after, copy=copy, saved=files, actual=actual))
        require(hashes == after and copy == hashes['source'] and files == actual, 'Input or output changed')
    results = compare(written, reopened)
    done = bool(results) and all('observed' in v['reopen'] and 'failure' not in v['reopen'] for v in results.values())
    passed = done and all(v['passed'] for v in results.values())
    helper.write(root / 'result.json', dict(completed=done, passed=passed, cases=results))
    print(root / 'result.json', {k: v['passed'] for k, v in results.items()})
    require(done, 'Incomplete observations, see per-case evidence')


if os.environ.get(FLAG):
    worker()
elif __name__ == '__main__':
    launch()
