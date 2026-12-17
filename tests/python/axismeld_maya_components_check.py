# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify completed menu observations independently of the Maya process exit code."""
import argparse
import hashlib
import json
from pathlib import Path
import uuid

# A fixed 5 by 3 plane. Edges 15 and 16 share a corner, but the two endpoint
# stars of e[15] include 6 faces, not just the two incident to the edge.
CASES = {
    'face': ('f', [7], [7]),
    'edge': ('e', [15], [1, 2, 3, 6, 7, 8]),
    'point': ('vtx', [14], [6, 7, 11, 12]),
    'edge-ring': ('e', [15, 16, 18, 26], [1, 2, 3, 6, 7, 8, 11, 12, 13]),
    'point-ring': ('vtx', [8, 9, 14, 15], [1, 2, 3, 6, 7, 8, 11, 12, 13]),
    'face-pair': ('f', [6, 8], [6, 8]),
}


def require(value, where):
    if not value:
        raise ValueError(where)


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def names(domain, indices):
    return sorted(f'|Patch.{domain}[{index}]' for index in indices)


def verify(root):
    data = read(root / 'result.json')
    events = [json.loads(line) for line in (root / 'events.jsonl').read_text(encoding='utf8').splitlines()]
    primary, other = data['primary'], data['other']
    require(primary != other and data['components'] == 'observed', 'observation incomplete')
    require([e['api'] for e in events if e['kind'] == 'startup'] == [20260200], 'expected Maya 2026.2')
    require(set(data['cases']) == CASES.keys(), 'expected the complete six-case fixture')
    require(data['edges'] == names(*CASES['edge-ring'][:2]), 'fixture edges')
    require(data['vertices'] == names(*CASES['point-ring'][:2]), 'fixture vertices')
    expected_actions = []
    created = {}
    for kind, (domain, indices, faces) in CASES.items():
        case = data['cases'][kind]
        selection, visible = names(domain, indices), names('f', faces)
        expected_actions.append((primary, kind + '-on', 'View Selected', True))
        for step in ('before', 'on', 'saved', 'off'):
            where = f'{kind}/{step}'
            if step == 'saved':
                if '-' in kind:
                    require(step not in case and 'bookmarkEnabled' not in case, where)
                    continue
                require(case['bookmarkEnabled'] is True, where)
                expected_actions.append((primary, kind + '-bookmark', 'Bookmark Current Objects', False))
                new = set(case[step]['bookmarks']).difference(created)
                require(len(new) == 1, where)
                name = new.pop()
                record = case[step]['bookmarks'][name]
                require(name and record['members'] == visible, where + '/saved faces')
                created[name] = record
            row = case[step]
            require(row['selection'] == selection, where + '/selection')
            require(row['bookmarks'] == created, where + '/bookmarks')
            state, second = (row['panels'][key] for key in (primary, other))
            require(not second['on'] and not second['members'], where + '/second panel')
            active = step in ('on', 'saved')
            require(state['on'] is active, where + '/toggle')
            require(state['members'] == (visible if active else []), where + '/active faces')
        expected_actions.append((primary, kind + '-off', 'View Selected', False))
    require(len({uuid.UUID(row['uuid']) for row in created.values()}) == len(created) == 3, 'UUID collision')
    require(data['saved'] == created, 'scene before saving')
    actions = [(e['panel'], e['step'], e['text'], e['checked']) for e in events if e['kind'] == 'signal']
    require(actions == expected_actions, 'menu signals')
    expected_images = {kind + '.png' for kind in CASES} | {'reference.png'}
    captures = [e for e in events if e['kind'] == 'capture']
    require(len(captures) == 7 and {e['file'] for e in captures} == expected_images, 'panel captures')
    for image in captures:
        require(digest(root / image['file']) == image['sha256'], 'panel image changed')
    for ext in ('ma', 'mb'):
        opened = data['reopened'][ext]
        require(opened['groups'] == created, ext + '/group comparison')
        require(not opened['viewport']['on'] and not opened['viewport']['members'], ext + '/reopened panel')
        require(all(opened['menu'].count(key) == 1 for key in created), ext + '/menu')
        require(digest(root / ('patch.' + ext)) == opened['sha256'], ext + '/file changed')
    launcher = root / 'launcher.json'
    exit_record = read(launcher) if launcher.is_file() else {}
    return dict(menuObservations='PASS', signals=len(actions), screenshots=len(captures),
                bookmarks=len(created), formats=['ma', 'mb'],
                launcher='ERROR' if 'error' in exit_record else 'see launcher.json')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    print(json.dumps(verify(parser.parse_args().directory)))
