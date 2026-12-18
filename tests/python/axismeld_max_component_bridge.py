# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Use only synthetic Max files created by axismeld_max_subobject_probe.py."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

import bmesh
import bpy
from axismeld import component_sets, quick_sets
from axismeld.exchange import direct, native_scene


ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
C = bpy.context


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def read(path):
    return json.loads(path.read_text('utf8'))


def save(path, data):
    with path.open('x', encoding='utf8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)


def evidence(base):
    source = base / 'seed/probe.max'
    check = read(base / 'result.json')
    seed = check['seed']
    assert check['passed'] and check['reopen'] == seed and seed['version'][0] == 28000
    assert source.resolve() == source and source.is_file() and sha(source) == seed['sha256']
    handles = list(map(str, seed['handles']))
    assert len(set(handles)) == len(handles) == 2
    expected = {}
    for item in seed['observed']['owners']:
        key = str(item['handle'])
        v, e, f = (item['sets'][stem] for stem in ('Vert', 'Edge', 'Face'))
        assert {g['name'] for g in (v, e, f)} == {'ProbeSet'}
        expected[key] = dict(POINT=[i - 1 for i in v['ids']],
                             EDGE=sorted(sorted(i - 1 for i in pair) for pair in e['geometry']),
                             FACE=[i - 1 for i in f['ids']])
    assert set(expected) == set(handles)
    assert seed['observed']['objects'] == ['ProbeSet', [int(handles[1])]]
    return source, seed['sha256'], handles, expected


def inspect(handles, expected):
    inventory = list(C.scene.objects)
    owners = {native_scene._binding(obj)['id']: obj for obj in inventory}
    assert len(inventory) == 2 and set(owners) == set(handles)
    assert len({obj.data for obj in inventory}) == 2
    (token, label, _), = quick_sets.rows(C.scene)
    assert label == 'ProbeSet' and quick_sets.members(C.scene, token) == (owners[handles[1]],)
    for obj in inventory:
        assert len(obj.data.vertices) == 7 and [len(f.vertices) for f in obj.data.polygons] == [4, 4, 3]
        obj.select_set(True)
    C.view_layer.objects.active = inventory[0]
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    try:
        rows = component_sets.rows(C)
        assert len({t for t, _, _ in rows}) == len({s for _, s, _ in rows}) == len(rows) == 6, rows
        results = {}
        for token, label, domain in rows:
            (obj, parts), = component_sets.members(C, token).items()
            key = next(uid for uid, candidate in owners.items() if obj == candidate)
            assert set(parts) == {domain} and label == f'[{domain}] {obj.name} · ProbeSet'
            assert component_sets.recall(C, token) == 0
            picked = []
            for other in inventory:
                bm = bmesh.from_edit_mesh(other.data)
                pool = {'POINT': bm.verts, 'EDGE': bm.edges, 'FACE': bm.faces}[domain]
                hits = [item for item in pool if item.select]
                if obj != other:
                    assert not hits, (other.name, domain)
                    continue
                if domain == 'EDGE':
                    picked = sorted(sorted(v.index for v in edge.verts) for edge in hits)
                else:
                    picked = sorted(item.index for item in hits)
            assert picked == expected[key][domain], (key, domain, picked)
            results.setdefault(key, {})[domain] = picked
        assert results == expected
    finally:
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    return owners, sorted(rows)


def run(seed, reopen):
    assert __debug__ and bpy.app.background and bpy.app.factory_startup and not bpy.app.online_access
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert not C.preferences.filepaths.use_scripts_auto_execute and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
    assert Path(direct.__file__).resolve().is_relative_to(Path(bpy.app.binary_path).resolve().parent)
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    C.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    source, checksum, handles, expected = evidence(seed)
    batch = reopen or ROOT
    copy, blend = batch / 'native.max', batch / 'local.blend'
    if not reopen:
        assert not copy.exists() and not blend.exists()
        shutil.copyfile(source, copy)
        assert sha(copy) == checksum
        summary = native_scene.load(C, copy)
        save(ROOT / 'import.json', summary)
        print('MAX IMPORT', summary, flush=True)
        assert summary['quick_sets'] == 1 and summary['objects'] == 2 and summary.get('max_component_sets') == 6
        owners, rows = inspect(handles, expected)
        assert bpy.ops.wm.save_as_mainfile(filepath=str(blend), check_existing=False) == {'FINISHED'}
        save(ROOT / 'source.json', dict(rows=rows, blend=sha(blend), source=checksum, members=expected))
    else:
        old = read(batch / 'source.json')
        assert batch != ROOT and old['blend'] == sha(blend) and old['source'] == sha(copy) == checksum
        assert bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False) == {'FINISHED'}
        owners, rows = inspect(handles, expected)
        assert [list(r) for r in rows] == old['rows'] and expected == old['members']
        owners[handles[0]].location.y += .5
        C.view_layer.update()
        target = ROOT / 'changed.max'
        assert not target.exists()
        info = native_scene.save(C, target, False, True)
        save(ROOT / 'patch.json', info)
        print('MAX PATCH', info, flush=True)
        assert info['patched'] == 1 and target.stat().st_size > 0 and sha(target) != checksum
        assert old['blend'] == sha(blend)
        save(ROOT / 'updated.json', dict(source=checksum, changed=sha(target), deltaY=.5))
    assert checksum == sha(source) == sha(copy)
    print('MAX_COMPONENT_BRIDGE_OK', 'reopen' if reopen else 'import', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=Path, required=True)
    parser.add_argument('--reopen', type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    run(args.seed.resolve(strict=True), args.reopen.resolve(strict=True) if args.reopen else None)
