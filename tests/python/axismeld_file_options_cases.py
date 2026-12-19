# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Windows: --background --factory-startup --disable-autoexec --python-exit-code 1
--python axismeld_file_options_cases.py [-- --only archive|recent]

Use a fresh isolated user configuration. Background saves cannot populate G.recent_files.
The native incremental menu filter and file browser require separate window coverage.
"""

import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
import zipfile

import bpy
from bl_operators import project
from axismeld import recent_projects as recent, scene_archive as archive


def save(path, *, copy=False):
    assert not path.exists()
    status = bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=copy, relative_remap=False)
    assert status == {'FINISHED'} and path.stat().st_size > 0, (path, status)
    if not copy:
        assert Path(bpy.data.filepath) == path


def new_project(root):
    root.mkdir(parents=True)
    bpy.data.project_init('测试项目', str(root))
    project.save_project(bpy.data.project)
    bpy.data.project_clear()


def archive_cases(root):
    new_project(root)
    source = root / '场景.blend'
    asset = root / 'textures' / '参考.png'
    asset.parent.mkdir()
    image = bpy.data.images.new('test', width=4, height=4)
    image.file_format = 'PNG'
    image.filepath_raw = str(asset)
    image.save()
    bpy.data.images.remove(image)
    for _ in range(2):
        image = bpy.data.images.load(str(asset), check_existing=False)
        image.filepath_raw = '//textures/参考.png'
        image.use_fake_user = True
    save(source)
    (root / 'not-registered.txt').write_bytes(b'private')
    assert not archive.available(bpy.context)[0]
    names, counts = archive._inventory(summary=True)
    assert (names, counts) == (('textures/参考.png',), (1, 0, 0)), (names, counts)
    original = {source.name: source.read_bytes(), names[0]: asset.read_bytes()}
    stamp = archive._source(source)

    def unchanged():
        assert Path(bpy.data.filepath) == source and archive._source(source) == stamp

    for method in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        target = root / f'归档-{method}.zip'
        steps = list(archive._copy(source, names, target, unchanged, compress=method == zipfile.ZIP_DEFLATED))
        assert steps == sorted(steps) and steps[-1] == 99
        with zipfile.ZipFile(target) as package:
            assert package.namelist() == [*original, 'AxisMeld-archive.json']
            assert all(item.compress_type == method for item in package.infolist())
            assert all(package.read(name) == data for name, data in original.items())
            manifest = json.loads(package.read('AxisMeld-archive.json'))
            assert manifest['files'] == [
                dict(path=name, size=len(data), sha256=hashlib.sha256(data).hexdigest())
                for name, data in original.items()]

    target = root / 'blocked.zip'

    def reject(reason, *, during=False):
        with closing(archive._copy(source, names, target, unchanged)) as steps:
            if during:
                # Wait until the last input has been copied and its reader is closed.
                for progress in steps:
                    if progress == 99:
                        break
                else:
                    raise AssertionError('No final input recheck')
                if reason == archive._CHANGE:
                    asset.write_bytes(b'changed')
                else:
                    target.write_bytes(b'occupied')
            try:
                list(steps)
            except FileNotFoundError as exc:
                assert reason == 'missing' and Path(exc.filename) == asset, exc
            except ValueError as exc:
                assert str(exc) == reason, exc
            else:
                raise AssertionError(('Unexpected ZIP publication', reason))
        assert not list(root.glob('.axm-*.tmp'))
        if reason == archive._NEW:
            assert target.read_bytes() == b'occupied'
        else:
            assert not target.exists()

    asset.unlink()
    reject('missing')
    asset.write_bytes(original[names[0]])
    reject(archive._CHANGE, during=True)
    assert asset.read_bytes() == b'changed'
    asset.write_bytes(original[names[0]])
    with closing(archive._copy(source, names, target, unchanged)) as steps:
        assert next(progress for progress in steps if progress > 0) > 0
        assert list(root.glob('.axm-*.tmp'))
    assert not list(root.glob('.axm-*.tmp')) and not target.exists()
    reject(archive._NEW, during=True)
    reject(archive._NEW)
    unchanged()
    assert all((root / name).read_bytes() == data for name, data in original.items())
    print('FILE_ARCHIVE_OK', flush=True)


def recent_cases(root):
    first, second = root / 'A', root / 'B'
    for folder in (first, second):
        new_project(folder)
    source = first / 'shot98_final.blend'
    save(source)
    assert Path(bpy.data.project.root_path) == first
    assert recent._remember in bpy.app.handlers.save_post and recent._remember in bpy.app.handlers.load_post
    assert not recent._projects and bpy.context.window_manager.axismeld_recent_index(str(source)) == -1
    # Only the module's background guard and recent lookup need desktop inputs.
    # All saves, project switches and file identities below are Blender's own.
    host = SimpleNamespace(app=SimpleNamespace(background=False), data=bpy.data, context=bpy.context)
    indices = {}
    lookup = SimpleNamespace(axismeld_recent_index=lambda path: indices.get(path, -1))
    ctx = SimpleNamespace(preferences=bpy.context.preferences, window_manager=lookup)
    with patch.object(recent, '_projects', {}), patch.object(recent, 'bpy', host):
        recent._remember(str(source))
        old, = recent._projects.values()
        original = source.read_bytes()
        occupied = first / 'shot99_final.blend'
        save(occupied, copy=True)
        assert Path(bpy.data.filepath) == source and list(recent._projects.values()) == [old]
        previous = occupied.read_bytes()
        status = bpy.ops.wm.save_mainfile(incremental=True)
        current = first / 'shot100_final.blend'
        assert status == {'FINISHED'} and Path(bpy.data.filepath) == current and current.stat().st_size
        assert source.read_bytes() == original and occupied.read_bytes() == previous
        new, = recent._projects.values()
        assert new.token != old.token and Path(new.filepath) == current
        other = second / current.name
        save(other)
        assert Path(bpy.data.project.root_path) == second
        assert len(recent._projects) == 2
        assert bpy.context.window_manager.axismeld_recent_index(str(current)) == -1
        for path in (current, other):
            indices[str(path)] = len(indices)
        entries = recent._recent(ctx)
        assert [Path(x.filepath) for x in entries] == [current, other]
        assert entries[0].name == entries[1].name == '测试项目'
        assert entries[0].token != entries[1].token
        indices.pop(str(current))
        assert recent._recent(ctx) == entries[1:]
        indices.clear()
        assert not recent._recent(ctx) and not recent._projects
    print('FILE_INCREMENT_SAVE_OK PROJECT_SESSION_WITH_INJECTED_INDICES_OK', flush=True)


def main():
    if (os.name != 'nt' or not bpy.app.background or '--factory-startup' not in sys.argv or
            '--disable-autoexec' not in sys.argv or bpy.data.filepath or bpy.data.project or not __debug__):
        raise RuntimeError('Requires a fresh Windows factory background session with scripts disabled')
    parser = argparse.ArgumentParser()
    parser.add_argument('--only', choices=('archive', 'recent'))
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    with tempfile.TemporaryDirectory(prefix='axm-file-') as directory:
        for name, run in (('archive', archive_cases), ('recent', recent_cases)):
            if not args.only or args.only == name:
                bpy.ops.wm.read_factory_settings(use_empty=True)
                try:
                    run(Path(directory) / name)
                finally:
                    bpy.ops.wm.read_factory_settings(use_empty=True)
    print('AXISMELD_FILE_OPTIONS_CASES_OK', flush=True)


if __name__ == '__main__':
    main()
