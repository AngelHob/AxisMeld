# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise actual OBJECT_OT_duplicate, without keyboard events or Autodesk.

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
    marker = b'DUPLICATE_OBSERVED' if args.observe else b'DUPLICATE_VERIFIED'
    if proc.returncode or marker not in data or b'Traceback' in data:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from axismeld import quick_sets as quick, view_isolation as isolation, set_origins as origins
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


def seed(maya):
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    C.preferences.use_preferences_save = False
    if maya:
        assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
        C.workspace['axismeld_maya_layout'] = 1
    elif 'axismeld_maya_layout' in C.workspace:
        del C.workspace['axismeld_maya_layout']
    assert layout.is_maya_panel(C) == maya
    rows = [dict(id='a', domain='OBJECT', items=[])]

    def group(name):
        return dict(id=hashlib.sha256(name.encode()).hexdigest()[:32], name=name, sourceName=name,
                    sourceHash=direct.fingerprint(rows), members=rows)

    node = dict(id='a', name='Original', type='MESH', parent=None, matrix=[float(i % 5 == 0) for i in range(16)],
                mesh=dict(vertices=[[0, 0, 0], [1, 0, 0], [0, 1, 0]], faces=[[0, 1, 2]]))
    data = dict(version=1, nodes=[node], fps=24, start=1, end=10, materials={},
                quickSetsVersion=1, quickSets=[group('Selection')],
                isolateSetsVersion=1, isolateSets=[group('Bookmark')])
    direct.validate(data)
    with patch.object(direct, 'read', return_value=(SOURCE, SHA, data)):
        info = native_scene.load(C, SOURCE)
    assert info['quick_sets'] == info['isolate_sets'] == 1
    original = C.scene.objects['Original']
    assert direct.is_source_tag(original[direct.TAG])
    assert getattr(original, origins.MANIFEST).startswith(origins.MANIFEST_PREFIX)
    original['artist'] = 'retain'
    original.data['artist_mesh'] = 42
    child = bpy.data.objects.new('Helper', None)
    original.users_collection[0].objects.link(child)
    child.parent = original
    child[direct.TAG] = 'artist-owned'
    child[origins.MANIFEST] = 'artist-manifest'
    pick(original, child)
    return original, child


def members():
    (token, name, slots), = quick.rows(C.scene)
    (tag, label, count), = isolation.bookmarks(C.scene)
    assert name == 'Selection' and label == 'Bookmark'
    try:
        selected = [o.name for o in quick.members(C.scene, token)]
    except ValueError as exc:
        selected = str(exc)
    return dict(quick=selected, slots=slots, bookmark=sorted(
        o.name for o in C.scene.objects if tag in getattr(o, isolation.TAGS).split()), initial=count)


def reaches_writer(obj):
    # Exercise the full front-end gate. The synthetic source is never sent to a host.
    pick(obj)
    with patch.object(direct, 'write', return_value={}) as writer:
        try:
            native_scene.save(C, ROOT / 'forbidden.ma', selected=True, patch=True)
        except ValueError as exc:
            writer.assert_not_called()
            return str(exc)
        writer.assert_called_once()
        return 'accepted'


def sample(stage, linked, inherit, receipt, manifest):
    obj, copy, child, new = (C.scene.objects[n] for n in ('Original', 'Copy', 'Helper', 'ChildCopy'))
    assert (copy.data == obj.data) == linked
    assert obj.parent is None and copy.parent is None and child.parent == obj and new.parent == copy
    assert set(obj.users_collection) == set(copy.users_collection)
    assert set(child.users_collection) == set(new.users_collection)
    assert child[direct.TAG] == new[direct.TAG] == 'artist-owned'
    assert child[origins.MANIFEST] == new[origins.MANIFEST] == 'artist-manifest'
    assert obj[direct.TAG] == receipt and getattr(obj, origins.MANIFEST) == manifest
    assert obj['artist'] == copy['artist'] == 'retain'
    assert obj.data['artist_mesh'] == copy.data['artist_mesh'] == 42
    row = members()
    row.update(sourceTag=direct.TAG in copy, sourceManifest=bool(getattr(copy, origins.MANIFEST)),
               shared=copy.data == obj.data, originalWrite=reaches_writer(obj), copyWrite=reaches_writer(copy))
    cases[-1][stage] = row
    expected = ['Original', 'Copy'] if inherit else ['Original']
    demand(row['quick'] == expected, stage + ' ordered slots')
    demand(row['bookmark'] == sorted(expected), stage + ' bookmark')
    demand(not row['sourceTag'] and not row['sourceManifest'], stage + ' source identity')
    demand(row['originalWrite'] == 'accepted' and row['copyWrite'] != 'accepted', stage + ' patch gate')
    print(cases[-1]['case'], stage, row, flush=True)


def case(maya, linked):
    label = ('maya' if maya else 'blender') + ('-linked' if linked else '-copy')
    obj, child = seed(maya)
    receipt, manifest = obj[direct.TAG], getattr(obj, origins.MANIFEST)
    before = members()
    assert before['quick'] == before['bookmark'] == ['Original']
    cases.append(dict(case=label, before=before))
    assert bpy.ops.object.duplicate('EXEC_DEFAULT', True, linked=linked) == {'FINISHED'}
    copy = C.view_layer.objects.active
    new, = [o for o in C.selected_objects if o != copy]
    assert copy not in (obj, child) and new not in (obj, child)
    copy.name, new.name = 'Copy', 'ChildCopy'
    inherit = not (maya and linked)
    sample('duplicate', linked, inherit, receipt, manifest)
    path = ROOT / (label + '.blend')
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    assert bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False, load_ui=False) == {'FINISHED'}
    sample('reopen', linked, inherit, receipt, manifest)
    copy = C.scene.objects['Copy']
    if not inherit and cases[-1]['reopen']['quick'] == ['Original']:
        token = quick.rows(C.scene)[0][0]
        quick.edit(bpy.data, C.scene, 'ADD', token=token, members=[copy])
        assert members()['quick'] == ['Original', 'Copy']
        cases[-1]['explicitAdd'] = True
    bpy.data.objects.remove(C.scene.objects['Original'], do_unlink=True)
    copy.name = 'Original'
    verdict = reaches_writer(copy)
    cases[-1]['sameNameAfterDelete'] = verdict
    demand(verdict != 'accepted', 'identity takeover after deletion')
    assert direct.digest(SOURCE) == SHA


with patch.object(direct, '_job', side_effect=AssertionError('Unexpected host job')) as blocked:
    for maya in (False, True):
        for linked in (True, False):
            case(maya, linked)
            result = dict(observation=OBSERVE, passed=not OBSERVE and len(cases) == 4 and not failures,
                          cases=cases, failures=failures)
            (ROOT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    blocked.assert_not_called()
assert OBSERVE or not failures, failures
print('DUPLICATE_OBSERVED' if OBSERVE else 'DUPLICATE_VERIFIED', flush=True)
