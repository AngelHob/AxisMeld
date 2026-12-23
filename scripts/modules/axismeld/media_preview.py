# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Preview a selected still or numbered sequence without registering any Image IDs."""

from pathlib import Path
import re
import subprocess

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy.types import Operator

from .translations import iface, tip

_EXTENSIONS = ('.png', '.jpg', '.jpeg', '.exr', '.bmp', '.tga', '.tif', '.tiff', '.hdr')
_SINGLE = 'Preview one image in the built-in player'
_SEQUENCE = 'Play numbered images from the chosen file to the first gap'


def _check_image(path):
    import imbuf

    # Leave space for the incremented frame number in playanim's FILE_MAX buffer.
    if (not path.is_absolute() or path.suffix.lower() not in _EXTENSIONS or
            len(str(path).encode('utf-8')) > 1014 or not path.is_file()):
        raise ValueError
    imbuf.load(str(path)).free()


def _player(context, path, sequence):
    import gpu

    _check_image(path)
    # Match BLI_path_sequence_decode, including a suffix such as shot.001_L.png.
    number = re.search(r'([0-9]+)([^0-9]*)$', path.stem)
    if sequence:
        if not number or len(number[1]) > 9:
            raise ValueError
        following = str(int(number[1]) + 1).zfill(len(number[1]))
        _check_image(path.with_name(path.stem[:number.start()] + following + number[2] + path.suffix))

    # Match the INTERNAL branch of screen_play_rendered_anim, never a configured player.
    cmd = [bpy.app.binary_path]
    backend = gpu.platform.backend_type_get()
    if backend not in {'NONE', 'UNKNOWN'}:
        cmd.extend(['--gpu-backend', backend.lower()])
    render = context.scene.render
    cmd.extend(['-a', '-m', '-f', str(render.fps), str(render.fps_base),
                '-c', str(min(context.preferences.system.memory_cache_limit, 512))])
    if not sequence:
        cmd.extend(['-s', '1', '-e', '1'])
    return [*cmd, str(path)]


def _origin(context, sequence):
    return (context.window.as_pointer(), context.scene.session_uid, bpy.data.filepath, sequence)


class VIEW3D_OT_axismeld_view_media(Operator):
    bl_idname = 'view3d.axismeld_view_media'
    bl_label = 'View Image or Sequence'
    bl_options = {'INTERNAL'}

    sequence: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    filepath: StringProperty(subtype='FILE_PATH', options={'HIDDEN', 'SKIP_SAVE'})
    filter_glob: StringProperty(default=';'.join('*' + ext for ext in _EXTENSIONS),
                                options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(context.window and not bpy.app.background and Path(bpy.app.binary_path).is_absolute())

    @classmethod
    def description(cls, context, properties):
        return tip(_SEQUENCE if properties.sequence else _SINGLE)

    def invoke(self, context, event):
        self._source = _origin(context, self.sequence)
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        if (not context.window or getattr(self, '_source', None) != _origin(context, self.sequence)):
            return {'CANCELLED'}
        self._source = None
        try:
            cmd = _player(context, Path(self.filepath), self.sequence)
        except (OSError, RuntimeError, ValueError):
            message = ('Select a readable numbered image with a readable next frame.' if self.sequence
                       else 'Select a readable still image.')
            self.report({'WARNING'}, iface(message))
            return {'CANCELLED'}
        try:
            subprocess.Popen(cmd, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except OSError:
            self.report({'ERROR'}, iface('Cannot start the built-in player.'))
            return {'CANCELLED'}
        return {'FINISHED'}
