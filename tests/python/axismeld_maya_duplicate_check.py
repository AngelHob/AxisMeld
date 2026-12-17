# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check saved Maya observations, including partial runs. No Maya installation required."""
import argparse
import json
from pathlib import Path


TARGETS = {'point': '|Panel.vtx[1]', 'edge': '|Panel.e[3]', 'face': '|Panel.f[0]', 'object': '|Panel'}
GROUPS = {'Border', 'Combined', 'Edges', 'Faces', 'Remote', 'Vertices', 'Whole'}


def check(kind, case):
    start, after, undo, redo = (case[k] for k in ('before', 'after', 'undo', 'redo'))
    assert start['selection'] == [TARGETS[kind]]
    assert after['selection'] == (['|Panel1'] if kind == 'object' else start['selection'])
    assert start['components'] == after['components'] == (kind != 'object')
    assert after['nextUndo'] == 'Duplicate'
    assert start['sets'].keys() == after['sets'].keys() == redo['sets'].keys() == GROUPS
    assert len(start['shapes']) == 1 and len(after['shapes']) == 2
    for key, value in start['shapes'].items():
        assert after['shapes'][key] == value
    for key in ('uuid', 'transform'):
        assert len({row[key] for row in after['shapes'].values()}) == 2
    for row in after['shapes'].values():
        assert (row['vertices'], row['edges'], row['faces']) == (10, 13, 4)
    for name, members in start['sets'].items():
        assert sorted(members + [m.replace('Panel', 'Panel1') for m in members]) == after['sets'][name]
    for key in ('shapes', 'selection', 'components', 'sets'):
        assert undo[key] == start[key], (kind, 'undo', key)
    for key in ('shapes', 'selection', 'components'):
        assert redo[key] == after[key], (kind, 'redo', key)
    # Log redo differences separately. A future Maya version may resolve them.
    return {k: dict(missing=sorted(set(v) - set(redo['sets'][k])),
                    added=sorted(set(redo['sets'][k]) - set(v)))
            for k, v in after['sets'].items() if sorted(v) != sorted(redo['sets'][k])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('files', type=Path, nargs='*', help='Results with an explicit trigger field')
    parser.add_argument('--keys-only', type=Path, nargs='+', default=[],
                        help='Legacy probes using only Ctrl+D, prior to the menu fallback')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Assertions required')
    seen = set()
    for path, legacy in [(p, False) for p in args.files] + [(p, True) for p in args.keys_only]:
        data = json.loads(path.read_text(encoding='utf8'))
        for kind, case in data['cases'].items():
            trigger = case.get('trigger', 'Ctrl+D' if legacy else None)
            if trigger != 'Ctrl+D' or case.get('after', {}).get('nextUndo') != 'Duplicate':
                print('SKIP', kind, trigger)
                continue
            print('OBSERVED', kind, json.dumps(check(kind, case), sort_keys=True))
            seen.add(kind)
    assert seen == TARGETS.keys(), sorted(TARGETS.keys() - seen)
    print('MAYA_DUPLICATE_CHECK_OK', len(seen))


if __name__ == '__main__':
    main()
