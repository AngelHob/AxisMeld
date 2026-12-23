# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline pose shortcut, linked data and active instance checks."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def launch():
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser()
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=True)
    if any(root.iterdir()):
        parser.error('Use an empty output directory')
    env = isolated_environment(root)
    command = [str(args.blender.resolve(strict=True)), '--background', '--factory-startup', '--offline-mode',
               '--disable-autoexec', '--threads', '1', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    with (root / 'events.log').open('wb') as log:
        result = subprocess.run(command, cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=150)
    if result.returncode or not (root / 'cases.json').exists():
        raise SystemExit((root / 'events.log').read_text(encoding='utf8', errors='replace')[-2200:])
    print((root / 'cases.json').read_text(encoding='utf8'))


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bpy

sys.dont_write_bytecode = True
C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False

from types import SimpleNamespace
from unittest.mock import patch
from axismeld import hotbox_sets as hotbox, menubar_runtime as route, pose_sets as pose, quick_sets, set_management
from bl_ui import space_axismeld_menubar as bar, space_axismeld_outliner_sets as outliner

assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
C.workspace['axismeld_maya_layout'] = 1
cases = []


def area(kind, **override):
    target = next(a for a in C.screen.areas if a.type == kind)
    region = next(r for r in target.regions if r.type == 'WINDOW')
    return C.temp_override(area=target, region=region, **override)


def rig():
    bpy.ops.object.select_all(action='DESELECT')
    bpy.ops.object.armature_add(enter_editmode=True)
    obj = C.object
    obj.name = 'Primary'
    obj.data.edit_bones[0].name = 'A'
    for i, name in enumerate('BC', 1):
        bone = obj.data.edit_bones.new(name)
        bone.head = (i, 0, 0)
        bone.tail = (i, 0, 1)
    bpy.ops.object.mode_set(mode='OBJECT')
    return obj


def twin(obj, shared):
    other = obj.copy()
    other.name = 'Secondary'
    if not shared:
        other.data = obj.data.copy()
    C.collection.objects.link(other)
    C.view_layer.update()
    assert (other.data == obj.data) == shared
    return other


def group(obj, label, names):
    item = obj.selection_sets.add()
    item.name = label
    for name in names:
        item.bone_ids.add().name = name
    obj.active_selection_set = 0


def catalog(obj):
    return tuple((g.name, tuple(g.bone_ids.keys())) for g in obj.selection_sets)


def selected(obj):
    return tuple(pb.name for pb in obj.pose.bones if pb.select)


def restrict(obj):
    for pb in obj.pose.bones:
        pb.select = False
    obj.pose.bones['B'].hide = True
    obj.data.bones['C'].hide_select = True


class Menu:
    def row(self, **kw):
        return self

    def menu(self, identifier, **kw):
        self.identifier = identifier

    def operator(self, identifier, **kw):
        self.identifier = identifier
        return SimpleNamespace()


def entry(create):
    layout = Menu()
    key = bar._QUICK_CREATE if create else bar._QUICK_SELECT
    bar._quick_entry(layout, C, dict(id=key, kind='disabled', label='Test'))
    if not create:
        wm = SimpleNamespace(call_menu=lambda *args, **kw: kw['name'])
        with patch.object(bpy, 'ops', SimpleNamespace(wm=wm)):
            assert hotbox.run(C, hotbox.SELECT) == layout.identifier
    return layout.identifier


def select_first():
    menu = entry(False)
    if menu == 'POSE_MT_selection_sets_select':
        return bpy.ops.pose.selection_set_select(selection_set_index=0)
    assert menu == bar._MENU_NAMES[hotbox._SELECT_MENU]
    return bpy.ops.pose.axismeld_pose_set(action='SELECT', owners=pose.signature(C),
                                     source=route.source_token(C), token=pose.rows(C)[0][0])


def single(case):
    obj = rig()
    other = None
    if case == 'readonly':
        dst = ROOT / 'rig.blend'
        bpy.data.libraries.write(str(dst), {obj.data})
        with bpy.data.libraries.load(str(dst), link=True) as (_, lib):
            lib.armatures = [obj.data.name]
        obj.data = lib.armatures[0]
        C.view_layer.update()
    elif case == 'shared':
        other = twin(obj, True)
        other.select_set(False)
    bpy.ops.object.mode_set(mode='POSE')
    group(obj, 'Group', 'ABC')
    assert not pose.multiple(C)
    if case == 'readonly':
        obj.pose.bones['A'].select = True
        assert not pose.writable(C) and selected(obj)
        before = catalog(obj), selected(obj)
        result = hotbox.run(C, hotbox.CREATE)
        assert result == {'CANCELLED'} and before == (catalog(obj), selected(obj)), result
        assert entry(True) == 'pose.axismeld_pose_set'
    elif case == 'labels':
        group(obj, 'Group', 'B')
        group(obj, 'Group  ·  #1', 'C')
        group(obj, '', 'A')
        group(obj, '(Unnamed)  ·  #4', 'A')
        original = catalog(obj)
        rows = pose.rows(C)
        assert len(rows) == len(original) == len({r[1] for r in rows}) == len({r[0] for r in rows})
        assert rows[2][1] == original[2][0] and rows[4][1] == original[4][0]
        assert entry(False) == bar._MENU_NAMES[hotbox._SELECT_MENU]
        assert catalog(obj) == original
    elif case == 'baseline':
        assert entry(True) == 'pose.selection_set_add_and_assign'
        assert entry(False) == 'POSE_MT_selection_sets_select'
    else:
        restrict(obj)
        before = selected(other) if other else ()
        assert select_first() == {'FINISHED'}
        assert selected(obj) == ('A',), selected(obj)
        if other:
            assert selected(other) == before
    bpy.ops.object.mode_set(mode='OBJECT')


def stale(fn, *args):
    try:
        fn(C, *args)
    except set_management.SetError as exc:
        assert str(exc) == 'MISSING', exc
    else:
        raise AssertionError('Stale request accepted')


def pair(shared):
    with area('VIEW_3D'):
        obj = rig()
        other = twin(obj, shared)
        other.select_set(True)
        C.view_layer.objects.active = obj
        group(obj, 'Group', 'ABC')
        group(other, 'Group', 'B')
        original = catalog(obj), catalog(other)
        token = quick_sets.edit(bpy.data, C.scene, 'CREATE', name=obj.name, members=[obj, other])
    with area('OUTLINER', id=other):
        result = outliner.lookup(C, outliner.origin(C), False)
        assert [m.token for m in result.matches] == [token]
        outliner.choose(C, result, token)
        assert C.object == obj
    with area('VIEW_3D'):
        bpy.ops.object.mode_set(mode='POSE')
        assert pose.multiple(C)
        restrict(obj)
        for pb in other.pose.bones:
            pb.select = False
        key = pose.rows(C)[0][0]
        assert select_first() == {'FINISHED'}
        assert selected(obj) == ('A',) and not selected(other)
        C.view_layer.objects.active = other
        stale(pose.recall, key)
        assert selected(obj) == ('A',) and not selected(other)
        assert select_first() == {'FINISHED'}
        assert selected(obj) == ('A',) and selected(other) == ('B',)
    with area('OUTLINER', id=other):
        stale(outliner.choose, result, token)
    with area('VIEW_3D'):
        assert C.object == other and original == (catalog(obj), catalog(other))
        assert selected(obj) == ('A',) and selected(other) == ('B',)
        bpy.ops.object.mode_set(mode='OBJECT')


for name in ('baseline', 'locked', 'readonly', 'labels', 'shared', 'pair-shared', 'pair-independent'):
    if name.startswith('pair-'):
        pair(name == 'pair-shared')
    else:
        with area('VIEW_3D'):
            single(name)
    cases.append(name)
    print('PASS', name, flush=True)
(ROOT / 'cases.json').write_text(json.dumps(cases, indent=2), encoding='utf8')
