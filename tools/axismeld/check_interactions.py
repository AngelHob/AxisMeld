# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check selected UI interactions serially or verify completed evidence with audit --batch."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
import check_isolation as serial
import check_topology_edges as edges
from check_isolation import digest, require

sys.path.insert(0, str(HERE.parents[2] / 'tests/python'))
import axismeld_interaction_audit as audit


CHECKS = {key: (module, *flags.split()) for key, (module, flags, _) in audit.CASES.items()}
GROUPS = {
    'shelf': ('shelf', 'shelfdrag', 'shelfPage', 'shelfNames'),
    'dock': tuple(audit.dock.CASES),
    'marking': ('mark', 'escape', 'escapeOther'),
    'editing': ('closure', 'lasso', 'late', 'time', 'targets'),
    'panel': ('hide', 'direct', 'same'),
}


def identify(exe, tests):
    result = serial.sources(exe, tests)
    for path in (HERE, Path(edges.__file__), Path(audit.__file__)):
        result['helpers'][path.name] = digest(path)
    require(result['scripts'] and all(result['helpers'].values()), 'missing runtime or common helpers')
    return result


def helpers(key, tests):
    names = audit.HELPERS.get(key, '').split()
    if key in GROUPS['dock']:
        names.extend(audit.dock.HELPERS)
    if key in GROUPS['marking']:
        names.append('hotbox_image_fixture')
    result = {}
    for name in names:
        path = tests / ('axismeld_' + name + '.py')
        require(path.resolve(strict=True) == path, 'redirected ' + path.name)
        result[name if key in ('closure','lasso') else path.name] = digest(path)
    return result


def decode(blob):
    return json.loads(blob, object_pairs_hook=serial.unique)


def verifier(tests, plan):
    # Keep case-specific inputs out of the shared batch key so an unrelated helper edit
    # does not invalidate the entire batch. Check them before and after each launch.
    initial = {key: helpers(key, tests) for key in plan}

    def evidence(key, folder, fixtures, binary, script):
        files = {}

        def fetch(name):
            path = folder / name
            require(path.name == name and path.resolve(strict=True) == path, 'invalid evidence ' + name)
            blob = path.read_bytes()
            files[name] = sha256(blob).hexdigest()
            return blob

        def image(name):
            edges.png(fetch(name), name)
            return files[name]

        try:
            require(__debug__ and fixtures == tests and folder.name == key, 'unexpected context')
            result = audit.observations(key, fetch, decode, image)
            if key not in ('shelf','mark','shelfdrag','escape','escapeOther'):
                require(result['binarySha256' if key == 'targets' else 'binary'].lower() == binary, 'host')
                require(key == 'targets' or result['script'] == script, 'script')
            if key in audit.HELPERS:
                require(result['helpers'] == initial[key], 'reported helpers')
            require(helpers(key, tests) == initial[key], 'helpers changed during run')
            log = folder.parent / (key + '.log')
            require(log.resolve(strict=True) == log, 'redirected launcher log')
            record = dict(name=key, binary=binary, script=script, helpers=initial[key],
                          launcher=digest(log), files=files)
            return sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()
        except (AssertionError, KeyError, IndexError, TypeError, AttributeError, StopIteration) as exc:
            import traceback
            frame = traceback.extract_tb(exc.__traceback__)[-1]
            raise ValueError(f'{key} {frame.name}:{frame.lineno} {exc or frame.line}') from exc

    return evidence


def offline(argv):
    parser = argparse.ArgumentParser(description='Verify locally without launching any window.')
    parser.add_argument('--batch', type=Path, required=True)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=serial.TESTS)
    parser.add_argument('--only', choices=CHECKS, nargs='+', action='extend')
    args = parser.parse_args(argv)
    root, exe, tests = (p.resolve(strict=True) for p in (args.batch, args.blender, args.fixtures))
    batch = serial.previous(root, root.parent)
    data = decode((root / 'result.json').read_bytes())
    rows = batch['rows']
    require(data['blender'] == str(exe) and exe.suffix.lower() == '.exe', 'host path')
    require(rows and list(rows) == data['plan'][:len(rows)] and set(rows) <= CHECKS.keys(), 'plan')
    if not args.only:
        require(data['passed'] is True and list(rows) == data['plan'], 'incomplete batch')
    plan = list(dict.fromkeys(args.only or rows))
    verify = verifier(tests, plan)
    report = dict(binary=digest(exe), sources=identify(exe, tests))
    for key in plan:
        prior = rows.get(key)
        require(prior and 'error' not in prior and type(prior['reused']) is bool and
                (prior['reused'] or prior['source'] == str(root / key)), 'missing or inconsistent ' + key)
        module, *flags = CHECKS[key]
        driver = tests / ('axismeld_' + module + '.py')
        command = [sys.executable, '-I', '-B', '-X', 'utf8', str(driver), '--blender', str(exe),
                   '--output', str(root / key), *flags, '--fixtures', str(tests)]
        row = dict(name=key, script=digest(driver), command=command)
        if not serial.reuse(batch, report, row, tests, verify):
            raise ValueError(key + ': ' + row['rerun_reason'])
        print(key, row['receipt'])
    require(digest(exe) == report['binary'] and identify(exe, tests) == report['sources'], 'inputs changed')


def main(argv):
    try:
        require(__debug__, 'assertions required')
        if argv[:1] == ['audit']:
            offline(argv[1:])
            return 0
        args = serial.parse(argv, checks=CHECKS, groups=GROUPS, quick=(), description=__doc__)
        if args.list:
            for key in args.plan:
                print(key, *CHECKS[key])
            return 0
        require(args.plan, 'select --only NAME ..., --group GROUP or --all')
        require(sys.platform == 'win32', 'Windows required')
        with serial.exclusive():
            verify = verifier(args.fixtures.resolve(strict=True), args.plan)
            return 0 if serial.run(args, checks=CHECKS, fixture_cases=CHECKS,
                                   identify=identify, verify_case=verify) else 1
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
