# SPDX-FileCopyrightText: 2026 Blender Authors
# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local, opt-in MCP session. Timer integration adapted from Blender Lab
blender_mcp dbbf836ad4b1, addon/blender_mcp_addon/execute_interactive.py.
"""

import atexit
from pathlib import Path
import sys
import traceback

import bpy
from bpy.props import BoolProperty

from . import mcp_bridge, mcp_dispatch

_current = None


def _t(context, en, zh):
    from bl_ui.space_axismeld_layout import _t as translate
    return translate(context, en, zh)


def _main_window(context):
    # Preferences can live in their own temporary window. Match its parent.
    win = context.window
    if win and win.parent:
        win = win.parent
    if win and any(a.type == 'VIEW_3D' for a in win.screen.areas):
        return win
    candidates = [w for w in context.window_manager.windows if w != context.window and
                  any(a.type == 'VIEW_3D' for a in w.screen.areas)]
    if len(candidates) == 1:
        return candidates[0]
    if win and not win.parent:
        return win
    raise mcp_bridge.ContextUnavailable('Open the settings from the target main window')


class _Host:
    def __init__(self, window, access):
        if access not in mcp_dispatch.ACCESS:
            raise ValueError('Unknown access level')
        self.access = access
        self._window = window.as_pointer()
        self._areas = {}
        self.bridge = mcp_bridge.Session(self.dispatch, directory=bpy.app.tempdir)

    def window(self):
        for win in bpy.context.window_manager.windows:
            if win.as_pointer() == self._window:
                return win
        raise mcp_bridge.ContextUnavailable('The authorized window has closed')

    def _session(self, win):
        areas = []
        for area in win.screen.areas:
            if not any(r.type == 'WINDOW' for r in area.regions):
                continue
            key = (area.as_pointer(), area.type)
            area_id = self._areas.setdefault(key, len(self._areas))
            areas.append(dict(area=area_id, type=area.type, width=area.width, height=area.height))
        return dict(instance=self.bridge.instance, access=self.access, areas=areas,
                    version=bpy.app.axismeld_version, blender=bpy.app.version_string,
                    edit_operators=sorted(mcp_dispatch._EDIT_OPERATORS) if self.access == 'EDIT' else [])

    def _area(self, win, area_id):
        if area_id is None:
            area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'),
                       key=lambda a: a.width * a.height, default=None)
            if area is None:
                raise mcp_bridge.ContextUnavailable('No visible 3D View. Open one or specify an area from session.')
        else:
            if type(area_id) is not int or area_id < 0:
                raise ValueError('Expected a non-negative area number from session')
            area = next((a for a in win.screen.areas
                         if self._areas.get((a.as_pointer(), a.type)) == area_id), None)
            if area is None:
                raise mcp_bridge.ContextUnavailable('Unknown or closed area. Query session again.')
        region = (getattr(area, 'axismeld_active_view_region', None) or
                  next((r for r in area.regions if r.type == 'WINDOW'), None))
        if region is None:
            raise mcp_bridge.ContextUnavailable('Area has no usable window region')
        return area, region

    def dispatch(self, action, params):
        win = self.window()
        if action == 'session':
            if params:
                raise ValueError('Session takes no arguments')
            return self._session(win)
        if action in {'catalog', 'describe'} and 'area' not in params:
            return mcp_dispatch.dispatch(bpy.context, action, params, self.access)
        params = params.copy()
        area, region = self._area(win, params.pop('area', None))
        if action in {'set', 'method', 'operator', 'python'} and win.modal_operators:
            raise mcp_bridge.ContextUnavailable('Finish the active tool or dialog before editing')
        with bpy.context.temp_override(window=win, area=area, region=region):
            return mcp_dispatch.dispatch(bpy.context, action, params, self.access)


def _redraw():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type in {'PREFERENCES', 'STATUSBAR'}:
                area.tag_redraw()


def _timer():
    if _current is None:
        return None
    try:
        _current.window()
        active = _current.bridge.poll()
    except mcp_bridge.ContextUnavailable:
        _close()
        return None
    except Exception:
        # An uncaught timer error would otherwise leave a paired but dead socket.
        traceback.print_exc(file=sys.stderr)
        _close()
        return None
    if _current is None:
        return None
    return 0.005 if active else 0.075


def _start(context, access):
    global _current
    if _current or bpy.app.background:
        raise RuntimeError('MCP needs a foreground window and no other active session')
    host = _Host(_main_window(context), access)
    try:
        bpy.app.timers.register(_timer, first_interval=0.05)
        _current = host
    except BaseException:
        host.bridge.close()
        raise
    _redraw()
    return host


def _close():
    global _current
    if _current is not None:
        host, _current = _current, None
        host.bridge.close()


@bpy.app.handlers.persistent
def _stop(_unused=None):
    _close()
    if bpy.app.timers.is_registered(_timer):
        bpy.app.timers.unregister(_timer)


def register():
    if not bpy.app.background:
        bpy.app.handlers.load_pre.append(_stop)
        atexit.register(_close)


def unregister():
    _stop()
    if _stop in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(_stop)
    atexit.unregister(_close)


class WM_OT_axismeld_mcp_start(bpy.types.Operator):
    bl_idname = 'wm.axismeld_mcp_start'
    bl_label = 'Connect Local MCP Client'
    bl_options = {'INTERNAL'}

    edit: BoolProperty(name='Allow scene edits', options={'SKIP_SAVE'})
    full: BoolProperty(name='Allow unrestricted Python and local file access', options={'SKIP_SAVE'})
    accept_risk: BoolProperty(name='I trust all software running as this user', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, _context):
        return not bpy.app.background and _current is None

    def invoke(self, context, _event):
        self.edit = self.full = self.accept_risk = False
        self._interactive = True
        return context.window_manager.invoke_props_dialog(
            self, width=485, title=_t(context, 'Local MCP Session', '本机 MCP 会话'),
            confirm_text=_t(context, 'Start Session', '开启会话'), translate=False)

    def draw(self, context):
        box = self.layout
        box.label(text=_t(context, 'This instance only. Reading includes selection and mesh data.',
                          '仅当前实例。只读查询包含选中对象和网格数据。'), translate=False)
        box.label(text=_t(context, 'Clients running as this user can use the session.',
                          '当前系统用户下的本机程序可使用此会话。'), translate=False)
        row = box.row()
        row.enabled = not self.full
        row.prop(self, 'edit', text=_t(context, 'Allow scene edits and undo', '允许编辑场景及撤销'), translate=False)
        box.prop(self, 'full', text=_t(context, 'Full access, including arbitrary Python',
                                       '完整访问，允许执行任意 Python'), translate=False)
        if self.full:
            warning = box.column()
            warning.alert = True
            warning.label(text=_t(context, 'Includes file, network and system access. No sandbox.',
                                  '可访问文件、网络和操作系统，没有沙箱限制。'), icon='ERROR', translate=False)
            warning.prop(self, 'accept_risk', text=_t(context, 'I trust all software running as this user',
                                                     '我信任此系统用户下运行的所有程序'), translate=False)

    def execute(self, context):
        # EXEC_DEFAULT is not a substitute for on-screen consent.
        if not getattr(self, '_interactive', False) or (self.full and not self.accept_risk):
            self.report({'WARNING'}, _t(context, 'Review and confirm the local permission dialog',
                                       '请在本机权限对话框中确认授权'))
            return {'CANCELLED'}
        try:
            _start(context, 'FULL' if self.full else 'EDIT' if self.edit else 'READ')
        except (OSError, RuntimeError, ValueError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class WM_OT_axismeld_mcp_stop(bpy.types.Operator):
    bl_idname = 'wm.axismeld_mcp_stop'
    bl_label = 'Disconnect Local MCP'
    bl_options = {'INTERNAL'}

    def execute(self, _context):
        _stop()
        _redraw()
        return {'FINISHED'}


class WM_OT_axismeld_mcp_copy(bpy.types.Operator):
    bl_idname = 'wm.axismeld_mcp_copy'
    bl_label = 'Copy MCP Launch Arguments'
    bl_options = {'INTERNAL'}

    def execute(self, context):
        if not _current:
            return {'CANCELLED'}
        import json
        script = Path(__file__).resolve().with_name('mcp_stdio.py')
        # Local path only, never copy the session secret.
        context.window_manager.clipboard = json.dumps(
            ['-I', str(script), '--session', str(_current.bridge.ticket)], ensure_ascii=False)
        return {'FINISHED'}


def _access_label(context):
    access = {'READ': ('Read Only', '只读'), 'EDIT': ('Scene Editing', '场景编辑'),
              'FULL': ('Full Python Access', '完整 Python 权限')}[_current.access]
    return _t(context, *access)


def draw_status(context, layout):
    if _current is not None:
        row = layout.row(align=True)
        row.alert = _current.access == 'FULL'
        row.operator('wm.axismeld_mcp_stop', text='MCP · ' + _access_label(context),
                     icon='CANCEL', translate=False)


def draw(context, layout):
    box = layout.box()
    box.use_property_split = False
    row = box.row(align=True)
    row.label(text=_t(context, 'Local MCP', '本机 MCP'), translate=False)
    if _current is None:
        row.operator('wm.axismeld_mcp_start', text=_t(context, 'Start Session…', '开启会话…'), translate=False)
        return
    row.alert = _current.access == 'FULL'
    row.label(text=_access_label(context), translate=False)
    row.operator('wm.axismeld_mcp_stop', text=_t(context, 'Stop', '停止'), translate=False)
    box.operator('wm.axismeld_mcp_copy', text=_t(context, 'Copy Launch Arguments', '复制启动参数'),
                 icon='COPYDOWN', translate=False)
    box.label(text=_t(context, 'Use external Python with the MCP SDK installed.',
                      '使用安装了 MCP SDK 的外部 Python。'), translate=False)
    box.label(text=_t(context, 'Refresh the arguments each time you start a session.',
                      '每次开启会话后需更新启动参数。'), translate=False)


classes = (WM_OT_axismeld_mcp_start, WM_OT_axismeld_mcp_stop, WM_OT_axismeld_mcp_copy)
