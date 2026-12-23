# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exchange a saved profile without switching screens or replacing a profile."""

from pathlib import Path

import bpy
from bpy.props import StringProperty
from bpy.types import Menu, Operator

from axismeld import workspace_config as config, workspace_exchange as exchange
from . import space_axismeld_workspaces as ws


_t = ws._t
_HIDDEN = {'HIDDEN', 'SKIP_SAVE'}
_ERRORS = ws._errors + (RecursionError, OverflowError)
_KEYS = {'workspace.import_workspace_files': 'IMPORT', 'workspace.export_workspace_file': 'EXPORT'}
_LABELS = {'IMPORT': ('Import Workspace File…', '导入工作区文件…'),
           'EXPORT': ('Export Saved Workspace…', '导出已保存的工作区…')}


def _rules():
    from .space_axismeld_shelf import _DEFAULTS
    return dict(packed=ws._packed, menus=ws.bar._SET_LABELS, shelves=_DEFAULTS,
                status_keys=ws.general._STATUS_KEYS, bar_mask=sum(ws.BAR_BITS.values()))


def _ready(context):
    return bool(context.window and ws.WORKSPACE_OT_axismeld_workspace_profile.poll(context))


def _token(context, state):
    return ':'.join(map(str, (context.window.as_pointer(), context.workspace.session_uid,
                              context.screen.session_uid, state.revision.hex() if state.revision else '-')))


def _current(context, token):
    if not _ready(context):
        raise exchange.Changed()
    state = ws._read()
    if (not token or token != _token(context, state) or
            config.load(ws._root()).revision != state.revision):
        raise exchange.Changed()
    return state


def _error(op, context, error):
    if isinstance(error, FileExistsError):
        message = _t(context, 'Choose a new file. Existing files are never replaced.',
                     '请选择新文件，不会覆盖已有文件。')
    elif isinstance(error, exchange.Changed):
        message = _t(context, 'Workspace or file changed. Reopen the command.',
                     '工作区或文件已变化，请重新打开命令。')
    else:
        message = _t(context, 'Check the local .axmworkspace file, supported editors and permissions.',
                     '请检查本地 .axmworkspace 文件、支持的编辑器及读写权限。')
    op.report({'WARNING'}, message)
    return {'CANCELLED'}


def available(context, key):
    if key not in _KEYS or not _ready(context):
        return False, _t(context, 'Use the main Maya workspace window.', '请在 Maya 工作区主窗口中操作。')
    try:
        profiles = ws._read()['profiles']
    except _ERRORS:
        return False, _t(context, 'Cannot read workspaces', '无法读取工作区')
    if _KEYS[key] == 'EXPORT' and not profiles:
        return False, _t(context, 'Save a custom workspace first.', '请先保存自定义工作区。')
    if _KEYS[key] == 'IMPORT' and len(profiles) >= config.MAX_PROFILES:
        return False, _t(context, 'Workspace limit reached.', '已达工作区数量上限。')
    return True, ''


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    if _KEYS[key] == 'EXPORT':
        return bpy.ops.wm.call_menu(name=AXISMELD_MT_workspace_export.__name__)
    return bpy.ops.workspace.axismeld_workspace_file('INVOKE_DEFAULT', action='IMPORT')


def label(context, key):
    return _t(context, *_LABELS[_KEYS[key]])


def draw_action(layout, context, key, *, compact=False):
    row = layout.row()
    row.enabled = available(context, key)[0]
    row.operator_context = 'INVOKE_DEFAULT'
    if _KEYS[key] == 'EXPORT':
        row.menu(AXISMELD_MT_workspace_export.__name__,
                 text=_t(context, 'Export Saved…', '导出已存工作区…') if compact else label(context, key),
                 translate=False, icon='EXPORT')
    else:
        op = row.operator('workspace.axismeld_workspace_file',
                          text=_t(context, 'Import Workspace…', '导入工作区…') if compact else label(context, key),
                          translate=False, icon='IMPORT')
        op.action = 'IMPORT'
        if row.enabled:
            op.origin = _token(context, ws._read())


def after_release(context, key):
    from . import space_axismeld_dock
    if not available(context, key)[0]:
        return {'CANCELLED'}
    token = _token(context, ws._read())

    def launch(ctx, _area):
        _current(ctx, token)
        return ws.dispatch_hotbox(ctx, key)

    return space_axismeld_dock._after_hotbox_release(context, launch, defer=True)


class AXISMELD_MT_workspace_export(Menu):
    bl_label = 'Export Saved Workspace'

    def draw(self, context):
        layout = self.layout
        enabled, reason = available(context, 'workspace.export_workspace_file')
        if not enabled:
            layout.label(text=reason, translate=False)
            return
        state = ws._read()
        origin = _token(context, state)
        layout.operator_context = 'INVOKE_DEFAULT'
        for name in state['profiles']:
            op = layout.operator('workspace.axismeld_workspace_file', text=name, translate=False)
            op.action, op.target, op.origin = 'EXPORT', name, origin


class WORKSPACE_OT_axismeld_workspace_file(Operator):
    bl_idname = 'workspace.axismeld_workspace_file'
    bl_label = 'Workspace (.axmworkspace)'
    bl_options = {'INTERNAL'}

    action: StringProperty(options=_HIDDEN)
    target: StringProperty(options=_HIDDEN)
    origin: StringProperty(options=_HIDDEN)
    filepath: StringProperty(subtype='FILE_PATH', maxlen=1024, options=_HIDDEN)
    filter_glob: StringProperty(default='*' + exchange.SUFFIX, options=_HIDDEN)

    @classmethod
    def poll(cls, context):
        return _ready(context)

    def invoke(self, context, event):
        try:
            state = ws._read()
            if self.action not in _KEYS.values() or (self.origin and self.origin != _token(context, state)):
                raise exchange.Changed()
            self.origin = _token(context, state)
            if self.action == 'EXPORT':
                if self.target not in state['profiles']:
                    raise exchange.Changed()
                name = bpy.path.clean_name(self.target).strip(' .') or 'Layout'
                self.filepath = 'Workspace_' + name + exchange.SUFFIX
            elif len(state['profiles']) >= config.MAX_PROFILES:
                return {'CANCELLED'}
            context.window_manager.fileselect_add(self)
            return {'RUNNING_MODAL'}
        except _ERRORS as error:
            return _error(self, context, error)

    def execute(self, context):
        try:
            state = _current(context, self.origin)
            if self.action == 'EXPORT':
                path = self.filepath
                if path and not path.endswith(('\\', '/')) and not Path(path).suffix:
                    path += exchange.SUFFIX
                exchange.export(path, self.target, state['profiles'][self.target], **_rules())
                self.report({'INFO'}, _t(context, 'Saved workspace exported.', '已导出保存的工作区。'))
            elif self.action == 'IMPORT':
                name, layout, digest = exchange.read(self.filepath, **_rules())
                result = bpy.ops.workspace.axismeld_workspace_import_confirm(
                    'INVOKE_DEFAULT', origin=self.origin, filepath=self.filepath, expected=digest,
                    name=name, source_name=name, windows=len(layout['windows']))
                if 'CANCELLED' in result:
                    return {'CANCELLED'}
            else:
                return {'CANCELLED'}
        except _ERRORS as error:
            return _error(self, context, error)
        return {'FINISHED'}


class WORKSPACE_OT_axismeld_workspace_import_confirm(Operator):
    bl_idname = 'workspace.axismeld_workspace_import_confirm'
    bl_label = 'Import Workspace'
    bl_options = {'INTERNAL'}

    origin: StringProperty(options=_HIDDEN)
    filepath: StringProperty(subtype='FILE_PATH', maxlen=1024, options=_HIDDEN)
    expected: StringProperty(options=_HIDDEN)
    source_name: StringProperty(options=_HIDDEN)
    windows: bpy.props.IntProperty(options=_HIDDEN)
    name: StringProperty(options={'SKIP_SAVE'})

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(
            self, width=440, title=_t(context, 'Import Saved Workspace', '导入已保存的工作区'),
            confirm_text=_t(context, 'Add Workspace', '新增工作区'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self.source_name, translate=False, icon='WORKSPACE')
        layout.label(text=_t(context, 'Floating windows', '浮动窗口数') + '  ' + str(self.windows),
                     translate=False)
        layout.prop(self, 'name', text=_t(context, 'New Name', '新名称'), translate=False)
        layout.label(text=_t(context, 'Open it later from My Workspaces.',
                             '导入后可从“我的工作区”手动启用。'), translate=False)

    def execute(self, context):
        try:
            state = _current(context, self.origin)
            name = config.clean_name(self.name)
            reserved = {'Maya', *ws.PRESETS, *state['profiles']}
            for key, labels in ws.PRESETS.items():
                reserved.update(labels)
                reserved.add('Maya ' + key.title())
            if any(c in name for c in '/\\:') or name.casefold() in {s.casefold() for s in reserved}:
                self.report({'WARNING'}, _t(context, 'Choose a unique name without path separators.',
                                           '请输入不含路径分隔符且未使用的名称。'))
                return {'CANCELLED'}
            source, layout, _ = exchange.read(self.filepath, expected=self.expected, **_rules())
            if source != self.source_name or len(layout['windows']) != self.windows:
                raise exchange.Changed()
            previous = state['last']
            config.put(state, name, layout)
            state['last'] = previous
            try:
                ws._write(state)
            except _ERRORS:
                del state['profiles'][name]
                raise
        except _ERRORS as error:
            return _error(self, context, error)
        self.report({'INFO'}, _t(context, 'Workspace added. Current layout unchanged.',
                                 '已新增工作区，当前布局保持不变。'))
        return {'FINISHED'}


classes = (WORKSPACE_OT_axismeld_workspace_file, WORKSPACE_OT_axismeld_workspace_import_confirm, AXISMELD_MT_workspace_export)
