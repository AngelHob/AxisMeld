# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise component memberships under OBJECT_OT_duplicate, without keyboard events or Autodesk.

--observe records the old behavior without certifying it. The default checks
the intended policy. Both modes keep partial evidence and reopen each file.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--observe', action='store_true')
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment
    root = args.output.resolve()
    root.mkdir(parents=True)
    cmd = [str(args.blender.resolve(strict=True)), '--background', '--factory-startup', '--offline-mode',
           '--disable-autoexec', '--threads', '1', '--python-exit-code', '1', '--python', str(Path(__file__).resolve()),
           '--', 'observe' if args.observe else 'verify']
    log = root / 'events.log'
    with log.open('xb') as stream:
        proc = subprocess.run(cmd, env=isolated_environment(root), cwd=root, stdout=stream,
                              stderr=subprocess.STDOUT, timeout=120)
    data = log.read_bytes()
    sys.stdout.buffer.write(data[-2400:])
    marker = b'COMPONENT_DUPLICATE_OBSERVED' if args.observe else b'COMPONENT_DUPLICATE_VERIFIED'
    if proc.returncode or marker not in data or b'Traceback' in data:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from axismeld import component_sets as groups
from axismeld.exchange import direct, native_scene
from bl_ui import space_axismeld_layout as layout

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert sys.argv[-1] in ('observe', 'verify')
OBSERVE = sys.argv[-1] == 'observe'
SOURCE = ROOT / 'fixture.ma'
SOURCE.write_bytes(b'//Maya ASCII 2026 scene\n// Simulated READ, never passed to a host.\n')
SHA = direct.digest(SOURCE)
cases = []
failures = []


def demand(test, note):
    if not test:
        failures.append((cases[-1]['case'], note))


def pick(*objects):
    C.view_layer.update()
    for obj in C.view_layer.objects:
        obj.select_set(obj in objects)
    C.view_layer.objects.active = objects[0]
    C.view_layer.update()
    assert set(C.selected_objects) == set(objects)


def seed():
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    C.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.workspace['axismeld_maya_layout'] = 1
    assert layout.is_maya_panel(C)

    def group(name, rows):
        return dict(id=hashlib.sha256(name.encode()).hexdigest()[:32], name=name, sourceName=name,
                    sourceHash=direct.fingerprint(rows), members=rows)

    def node(key):
        return dict(id=key, name=key, type='MESH', parent=None, matrix=[float(i % 5 == 0) for i in range(16)],
                    mesh=dict(vertices=[[0, 0, 0], [1, 0, 0], [0, 1, 0], [2, 0, 0], [3, 0, 0], [2, 1, 0]],
                              faces=[[0, 1, 2], [3, 4, 5]]))

    solo = [dict(id='First', domain='POINT', items=[2])]
    combined = [dict(id='First', domain='EDGE', items=[[0, 1]]),
                dict(id='First', domain='FACE', items=[1]), *solo,
                dict(id='Second', domain='POINT', items=[4])]
    data = dict(version=1, nodes=[node('First'), node('Second')], fps=24, start=1, end=10, materials={},
                quickSetsVersion=1, quickSets=[group('Solo', solo), group('Pair', combined)])
    direct.validate(data)
    with patch.object(direct, 'read', return_value=(SOURCE, SHA, data)):
        info = native_scene.load(C, SOURCE)
    assert info['quick_sets'] == 2, info


def layers(obj):
    result = {}
    for attr in obj.data.attributes:
        if attr.name.startswith('.axm_') and attr.data_type in {'INT', 'FLOAT_VECTOR'}:
            key = 'value' if attr.data_type == 'INT' else 'vector'
            data = [v.value if key == 'value' else tuple(v.vector) for v in attr.data]
            result[attr.name] = data
    return result


def expected(name, owners):
    result = {}
    for obj in owners:
        if obj.name == 'Second':
            if name == 'Pair':
                result[obj.name] = dict(POINT=[4])
        else:
            result[obj.name] = dict(POINT=[2])
            if name == 'Pair':
                result[obj.name].update(EDGE=[[0, 1]], FACE=[1])
    return result


def resolve(token):
    import bmesh
    result = {}
    members = groups.members(C, token)
    assert groups.recall(C, token) == 0
    for obj, selected in members.items():
        bm = bmesh.from_edit_mesh(obj.data)
        data = result[obj.name] = {}
        for domain, indices in selected.items():
            elements = dict(POINT=bm.verts, EDGE=bm.edges, FACE=bm.faces)[domain]
            elements.ensure_lookup_table()
            assert all(elements[i].select for i in indices), (obj.name, domain)
            data[domain] = (sorted(sorted(v.index for v in elements[i].verts) for i in indices)
                            if domain == 'EDGE' else sorted(indices))
    return result


def inspect_edit(*owners):
    pick(*owners)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    try:
        assert set(C.objects_in_mode) == set(owners)
        result = {}
        for token, name, _domain in groups.rows(C):
            rows = result.setdefault(name, [])
            try:
                rows.append(resolve(token))
            except ValueError as exc:
                rows.append(str(exc))
        return result
    finally:
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}


def transfer(*objects, patch_mode):
    pick(*objects)
    with patch.object(direct, 'write', return_value={}) as writer:
        try:
            native_scene.save(C, ROOT / 'never-written.ma', selected=True, patch=patch_mode)
        except ValueError as exc:
            writer.assert_not_called()
            return dict(blocked=str(exc))
        writer.assert_called_once()
        data = writer.call_args.args[1]
        names = {node['id']: node['name'] for node in data['nodes']}
        exported = {group['name']: [dict(row, id=names.get(row['id'], row['id'])) for row in group['members']]
                    for group in data.get('quickSets', [])}
        return dict(groups=exported, warnings=data.get('warnings', []))


def sample(stage, linked, baseline):
    first, second, copy = (C.scene.objects[name] for name in ('First', 'Second', 'Clone'))
    assert (first.data == copy.data) == linked
    assert layers(first) == layers(copy) == baseline
    snapshot = cases[-1][stage] = {}
    for obj in (first, second, copy):
        snapshot.setdefault('owners', {})[obj.name] = [dict(name=name, token=token, slot=slot, size=size, origin=record.get('origin'))
                              for token, name, slot, size, record in groups._read(obj)]
    for owners in [(first, second), (copy, second), (copy,)] + ([] if linked else [(first, second, copy)]):
        scope = '+'.join(o.name for o in owners)
        result = snapshot[scope] = inspect_edit(*owners)
        for name in ('Solo', 'Pair'):
            demand(result.get(name) == [expected(name, owners)], (stage, scope, name))
    assert layers(first) == layers(copy) == baseline
    # An export with every owner can expand a component instance, but a
    # partial PATCH must never rewrite a native group from a subset.
    fresh = snapshot['new'] = transfer(first, second, copy, patch_mode=False)
    original = snapshot['patch'] = transfer(first, second, patch_mode=True)
    demand('blocked' not in original and not original['groups'], (stage, 'original patch'))
    for name in ('Solo', 'Pair'):
        rows = fresh.get('groups', {}).get(name, [])
        wanted = expected(name, (first, second, copy))
        want = [dict(id=obj, domain=d, items=items) for obj, domains in wanted.items()
                for d, items in domains.items()]
        demand(sorted(rows, key=lambda x: (x['id'], x['domain'])) ==
               sorted(want, key=lambda x: (x['id'], x['domain'])), (stage, 'new', name))
    print(stage, snapshot, flush=True)


def case(linked):
    seed()
    first, second = (C.scene.objects[key] for key in ('First', 'Second'))
    before = inspect_edit(first, second)
    assert before == {name: [expected(name, (first, second))] for name in ('Solo', 'Pair')}, before
    baseline = layers(first)
    assert baseline
    pick(first)
    cases.append(dict(case='linked' if linked else 'duplicate', before=before))
    assert bpy.ops.object.duplicate('EXEC_DEFAULT', True, linked=linked) == {'FINISHED'}
    copy = C.view_layer.objects.active
    assert copy not in (first, second)
    copy.name = 'Clone'
    sample('after', linked, baseline)
    path = ROOT / (cases[-1]['case'] + '.blend')
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    assert bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False, load_ui=False) == {'FINISHED'}
    sample('reopen', linked, baseline)
    assert direct.digest(SOURCE) == SHA


with patch.object(direct, '_job', side_effect=AssertionError('Unexpected host job')) as blocked:
    for linked in (False, True):
        case(linked)
        result = dict(observation=OBSERVE, passed=not OBSERVE and len(cases) == 2 and not failures,
                      cases=cases, failures=failures)
        (ROOT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    blocked.assert_not_called()
assert OBSERVE or not failures, failures
print('COMPONENT_DUPLICATE_OBSERVED' if OBSERVE else 'COMPONENT_DUPLICATE_VERIFIED', flush=True)
