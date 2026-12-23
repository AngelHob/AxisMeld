# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Write a local ZIP of the saved blend and supported project-relative assets."""

import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
import time
import zipfile

import bpy
from bpy.props import BoolProperty, StringProperty

from .modal_timer import timer_advanced
from .translations import iface


KEY = 'file.archive_scene'
HINT = 'Archive the saved .blend and relative images, sounds and fonts. Not a full backup.'
_MANIFEST = 'AxisMeld-archive.json'
_CHANGE = 'The source project or its files changed. Archive cancelled.'
_LOCAL = 'Use regular files on a local drive without links or redirected folders.'
_NEW = 'Choose a new .zip file. Existing files cannot be replaced.'
_active = None


def available(context):
    if os.name != 'nt' or bpy.app.background or not context.window:
        return False, 'Requires a Windows desktop session'
    if _active is not None or context.window_manager.is_interface_locked:
        return False, 'Interface is locked'
    if not bpy.data.is_saved or bpy.data.is_dirty or not bpy.data.filepath.lower().endswith('.blend'):
        return False, 'Save the current .blend before archiving'
    return True, ''


def run(context, options=False):
    if not available(context)[0]:
        return {'CANCELLED'}
    if options:
        return bpy.ops.wm.axismeld_archive_scene_options('INVOKE_DEFAULT', False)
    return bpy.ops.wm.axismeld_archive_scene('INVOKE_DEFAULT', False)


def _origin(context):
    if not context.window or not context.scene or bpy.data.is_dirty:
        raise ValueError(_CHANGE)
    return context.window.as_pointer(), context.scene.session_uid, bpy.data.filepath


def _plain(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(_LOCAL)
    return info


def _local(path):
    import ctypes
    if (not path.is_absolute() or len(path.drive) != 2 or not path.drive.endswith(':') or
            any(part == '..' or os.path.isreserved(part) for part in path.parts[1:]) or
            ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in {2, 3, 6}):
        raise ValueError(_LOCAL)
    for parent in reversed(path.parents):
        if not stat.S_ISDIR(_plain(parent).st_mode):
            raise ValueError(_LOCAL)
    return path


def _stamp(info):
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not info.st_ino:
        raise ValueError(_LOCAL)
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _source(path):
    return _stamp(_plain(_local(path)))


def _destination(path):
    if path.suffix.lower() != '.zip':
        raise ValueError(_NEW)
    _local(path)
    try:
        path.lstat()
    except FileNotFoundError:
        return
    raise ValueError(_NEW)


def _inventory(*, summary=False):
    data = bpy.data
    if data.libraries or data.cache_files:
        raise ValueError('Linked libraries and external caches are not supported')
    if any(image.is_dirty for image in data.images):
        raise ValueError('Save modified images before archiving')
    names = {}
    categories = (bpy.types.Image, bpy.types.Sound, bpy.types.VectorFont)
    groups = {kind: set() for kind in categories} if summary else None
    for owner, paths in data.file_path_map().items():
        if not paths:
            continue
        if isinstance(owner, bpy.types.Image):
            if owner.source != 'FILE' or owner.use_multiview:
                raise ValueError('Sequences, movies, tiled and multiview images are not supported')
        elif not isinstance(owner, (bpy.types.Sound, bpy.types.VectorFont)):
            raise ValueError('Unsupported external resource. Review File Paths before archiving.')
        for path in paths:
            name = path[2:].replace('\\', '/')
            if (not path.startswith('//') or any(token in name for token in ('#', '<', '>')) or
                    any(part in {'', '.', '..'} or os.path.isreserved(part) for part in name.split('/'))):
                raise ValueError('Use // relative resource paths inside the saved project folder')
            # Do not merge names that become ambiguous after extraction on Windows.
            if names.setdefault(name.casefold(), name) != name:
                raise ValueError('Conflicting resource names in the archive')
            if summary:
                groups[next(kind for kind in categories if isinstance(owner, kind))].add(name)
    resources = tuple(sorted(names.values()))
    if summary:
        return resources, tuple(len(groups[kind]) for kind in categories)
    return resources


def _copy(source, resources, destination, check_origin, *, compress=False):
    """Yield progress between filesystem operations. Closing the generator aborts the ZIP."""
    method = zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED
    block = 128 * 1024 if compress else 1024 * 1024
    inputs = [(source.name, source)]
    reserved = {_MANIFEST.casefold(), source.name.casefold()}
    for name in resources:
        if name.partition('/')[0].casefold() in reserved:
            raise ValueError('Conflicting resource names in the archive')
        inputs.append((name, source.parent / name))
    stamps = {}
    total = 0
    for name, path in inputs:
        stamp = _source(path)
        stamps[name] = stamp
        total += stamp[2]
        yield 0
    if not stamps[source.name][2]:
        raise ValueError(_CHANGE)
    check_origin()
    _destination(destination)
    temporary = identity = None
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent, prefix='.axm-', suffix='.tmp',
                                         delete=False) as stream:
            temporary = Path(stream.name)
            identity = _stamp(os.fstat(stream.fileno()))[:2]
            written = 0
            manifest = []
            with zipfile.ZipFile(stream, 'w', compression=method, compresslevel=1 if compress else None,
                                 allowZip64=True) as archive:
                for name, path in inputs:
                    original = stamps[name]
                    if _source(path) != original:
                        raise ValueError(_CHANGE)
                    digest = hashlib.sha256()
                    remaining = original[2]
                    with path.open('rb') as src, archive.open(name, 'w', force_zip64=True) as out:
                        if _stamp(os.fstat(src.fileno())) != original:
                            raise ValueError(_CHANGE)
                        while remaining:
                            chunk = src.read(min(block, remaining))
                            if not chunk:
                                raise ValueError(_CHANGE)
                            out.write(chunk)
                            digest.update(chunk)
                            remaining -= len(chunk)
                            written += len(chunk)
                            yield 98 * written / total
                        if _stamp(os.fstat(src.fileno())) != original:
                            raise ValueError(_CHANGE)
                    manifest.append(dict(path=name, size=original[2], sha256=digest.hexdigest()))
                    yield 98 * written / total
                encoder = json.JSONEncoder(ensure_ascii=False, indent=2)
                with archive.open(_MANIFEST, 'w', force_zip64=True) as out:
                    buffer = bytearray()
                    for text in encoder.iterencode(dict(scope=HINT, files=manifest)):
                        buffer.extend(text.encode('utf-8'))
                        if len(buffer) >= 32 * 1024:
                            out.write(buffer)
                            buffer.clear()
                            yield 98
                    if buffer:
                        out.write(buffer)
            stream.flush()
            os.fsync(stream.fileno())
            finished = _stamp(os.fstat(stream.fileno()))
        for name, path in inputs:
            if _source(path) != stamps[name]:
                raise ValueError(_CHANGE)
            yield 99
        check_origin()
        if resources != _inventory() or _source(source) != stamps[source.name] or _source(temporary) != finished:
            raise ValueError(_CHANGE)
        _destination(destination)
        # Windows rename refuses an existing target even if it appeared after selection.
        os.rename(temporary, destination)
        temporary = None
    finally:
        if temporary and identity:
            try:
                if _source(temporary)[:2] == identity:
                    temporary.unlink()
            except FileNotFoundError:
                pass


class _Archive:
    @classmethod
    def poll(cls, context):
        return available(context)[0]

    def _failed(self, exc):
        if isinstance(exc, ValueError):
            reason = iface(str(exc))
        elif isinstance(exc, FileExistsError):
            reason = iface(_NEW)
        else:
            reason = iface('Archive failed. Check missing files, permissions and free disk space.')
            if isinstance(exc, OSError) and exc.filename:
                reason += ' — ' + Path(exc.filename).name
        self.report({'ERROR'}, reason)
        return {'CANCELLED'}


def _summary(context):
    return (_origin(context), context.screen.session_uid, context.workspace.session_uid,
            _source(Path(bpy.data.filepath)), _inventory(summary=True))


class WM_OT_axismeld_archive_scene_options(_Archive, bpy.types.Operator):
    bl_idname = 'wm.axismeld_archive_scene_options'
    bl_label = 'Archive Scene Options'
    bl_description = HINT
    bl_options = {'INTERNAL'}

    compress: BoolProperty(name='Fast ZIP Compression', default=False, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._summary = _summary(context)
        except Exception as exc:
            return self._failed(exc)
        self.compress = False
        return context.window_manager.invoke_props_dialog(
            self, width=410, title=iface('Archive Scene Options'),
            confirm_text=iface('Choose ZIP Destination...'), translate=False)

    def draw(self, context):
        layout = self.layout
        _, _, _, stamp, (resources, counts) = self._summary
        layout.label(text=f"{iface('Saved .blend')} · {stamp[2] / (1024 ** 2):,.2f} MiB",
                     translate=False, icon='FILE_BLEND')
        box = layout.box()
        box.label(text=f"{iface('External files')} · {len(resources)}", translate=False)
        row = box.row()
        for label, count in zip(('Images', 'Sounds', 'Fonts'), counts):
            row.label(text=f"{iface(label)} · {count}", translate=False)
        row = layout.row()
        row.enabled = getattr(zipfile, 'zlib', None) is not None
        row.prop(self, 'compress')
        layout.label(text='Not a full backup. Esc cancels copying.', icon='INFO')

    def execute(self, context):
        summary = getattr(self, '_summary', None)
        self._summary = None
        try:
            if not summary or not available(context)[0] or summary != _summary(context):
                raise ValueError(_CHANGE)
            # The selector is a separate operator and owns all subsequent modal events.
            result = bpy.ops.wm.axismeld_archive_scene('INVOKE_DEFAULT', False, compress=self.compress)
            return {'FINISHED'} if 'RUNNING_MODAL' in result else {'CANCELLED'}
        except Exception as exc:
            return self._failed(exc)


class WM_OT_axismeld_archive_scene(_Archive, bpy.types.Operator):
    bl_idname = 'wm.axismeld_archive_scene'
    bl_label = 'Archive Saved Scene and Relative Assets (.zip)'
    bl_description = HINT
    bl_options = {'INTERNAL'}

    filepath: StringProperty(subtype='FILE_PATH', options={'HIDDEN', 'SKIP_SAVE'})
    filter_glob: StringProperty(default='*.zip', options={'HIDDEN', 'SKIP_SAVE'})
    filter_folder: BoolProperty(default=True, options={'HIDDEN', 'SKIP_SAVE'})
    relative_path: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    compress: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    def draw(self, context):
        self.layout.label(text='Saved .blend + relative images, sounds and fonts')
        self.layout.label(text='Not a full backup. Esc cancels copying.', icon='INFO')
        self.layout.label(text=str(len(self._resources)) + ' ' + iface('External files'), translate=False)
        self.layout.label(text='Fast ZIP Compression' if self.compress else 'No Compression')

    def _check_source(self):
        if _source(self._path) != self._stamp:
            raise ValueError(_CHANGE)

    def invoke(self, context, event):
        try:
            if self.compress and getattr(zipfile, 'zlib', None) is None:
                raise ValueError('ZIP compression is unavailable')
            self._origin = _origin(context)
            self._path = Path(bpy.data.filepath)
            self._stamp = _source(self._path)
            self._resources = _inventory()
            self.filepath = str(self._path.with_suffix('.zip'))
            context.window_manager.fileselect_add(self)
            return {'RUNNING_MODAL'}
        except Exception as exc:
            return self._failed(exc)

    def execute(self, context):
        global _active
        if not hasattr(self, '_origin') or not available(context)[0]:
            return {'CANCELLED'}
        try:
            if _origin(context) != self._origin or self._resources != _inventory():
                raise ValueError(_CHANGE)
            self._check_source()
            path = Path(self.filepath)
            _destination(path)
            self._steps = _copy(self._path, self._resources, path, self._check_source,
                                compress=self.compress)
            wm = context.window_manager
            self.timer = wm.event_timer_add(0.02, window=context.window)
            self.timer_elapsed = 0.0
            _active = self
            wm.progress_begin(0, 100)
            if not wm.modal_handler_add(self):
                raise RuntimeError
            return {'RUNNING_MODAL'}
        except Exception as exc:
            self.cancel(context)
            return self._failed(exc)

    def cancel(self, context):
        global _active
        if _active is not self:
            return
        _active = None
        try:
            self._steps.close()
        except Exception:
            self.report({'WARNING'}, iface('Could not safely remove the temporary archive'))
        finally:
            context.window_manager.event_timer_remove(self.timer)
            context.window_manager.progress_end()

    def modal(self, context, event):
        if event.type == 'ESC' and event.value == 'PRESS':
            self.cancel(context)
            return {'CANCELLED'}
        if event.type != 'TIMER' or not timer_advanced(self):
            return {'PASS_THROUGH'}
        try:
            if _origin(context) != self._origin or context.window_manager.is_interface_locked:
                raise ValueError(_CHANGE)
            deadline = time.monotonic() + 0.010
            while True:
                progress = next(self._steps)
                if time.monotonic() >= deadline:
                    break
            context.window_manager.progress_update(progress)
            return {'PASS_THROUGH'}
        except StopIteration:
            self.cancel(context)
            self.report({'INFO'}, iface('Archived saved .blend and supported relative assets'))
            return {'FINISHED'}
        except Exception as exc:
            self.cancel(context)
            return self._failed(exc)


classes = (WM_OT_axismeld_archive_scene, WM_OT_axismeld_archive_scene_options)
