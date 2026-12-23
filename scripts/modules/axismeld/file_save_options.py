# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One-shot .blend options. The native file browser owns the final save."""

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from .translations import iface


COMMANDS = {
    'file.save.options': 'Save Scene Options',
    'file.save_as.options': 'Save Scene As Options',
}


def _source(context):
    from . import menubar_runtime
    source = menubar_runtime._base(context)
    if (not source or source.screen != context.screen or source.window != bpy.context.window or
            source.window.workspace != context.workspace):
        return None
    return (source.window.as_pointer(), source.screen.session_uid, context.workspace.session_uid,
            source.scene.session_uid, context.blend_data.filepath)


def available(context, command):
    if command not in COMMANDS:
        return False, 'Unknown save command'
    try:
        if not _source(context):
            return False, 'Source window is unavailable'
        if context.window_manager.is_interface_locked:
            return False, 'Interface is locked'
        if bpy.ops.wm.save_as_mainfile.poll():
            return True, ''
    except (AttributeError, ReferenceError, RuntimeError):
        pass
    return False, 'File browser is unavailable'


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.wm.axismeld_file_save_options('INVOKE_DEFAULT', False, command=command)


class WM_OT_axismeld_file_save_options(bpy.types.Operator):
    bl_idname = 'wm.axismeld_file_save_options'
    bl_label = 'Save Scene Options'
    bl_options = {'INTERNAL'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    compression: EnumProperty(
        name='Compression',
        items=(('DEFAULT', 'File or Preference', 'Keep current file compression or use the new file default'),
               ('ON', 'On', 'Write compressed .blend file'),
               ('OFF', 'Off', 'Write uncompressed .blend file')),
        default='DEFAULT', options={'SKIP_SAVE'})
    relative_remap: BoolProperty(
        name='Remap Relative', description='Remap relative paths when saving to a different directory',
        options={'SKIP_SAVE'})
    copy: BoolProperty(name='Save Copy', options={'SKIP_SAVE'})

    def invoke(self, context, event):
        if not available(context, self.command)[0]:
            return {'CANCELLED'}
        self._origin = _source(context)
        self._command = self.command
        self.relative_remap = context.preferences.filepaths.use_relative_paths
        return context.window_manager.invoke_props_dialog(
            self, width=440, title=iface(COMMANDS[self.command]),
            confirm_text=iface('Choose File...'), translate=False)

    def draw(self, context):
        layout = self.layout
        path = self._origin[-1]
        if path:
            layout.label(text=bpy.path.basename(path), icon='FILE_BLEND', translate=False)
        else:
            layout.label(text='Unsaved File', icon='FILE_BLEND')
        layout.prop(self, 'compression')
        layout.prop(self, 'relative_remap')
        layout.prop(self, 'copy')
        if self.copy:
            layout.label(text='Use a different name to keep the original file.', icon='INFO')
        else:
            layout.label(text='The saved file will become the active file.', icon='INFO')
        layout.label(text='Confirming an existing filename can overwrite it.', icon='ERROR')

    def execute(self, context):
        if (getattr(self, '_command', None) != self.command or
                not available(context, self.command)[0] or _source(context) != self._origin):
            self.report({'WARNING'}, iface('Reopen Save Options for the current file'))
            return {'CANCELLED'}

        settings = dict(check_existing=True, show_save_modified_images_dialog=True,
                        relative_remap=self.relative_remap, copy=self.copy)
        if self.compression != 'DEFAULT':
            settings['compress'] = self.compression == 'ON'
        path = self._origin[-1]
        if (self.command == 'file.save.options' and path.lower().endswith('.blend') and
                not path.lower().endswith('.asset.blend')):
            settings['filepath'] = path

        # Never execute a save directly. The child owns its image prompt and file selector.
        result = bpy.ops.wm.save_as_mainfile('INVOKE_DEFAULT', False, **settings)
        return {'CANCELLED'} if 'CANCELLED' in result else {'FINISHED'}


classes = (WM_OT_axismeld_file_save_options,)
