# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Session project names backed by successful file events and native recent files."""

import os
from typing import NamedTuple
from uuid import uuid4

import bpy
from bpy.app.handlers import persistent
from bpy.props import StringProperty


class _Entry(NamedTuple):
    token: str
    name: str
    filepath: str


_projects = {}


def _limit(context):
    count = context.preferences.filepaths.recent_files
    while len(_projects) > count:
        del _projects[next(iter(_projects))]
    return count


def _normalize(path):
    return os.path.normcase(os.path.normpath(path))


@persistent
def _remember(filepath):
    if bpy.app.background or not _limit(bpy.context):
        return
    # Save Copy does not change the working file. Match the native project handler.
    if not filepath or filepath != bpy.data.filepath or not os.path.isabs(filepath):
        return
    path = _normalize(filepath)
    for root, entry in tuple(_projects.items()):
        if _normalize(entry.filepath) == path:
            del _projects[root]
    project = bpy.data.project
    if not project or not project.name.strip() or not os.path.isabs(project.root_path):
        return
    root = _normalize(project.root_path)
    try:
        if path == root or os.path.commonpath((root, path)) != root:
            return
    except ValueError:  # Different drives.
        return
    _projects.pop(root, None)
    _projects[root] = _Entry(uuid4().hex, project.name, filepath)
    _limit(bpy.context)


def _recent(context):
    limit = _limit(context)
    result = []
    for root, entry in tuple(_projects.items()):
        index = context.window_manager.axismeld_recent_index(entry.filepath)
        if 0 <= index < limit:
            result.append((index, entry))
        else:
            del _projects[root]
    return [entry for _, entry in sorted(result)]


def _caption(name, limit):
    name = ' '.join(name.split())
    if len(name) <= limit:
        return name
    tail = limit // 2
    return name[:limit - tail - 1] + '…' + name[-tail:]


class WM_OT_axismeld_browse_recent_project(bpy.types.Operator):
    bl_idname = 'wm.axismeld_browse_recent_project'
    bl_label = 'Browse Recent Project'
    bl_description = 'Review the last file used in this project in the file browser before opening'
    bl_options = {'INTERNAL'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        from .translations import iface
        hint = iface('Review the last file used in this project in the file browser before opening')
        entry = next((item for item in _recent(context) if item.token == properties.token), None)
        if entry:
            return f'{hint}\n{entry.name}\n{entry.filepath}'
        return hint

    def invoke(self, context, event):
        if not context.window or context.window_manager.is_interface_locked:
            return {'CANCELLED'}
        entry = next((item for item in _recent(context) if item.token == self.token), None)
        if not entry or not bpy.ops.wm.open_mainfile.poll():
            return {'CANCELLED'}
        # The native operator owns the discard prompt and the modal file browser.
        result = bpy.ops.wm.open_mainfile(
            'INVOKE_DEFAULT', filepath=entry.filepath, display_file_selector=True,
            axismeld_project_preselect=True)
        return {'CANCELLED'} if 'CANCELLED' in result else {'FINISHED'}


class AXISMELD_MT_recent_projects(bpy.types.Menu):
    bl_idname = 'AXISMELD_MT_recent_projects'
    bl_label = 'Recent Projects'

    def draw(self, context):
        layout = self.layout
        entries = _recent(context)
        if not entries:
            layout.label(text='No recent projects in this session', icon='INFO')
            return
        layout.label(text='This Session', icon='PROJECT')
        layout.operator_context = 'INVOKE_DEFAULT'
        for index, entry in enumerate(entries, 1):
            label = _caption(entry.name, 18)
            filename = _caption(os.path.basename(entry.filepath), 25)
            layout.operator(WM_OT_axismeld_browse_recent_project.bl_idname,
                            text=f'{index}. {label} — {filename}', translate=False,
                            icon='FILE_BLEND').token = entry.token


classes = (WM_OT_axismeld_browse_recent_project, AXISMELD_MT_recent_projects)


def register():
    # Register after bl_operators.project so Save As sees the new project.
    for handlers in (bpy.app.handlers.load_post, bpy.app.handlers.save_post):
        if _remember not in handlers:
            handlers.append(_remember)


def unregister():
    for handlers in (bpy.app.handlers.load_post, bpy.app.handlers.save_post):
        if _remember in handlers:
            handlers.remove(_remember)
    _projects.clear()
