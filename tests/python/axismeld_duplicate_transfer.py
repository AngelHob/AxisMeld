# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Use a trusted axismeld_instance_roundtrip result. Run each stage in a clean background process.

After -- pass the fixtures directory, original result directory and one of prepare,
patch, create, verify-patch, verify-create. Each stage must have its own isolated
AXISMELD_TEST_ROOT directly under the same experiment directory.
"""

import json
from math import dist
import os
from pathlib import Path
import sys
from unittest.mock import patch

import bpy
from axismeld import quick_sets as quick
from axismeld.exchange import direct, native_scene
from bl_ui import space_axismeld_layout as layout


fixtures, root, action = sys.argv[sys.argv.index('--') + 1:]
sys.path.insert(0, str(Path(fixtures).resolve(strict=True)))
import axismeld_instance_roundtrip as fixture
from axismeld_instance_patch import inputs

C = bpy.context
work = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
experiment = work.parent
root = Path(root).resolve(strict=True)
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(work)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(work)
assert action in ('prepare', 'patch', 'create', 'verify-patch', 'verify-create')
proof = fixture.read(root / 'result.json')
ext = proof['format']
assert proof['passed'] and ext in ('ma', 'mb', 'max')
source = root / ('source.' + ext)
validated = inputs(root.parent, ext)
assert validated['source'] == source
blend = validated['blend']
original_blend = fixture.digest(blend)
saved = experiment / 'prepare/copies.blend'
assert proof['files'][source.name] == fixture.digest(source)
C.preferences.use_preferences_save = False
INDEPENDENT = 'PanelExtra'
LINKED = 'PanelLinked'


def pick(*objects):
    C.view_layer.update()
    for obj in C.view_layer.objects:
        obj.select_set(obj in objects)
    C.view_layer.objects.active = objects[0]
    C.view_layer.update()
    assert set(C.selected_objects) == set(objects)


def inspect(receipts, *, imported=False):
    objects = C.scene.objects
    assert len(objects) == 8
    first = objects[fixture.REVIEW]
    assert first.data == objects[fixture.B].data == objects[LINKED].data
    assert len({first.data, objects[INDEPENDENT].data, objects[fixture.COPY].data}) == 3
    (token, label, _), = quick.rows(C.scene)
    assert label == fixture.GROUP
    names = sorted(o.name for o in quick.members(C.scene, token))
    assert names == sorted((fixture.REVIEW, fixture.COPY, INDEPENDENT)), names
    C.view_layer.update()
    rows = {}
    for obj in objects:
        tag = direct.source_tag(obj.get(direct.TAG))
        if imported:
            assert tag and Path(tag['source']) == receipts and tag['sha'] == fixture.digest(receipts)
        elif obj.name in {LINKED, INDEPENDENT}:
            assert direct.TAG not in obj
        else:
            assert tag == receipts['tags'][fixture.A if obj == first else obj.name]
        if obj.type != 'MESH':
            continue
        key = fixture.A if obj.name in {INDEPENDENT, LINKED, fixture.REVIEW} else obj.name
        parent, origin, local = fixture.PLACEMENT[key]
        assert obj.parent == objects[parent] and obj.parent.parent is None
        z = 1 if obj.name == LINKED else 2 if obj.name == INDEPENDENT else 0
        xyz = (local[0], local[1], local[2] + z)
        assert dist(obj.matrix_local.translation, xyz) < 1e-5
        assert dist(obj.matrix_world.translation, [a + b for a, b in zip(origin, xyz)]) < 1e-5
        rows[obj.name] = fixture.geometry(obj.data)
    return dict(group=names, panels=rows)


def prepare():
    assert bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False) == {'FINISHED'}
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.workspace['axismeld_maya_layout'] = 1
    assert layout.is_maya_panel(C)
    before = fixture.inspect(C, quick, direct, source=source)
    fixture.write(work / 'source-state.json', before)
    first = C.scene.objects[fixture.A]
    for linked, name, lift in ((True, LINKED, 1), (False, INDEPENDENT, 2)):
        pick(first)
        assert bpy.ops.object.duplicate('EXEC_DEFAULT', True, linked=linked) == {'FINISHED'}
        obj, = C.selected_objects
        assert obj != first and (obj.data == first.data) == linked
        obj.name = name
        obj.location.z += lift
    first.name = fixture.REVIEW
    state = inspect(before)
    forbidden = work / ('rejected.' + ext)
    blocked = []
    with patch.object(direct, 'write', side_effect=AssertionError('Unexpected write')) as writer:
        for names in ((INDEPENDENT,), (LINKED,), (fixture.REVIEW, LINKED), ()):
            pick(*(C.scene.objects[n] for n in (names or [fixture.REVIEW])))
            try:
                native_scene.save(C, forbidden, selected=bool(names), patch=True)
            except ValueError as exc:
                assert '回写' in str(exc)
                blocked.append([names, str(exc)])
            else:
                raise AssertionError(names)
        writer.assert_not_called()
    assert not forbidden.exists()
    assert not saved.exists()
    assert bpy.ops.wm.save_as_mainfile(filepath=str(saved), check_existing=False) == {'FINISHED'}
    return dict(blend=fixture.digest(saved), original=original_blend, blocked=blocked, state=state,
                binding=fixture.digest(work / 'source-state.json'))


def transfer():
    seed = fixture.read(saved.parent / 'state.json')
    assert seed['passed'] and seed['blend'] == fixture.digest(saved)
    mode = action.removeprefix('verify-')
    verify = mode != action
    target = experiment / mode / ('result.' + ext)
    original = direct._job
    wire = work / 'wire.json'
    report = work / 'host.json'

    def record(operation, src, dst, folder, payload):
        assert operation == ('READ' if verify else mode.upper()) and not wire.exists()
        if not verify:
            wire.write_bytes(payload.read_bytes())
        info = original(operation, src, dst, folder, payload)
        if verify:
            wire.write_bytes(payload.read_bytes())
        fixture.write(report, info)
        return info

    with patch.object(direct, '_job', record):
        if verify:
            stamp = fixture.read(target.parent / 'state.json')
            assert stamp['passed'] and stamp['output'] == fixture.digest(target)
            assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
            info = native_scene.load(C, target)
            if mode == 'patch':
                state = fixture.inspect(C, quick, direct, source=target, renamed=True)
            else:
                state = inspect(target, imported=True)
        else:
            assert bpy.ops.wm.open_mainfile(filepath=str(saved), load_ui=False, use_scripts=False) == {'FINISHED'}
            binding = saved.parent / 'source-state.json'
            assert seed['binding'] == fixture.digest(binding) and seed['original'] == original_blend
            state = inspect(fixture.read(binding))
            assert state == seed['state']
            pick(C.scene.objects[fixture.REVIEW])
            assert not target.exists()
            info = native_scene.save(C, target, selected=mode == 'patch', patch=mode == 'patch')
    data = fixture.read(wire)
    if not verify and mode == 'patch':
        fixture.check_wire(data, 'PATCH', fixture.REVIEW)
        assert info['patched'] == 1 and not info['quick_sets']
        assert any('SOURCE_SET_RETAINED' in w for w in data['warnings'])
    elif mode == 'create':
        names = {row['id']: row['name'] for row in data['nodes']}
        assert len(names) == 8
        group, = data['quickSets']
        assert sorted(names[m['id']] for m in group['members']) == state['group']
        shared, = data['meshInstances']
        assert sorted(names[i] for i in shared) == sorted((fixture.REVIEW, LINKED, fixture.B))
    assert fixture.read(report)['ok'] and target.stat().st_size > 0
    return dict(blend=seed['blend'], state=state, output=fixture.digest(target),
                wire=fixture.digest(wire), report=fixture.digest(report), info=info)


if action == 'prepare':
    with patch.object(direct, '_job', side_effect=AssertionError('Unexpected DCC process')):
        result = prepare()
else:
    result = transfer()
assert fixture.digest(source) == proof['files'][source.name]
assert fixture.digest(blend) == original_blend
result.update(stage=action, format=ext, source=fixture.digest(source), passed=True)
fixture.write(work / 'state.json', result)
print('DUPLICATE_TRANSFER_OK', ext, action)
