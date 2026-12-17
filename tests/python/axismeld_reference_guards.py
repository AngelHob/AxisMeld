# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Alter only a private copy of a synthetic library. The scene SHA stays constant."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld.exchange import direct


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path, required=True, help='Passed Maya ASCII reference probe')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--only', nargs='+', choices=('untracked', 'deferred', 'library'))
    args = parser.parse_args()
    base = args.baseline.resolve(strict=True)
    root = args.output.resolve()
    prior = json.loads((base / 'result.json').read_text('utf8'))
    assert prior['fixture'] == 'axismeld-maya-reference-v1' and prior['extension'] == 'ma'
    assert prior['passed'] and prior['sourceVerified'] and not root.is_relative_to(base)
    assert all(p.as_posix().isascii() and not any(c in str(p) for c in '$;%#{}"') for p in (root, base))
    root.mkdir(parents=True)
    names = ('seed.ma', 'library.ma', 'deferred.ma')
    for name in names:
        assert direct.digest(base / name) == prior['files'][name]
        text = (base / name).read_bytes()
        if name == 'seed.ma':
            assert text.count((base / 'library.ma').as_posix().encode()) >= 4
            text = text.replace(base.as_posix().encode() + b'/', root.as_posix().encode() + b'/')
            assert base.as_posix().encode() not in text
        with (root / name).open('xb') as stream:
            stream.write(text)
    source, sha, data = direct.read(root / 'seed.ma')
    local, = [row for row in data['nodes'] if row['name'] == 'LocalPanel']
    stamp = data['referenceStamp']
    assert stamp['verified'] and stamp['count'] == 3 and stamp['loaded'] == 2
    update = dict(version=1, nodes=[dict(local, changes=['name'], name='LocalReview')],
                  start=data['start'], end=data['end'], fps=data['fps'], materials=data['materials'])
    checks = {}

    def reject(label, payload):
        out = root / ('rejected-' + label + '.ma')
        try:
            direct.write(out, payload, source=source, sha=sha)
        except RuntimeError as exc:
            assert 'External references changed' in str(exc), str(exc)
            checks[label] = True
            (root / (label + '.json')).write_text(json.dumps({'source': sha, 'rejected': label}), encoding='utf8')
        else:
            raise AssertionError('Unverified reference edit reached publication')
        assert not out.exists() and direct.digest(source) == sha

    if not args.only or 'untracked' in args.only:
        reject('untracked', update)
    # Add a harmless comment. Topology, transform and node names stay identical.
    for label in ('deferred', 'library'):
        if args.only and label not in args.only:
            continue
        target = root / (label + '.ma')
        assert not target.is_symlink() and direct.digest(target) == prior['files'][target.name]
        with target.open('ab') as stream:
            stream.write(b'\n// Synthetic reference revision\n')
        assert direct.digest(target) != prior['files'][target.name]
        reject(label, dict(update, referenceStamp=stamp))
        if label == 'deferred':
            # Restore only this scratch asset so the second test is independent.
            target.write_bytes((base / target.name).read_bytes())
            assert direct.digest(target) == prior['files'][target.name]
    assert all(direct.digest(base / name) == prior['files'][name] for name in names)
    with (root / 'result.json').open('x', encoding='utf8') as stream:
        json.dump(dict(passed=True, refused=checks, source=sha, stamp=stamp), stream, indent=2)
    print('REFERENCE_GUARDS_OK', checks)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    main()
