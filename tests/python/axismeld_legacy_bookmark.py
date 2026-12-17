# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run via isolated --background --factory-startup --offline-mode --disable-autoexec --python."""
from hashlib import sha256
import json
import os
from pathlib import Path

import bpy
from axismeld import view_isolation as iso


if not __debug__:
    raise RuntimeError('Assertions required')
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert ROOT.is_dir() and ROOT.parent != ROOT
assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
bpy.context.preferences.use_preferences_save = False
WORK = ROOT / 'legacy-bookmark'
WORK.mkdir()
OLD, OTHER = 'a' * 32, 'b' * 32
PADDED = ' 面 '
EXTRA = '  保留  '
TAGS = {'Panel A': OLD, 'Panel B': OLD + ' ' + OTHER, 'Bracket': OTHER, 'Spare': ''}
ROWS = [(OLD, PADDED, 2), (OTHER, EXTRA, 2)]
RAW = json.dumps({'sets': ROWS, 'version': 1}, ensure_ascii=True, indent=2)


def create():
    scene = bpy.context.scene
    assert not getattr(scene, iso.BOOKMARKS)
    for index, (name, tags) in enumerate(TAGS.items()):
        obj = bpy.data.objects.new(name, None)
        scene.collection.objects.link(obj)
        obj.location.x = index + 0.5
        obj['artist_note'] = '  ' + name + '  '
        if tags:
            setattr(obj, iso.TAGS, tags)
    scene['artist_note'] = '  面板  '
    setattr(scene, iso.BOOKMARKS, RAW)


def verify(raw, rows):
    scene = bpy.context.scene
    dirty = bpy.data.is_dirty
    assert getattr(scene, iso.BOOKMARKS) == raw
    assert iso.bookmarks(scene) == rows
    assert scene['artist_note'] == '  面板  '
    for index, (name, expected) in enumerate(TAGS.items()):
        obj = scene.objects[name]
        assert getattr(obj, iso.TAGS) == expected and obj.is_property_set(iso.TAGS) == bool(expected)
        assert obj.location.x == index + 0.5 and obj['artist_note'] == '  ' + name + '  '
    for token, members in ((OLD, {'Panel A', 'Panel B'}), (OTHER, {'Panel B', 'Bracket'})):
        assert {obj.name for obj in scene.objects if token in iso._tags(getattr(obj, iso.TAGS))} == members
    assert iso.bookmarks(scene) == rows and getattr(scene, iso.BOOKMARKS) == raw
    assert bpy.data.is_dirty == dirty


def reopen(name, raw, rows):
    path = WORK / name
    assert path.resolve().parent == WORK and not path.exists() and not path.is_symlink()
    verify(raw, rows)
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    assert path.is_file() and not path.is_symlink()
    digest = sha256(path.read_bytes()).hexdigest()
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False) == {'FINISHED'}
    assert Path(bpy.data.filepath).resolve() == path
    verify(raw, rows)
    assert sha256(path.read_bytes()).hexdigest() == digest
    print('REOPEN', name, digest, flush=True)
    return digest


def edits():
    scene = bpy.context.scene
    for action, token, label, reason in (
        ('CREATE', '', '面', 'DUPLICATE'),
        ('RENAME', OTHER, '   面 ', 'DUPLICATE'),
        ('CREATE', '', '   ', 'NAME'),
    ):
        try:
            iso.edit(bpy.data, scene, action, token=token, name=label, members=[scene.objects['Spare']])
        except iso.IsolationError as exc:
            assert str(exc) == reason, (action, exc)
        else:
            raise AssertionError((action, label, reason))
        verify(RAW, ROWS)
    iso.edit(bpy.data, scene, 'RENAME', token=OLD, name='  面  ')
    return getattr(scene, iso.BOOKMARKS)


create()
original = reopen('legacy.blend', RAW, ROWS)
renamed = edits()
reopen('renamed.blend', renamed, [(OLD, '面', 2), ROWS[1]])
assert sha256((WORK / 'legacy.blend').read_bytes()).hexdigest() == original
print('LEGACY_BOOKMARK_OK', flush=True)
