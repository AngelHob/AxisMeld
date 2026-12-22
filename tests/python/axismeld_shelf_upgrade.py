# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run in two offline factory processes with the same isolated AXISMELD_TEST_ROOT.

First pass -- --write to the previous version, then -- --read to the candidate.
No operators are executed and no user profiles are changed.
"""
import json
import os
from pathlib import Path
import sys

import bpy
from axismeld import shelf_config as config
from bl_ui import space_axismeld_shelf as shelf

root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and bpy.app.factory_startup and bpy.app.background and not bpy.app.online_access
assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(root)
path = root / 'previous-shelves.json'
index = root / 'previous-keys.json'
transition, = sys.argv[sys.argv.index('--') + 1:]
if transition == '--write':
    assert not path.exists() and not index.exists()
    original = dict(shelf._DEFAULTS)
    keys = sorted(shelf._ALLOWED)
    for first in range(0, len(keys), config.MAX_ITEMS):
        original['Compatibility ' + str(first)] = keys[first:first + config.MAX_ITEMS]
    config.save(path, original, shelf._DEFAULTS, shelf._ALLOWED, expected=None)
    index.write_text(json.dumps({'keys': keys, 'panel': shelf._PANEL_KEYS}), encoding='utf8')
    print('SHELF_UPGRADE_WRITTEN', len(keys), len(shelf._PANEL_KEYS))
else:
    assert transition == '--read'
    previous = json.loads(index.read_text(encoding='utf8'))
    keys = previous['keys']
    raw = path.read_bytes()
    original = json.loads(raw)['shelves']
    pages, _ = config.load_snapshot(path, shelf._DEFAULTS, shelf._ALLOWED)
    assert list(pages.items()) == list(original.items())
    for command, key in previous['panel'].items():
        assert shelf._PANEL_KEYS[command] == key and shelf._COMMANDS[key]['command'] == command
        projection = '#application.command.' + command
        assert not (shelf._bindable(key) and shelf._bindable(projection)), command
    duplicate = root / 'round-trip.json'
    config.save(duplicate, pages, shelf._DEFAULTS, shelf._ALLOWED, expected=None)
    assert path.read_bytes() == raw
    assert list(config.load(duplicate, shelf._DEFAULTS, shelf._ALLOWED).items()) == list(original.items())
    assert set(keys) <= shelf._ALLOWED and '#axismeld.pane_shelf.unknown' not in shelf._ALLOWED
    print('AXISMELD_SHELF_UPGRADE_PASS', len(keys), len(previous['panel']))
