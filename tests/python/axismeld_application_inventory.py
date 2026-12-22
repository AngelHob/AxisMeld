# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline Blender inventory. Inspect menu coverage without executing user commands."""
import csv
import os
from pathlib import Path

import bpy
from axismeld import application_actions, application_subjects, application_fx, application_menu, cad_commands
from bl_ui import space_axismeld_menubar as bar
from bl_ui import space_axismeld_application as app

assert __debug__ and not bpy.app.online_access
dest = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
roots = set().union(*bar._APPLICATION_SETS.values())
nodes = {}


def collect(owner, node, path):
    current = (*path, node.get('label', ''))
    key = node.get('command') or node.get('native_key') or node.get('action_key') or node.get('topic')
    if key:
        nodes.setdefault((node['kind'], key), []).append((owner, ' / '.join(current)))
    for child in node.get('children', ()):
        collect(owner, child, current)
    if node.get('options'):
        collect(owner, node['options'], current)


for root in sorted(roots):
    collect(root, bar._NODES[root], ())
for provider in (application_actions, application_fx, application_subjects):
    for owner, _, _, rows in provider.contributions():
        for kind, key, _ in rows:
            assert any(obj[0] == owner for obj in nodes[kind, key]), (kind, key, owner)
assert {key for kind, key in nodes if kind == 'cad'} == set(cad_commands.ITEMS)
native = app.directory()
public = {}
for name in bpy.ops._ui_idnames():
    module, _, identifier = name.partition('_OT_')
    key = module.lower() + '.' + identifier
    topic = application_menu.topic_for(key)
    if topic:
        public[key] = topic
        assert key in native[topic] and ('application_native', topic) in nodes, (key, topic)
assert len(public) > 1500
with (dest / 'application-menu-inventory.csv').open('w', encoding='utf-8-sig', newline='') as stream:
    writer = csv.writer(stream)
    writer.writerow(('Kind', 'ID', 'Menu', 'Path'))
    for (kind, key), paths in sorted(nodes.items()):
        for owner, path in paths:
            writer.writerow((kind, key, owner, path))
    for name in native:
        entries = app._entries(name)
        assert set(native[name]) == {key for _, key in entries}
        for label, key in entries:
            owner, path = nodes['application_native', name][0]
            writer.writerow(('blender', key, owner, path + ' / ' + label))
print('APP_INVENTORY', len(roots), len(nodes), len(public), len(native), 'NO_PROVIDER',
      sorted(set(application_menu.TOPICS) - native.keys()))
print('AXISMELD_APPLICATION_INVENTORY_PASS')
