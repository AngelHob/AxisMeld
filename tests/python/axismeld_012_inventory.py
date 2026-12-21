# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Validate only the 0.1.1 to 0.1.2 change in check_interface_inventory.py's report."""

import argparse
import json
from pathlib import Path


def _commands(entry):
    if entry['command']:
        yield entry['command']
    for child in entry.get('children', ()):
        yield from _commands(child)


def expected():
    snapshot = Path(__file__).with_name('axismeld_hotbox_retired_sculpt.json')
    rows = json.loads(snapshot.read_bytes())['rows']
    commands = {name for row in rows for name in _commands(row['entry'])}
    branch = next(row['entry'] for row in rows if row['parent'] == 'modeling.mesh_tools')
    # The captured menu used 'amplify' for the detail-filter command.
    owners = {}
    for child in branch['children']:
        if child['command']:
            stem = child['command'].removeprefix('sculpt.')
            name = 'amplify' if stem == 'detail_filter' else stem
            owners[f"{branch['id']}.{name}_tool"] = child['command']
    if len(commands) != 46 or len(owners) != 22:
        raise ValueError('Incomplete 0.1.1 Sculpt snapshot')
    menu_ids = set(owners) | {
        branch['id'], branch['id'] + '.shape_authoring',
        'maya.common.windows.workspaces.sculpting', 'maya.common.windows.workspaces.pose_sculpting',
    }
    return {
        'commands': commands, 'hotbox_commands': commands, 'menu_ids': menu_ids,
        'shelf': {'#' + key for key in owners} | {
            f'#axismeld.option:{key}:command:{command}.options' for key, command in owners.items()},
        'menu_entries': {f'{key}={command}' for key, command in owners.items()},
        'menu_actions': set(), 'panels': set(), 'tools': set(), 'shortcuts': set(),
    }


def check(report):
    changes = expected()
    if report.keys() != changes.keys():
        raise ValueError(f'Unexpected inventory categories: {report.keys() ^ changes.keys()}')
    for key, retired in changes.items():
        row = report[key]
        if (row['added'] or sorted(row['missing']) != sorted(retired)
                or row['previous'] - row['current'] != len(retired)):
            delta = sorted(set(row['missing']) ^ retired)
            raise ValueError(f'{key}: unexpected removals or retentions {delta}, '
                             f'additions {row["added"]}, totals {row["previous"]} -> {row["current"]}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inventory', type=Path)
    check(json.loads(parser.parse_args().inventory.read_bytes()))
    print('AXISMELD_012_INVENTORY_OK')
