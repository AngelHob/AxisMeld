# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A single session shortcut in operator file browsers, independent of Blender projects."""

import os

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from . import file_projects
from .translations import iface

_folder = ''
_revision = 0


def _change(folder):
    global _folder, _revision
    _folder = folder
    _revision += 1
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'FILE_BROWSER':
                area.tag_redraw()


def _origin(context):
    if not file_projects.available(context, file_projects.SET_PROJECT)[0]:
        return None
    return (context.window.as_pointer(), context.workspace.session_uid, context.scene.session_uid,
            context.screen.session_uid, bpy.data.filepath, _revision)


def _supported(path):
    # Match FILE_OT_select_bookmark's FILE_MAXDIR, including a trailing directory separator.
    if not path or not os.path.isabs(path) or path.startswith(('//', '\\\\')):
        return False
    if os.name == 'nt' and not os.path.splitdrive(path)[0]:
        return False
    try:
        return len(os.path.join(path, '').encode('utf-8')) < 768 and os.path.isdir(path)
    except (ValueError, OSError):
        return False


class WM_OT_axismeld_set_project_folder(bpy.types.Operator):
    bl_idname = 'wm.axismeld_set_project_folder'
    bl_label = 'Set Project Shortcut (This Session)'
    bl_description = file_projects.SET_REASON
    bl_options = {'INTERNAL'}

    directory: StringProperty(subtype='DIR_PATH', options={'HIDDEN', 'SKIP_SAVE'})
    filter_folder: BoolProperty(default=True, options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        self._source = _origin(context)
        if not self._source:
            return {'CANCELLED'}
        if _supported(_folder):
            self.directory = _folder
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        source = getattr(self, '_source', None)
        if not source or source != _origin(context):
            self.report({'WARNING'}, iface('The project shortcut or its source window changed'))
            return {'CANCELLED'}
        if not _supported(self.directory):
            self.report({'WARNING'}, iface('Choose an existing local folder within 767 UTF-8 bytes'))
            return {'CANCELLED'}
        _change(self.directory)
        self.report({'INFO'}, iface('Project shortcut added to File Browser bookmarks for this session'))
        return {'FINISHED'}


def _in_selector(context):
    space = context.space_data
    return (_folder and space and space.type == 'FILE_BROWSER' and space.browse_mode == 'FILES'
            and space.active_operator is not None and space.params is not None)


class WM_OT_axismeld_project_shortcut(bpy.types.Operator):
    bl_idname = 'wm.axismeld_project_shortcut'
    bl_label = 'Project Folder (This Session)'
    bl_options = {'INTERNAL'}

    revision: IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})
    clear: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return iface('Clear this session shortcut only') if properties.clear else _folder

    def execute(self, context):
        if self.revision != _revision or not _in_selector(context):
            return {'CANCELLED'}
        if self.clear:
            _change('')
            return {'FINISHED'}
        if not _supported(_folder) or not bpy.ops.file.select_bookmark.poll():
            self.report({'WARNING'}, iface('Project shortcut is unavailable'))
            return {'CANCELLED'}
        return bpy.ops.file.select_bookmark('EXEC_DEFAULT', False, dir=_folder)


def draw_shortcut(self, context):
    if _in_selector(context):
        row = self.layout.row(align=True)
        row.operator('wm.axismeld_project_shortcut', icon='FILE_FOLDER').revision = _revision
        clear = row.operator('wm.axismeld_project_shortcut', text='', icon='X')
        clear.revision = _revision
        clear.clear = True


def register():
    bpy.types.FILEBROWSER_PT_bookmarks_favorites.prepend(draw_shortcut)


def unregister():
    global _folder, _revision
    bpy.types.FILEBROWSER_PT_bookmarks_favorites.remove(draw_shortcut)
    _folder = ''
    _revision += 1


classes = (WM_OT_axismeld_set_project_folder, WM_OT_axismeld_project_shortcut)
