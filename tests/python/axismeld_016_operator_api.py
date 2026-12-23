# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check live RNA and exact script/keymap aliases in a disposable Blender process."""
from pathlib import Path
import json
import os
import re
import sys

import bpy


def names():
    repo = Path(__file__).resolve().parents[2]
    headers = repo / 'source/blender/windowmanager/intern/wm_axismeld_legacy_ops.hh'
    pairs = re.findall(r'^    \{"(AXISMELD_OT_\w+)", "([A-Z0-9_]+_OT_axismeld_\w+)"\},$',
                       headers.read_text('utf8'), re.M)
    assert len(pairs) == 733 and pairs == sorted(pairs)
    assert len(set(a for a, b in pairs)) == len(set(b for a, b in pairs)) == len(pairs)
    assert all(len(s) < 64 for pair in pairs for s in pair)
    return pairs


def script(identifier):
    module, name = identifier.split('_OT_', 1)
    return module.lower() + '.' + name


def operator(identifier):
    module, name = script(identifier).split('.')
    return getattr(getattr(bpy.ops, module), name)


def inventory(pairs, baseline):
    registered = {m.upper() + '_OT_' + n for m in dir(bpy.ops)
                  for n in dir(getattr(bpy.ops, m)) if n.startswith('axismeld_') or m == 'axismeld'}
    if not baseline:
        assert not set(a for a, _ in pairs).intersection(registered)
    result = {}
    missing = []
    for a, b in pairs:
        key = a if baseline else b
        if key not in registered:
            missing.append(key)
            continue
        rna = operator(key).get_rna_type()
        assert rna.identifier == key, (key, rna.identifier)
        if not baseline:
            assert operator(a).get_rna_type().as_pointer() == rna.as_pointer(), a
        result[a] = [(p.identifier, p.type, p.is_required, p.is_readonly)
                     for p in rna.properties if p.identifier != 'rna_type']
    print('REGISTRY', len(registered), 'LISTED', len(result), 'ABSENT', missing, flush=True)
    assert not missing, missing
    return result


def verify_input(pairs):
    # Exercise all old Python IDs without running any data-changing operators.
    wm = bpy.context.window_manager
    km = wm.keyconfigs.addon.keymaps.new(name='AxisMeld legacy compatibility test')
    try:
        for a, b in pairs:
            entry = km.keymap_items.new(script(a), 'F11', 'PRESS')
            assert entry.idname == script(b), (a, entry.idname)
            assert entry.properties.bl_rna.identifier == b, (a, entry.properties.bl_rna.identifier)
            km.keymap_items.remove(entry)
        for identifier in ('AXISMELD_OT_unlisted_016', 'AXISMELD_OT_unlisted', 'AXISMELD_OT_zz_test'):
            try:
                operator(identifier).get_rna_type()
            except KeyError:
                continue
            raise AssertionError(identifier)
        assert bpy.ops.mesh.primitive_cube_add.get_rna_type().identifier == 'MESH_OT_primitive_cube_add'
    finally:
        wm.keyconfigs.addon.keymaps.remove(km)


def main():
    assert bpy.app.factory_startup and not bpy.data.filepath and not bpy.app.online_access and __debug__
    baseline = '--baseline' in sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else False
    pairs = names()
    signatures = inventory(pairs, baseline)
    if not baseline:
        verify_input(pairs)
    if directory := os.getenv('AXISMELD_TEST_ARTIFACTS'):
        folder = Path(directory).resolve(strict=True)
        assert folder.is_relative_to(Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True))
        with (folder / 'signatures.json').open('x', encoding='utf8') as dest:
            json.dump(signatures, dest, sort_keys=True)
    print('OPERATOR_MIGRATION_PASS', len(signatures), 'baseline' if baseline else 'candidate')


if __name__ == '__main__':
    main()
