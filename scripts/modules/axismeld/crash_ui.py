# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Windows crash report controls. No credential is ever an RNA property."""

import mmap
import os
from pathlib import Path
import struct
import subprocess
import sys

import bpy
from . import crash_report as report

_observer = getattr(sys, '_axismeld_crash_observer', None)


class _Observer:
    """The observer must outlive Python shutdown, including late native faults."""

    def __init__(self, python, worker, pid, version, build):
        import _winapi
        args = [str(python), '-I', '-S', '-B', str(worker), str(pid), version, build]
        process, thread, _, _ = _winapi.CreateProcess(
            str(python), subprocess.list2cmdline(args), None, None, False, subprocess.CREATE_NO_WINDOW,
            None, str(python.parent), subprocess.STARTUPINFO())
        _winapi.CloseHandle(thread)
        self.handle = process

    def poll(self):
        import _winapi
        if _winapi.WaitForSingleObject(self.handle, 0) == _winapi.WAIT_TIMEOUT:
            return None
        return _winapi.GetExitCodeProcess(self.handle)


def start():
    global _observer
    if _observer is not None or bpy.app.background or sys.platform != 'win32':
        return
    try:
        # Use the interpreter next to this install, never search PATH or import user site packages.
        worker = Path(report.__file__).resolve()
        python = worker.parents[3] / 'python' / 'bin' / 'python.exe'
        if not python.is_file():
            return
        pid = os.getpid()
        with mmap.mmap(-1, report.JOURNAL.size, tagname=f'Local\\AxisMeldCrashV1-{pid}') as page:
            if report.JOURNAL.unpack(page)[0] != 0x41584d31:
                return
            struct.pack_into('<I', page, 8, int(bpy.app.online_access))
            version = '.'.join(map(str, bpy.app.version))
            build = bpy.app.build_hash.decode('ascii', 'ignore').lower() or 'unknown'
            _observer = _Observer(python, worker, pid, version, build)
            sys._axismeld_crash_observer = _observer
    except (OSError, ValueError):
        print('AxisMeld: crash observer unavailable')


def register():
    if sys.platform == 'win32' and not bpy.app.background and not bpy.app.timers.is_registered(start):
        bpy.app.timers.register(start, persistent=True)


def unregister():
    if bpy.app.timers.is_registered(start):
        bpy.app.timers.unregister(start)


def label(en, zh):
    return zh if bpy.app.translations.locale.startswith('zh') else en


class WM_OT_axismeld_crash_reports(bpy.types.Operator):
    bl_idname = 'wm.axismeld_crash_reports'
    bl_label = 'AxisMeld Crash Reports'
    bl_options = {'INTERNAL'}

    action: bpy.props.EnumProperty(items=(('OPEN', 'Local reports', ''), ('ENABLE', 'Authorize', ''),
                                          ('DISABLE', 'Revoke', '')), options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return sys.platform == 'win32' and not bpy.app.background

    def execute(self, context):
        try:
            if self.action == 'OPEN':
                report.root().mkdir(parents=True, exist_ok=True)
                os.startfile(report.root())
            elif self.action == 'DISABLE':
                report.revoke()
            elif not bpy.app.online_access or not report.authorize(bpy.app.translations.locale.startswith('zh')):
                return {'CANCELLED'}
        except (ValueError, OSError):
            self.report({'ERROR'}, label('Check the GitHub token or Windows credentials.',
                                        '请检查 GitHub 令牌或 Windows 凭据管理器。'))
            return {'CANCELLED'}
        finally:
            # Another window may revoke while the prompt is open. A failed delete
            # also changes the button to a retry action.
            if context.area:
                context.area.tag_redraw()
        return {'FINISHED'}


def draw(layout):
    if sys.platform != 'win32':
        return
    col = layout.column(align=True)
    col.use_property_split = False
    can_revoke = bool(report.grant_id()) or report.removal_pending()
    col.separator()
    col.label(text=label('AxisMeld Crash Reports', 'AxisMeld 崩溃报告'), icon='INFO', translate=False)
    col.label(text=label('Only version, fault and recent commands.', '仅记录版本、错误类型和最近操作。'),
              translate=False)
    col.label(text=label('No files, paths, input, screenshots or raw logs.',
                         '不提交文件、路径、输入内容、截图或原始日志。'), translate=False)
    col.label(text=label('After authorization your GitHub account posts public issues to',
                         '授权后，以你的 GitHub 账号自动公开提交到'), translate=False)
    col.label(text='github.com/AngelHob/AxisMeld/issues', translate=False)
    col.label(text=label('Use a token with issue write access. Saved in Windows Credential Manager.',
                         '令牌需有议题写入权限，保存在 Windows 凭据管理器中。'), translate=False)
    if _observer is None or _observer.poll() is not None:
        col.label(text=label('Observer unavailable', '本次会话未启动崩溃监测'), icon='ERROR', translate=False)
    if not bpy.app.online_access:
        col.label(text=label('Offline. Authorized reports will wait.', '已禁用联网，已授权的报告将等待联网。'),
                  translate=False)
    row = col.row(align=True)
    row.operator('wm.axismeld_crash_reports', text=label('Local Reports', '打开本地报告'), translate=False,
                 icon='FILE_FOLDER').action = 'OPEN'
    button = row.row(align=True)
    button.enabled = can_revoke or bpy.app.online_access
    title = label('Stop and Remove Token', '停用并移除令牌') if can_revoke else label(
        'Authorize Public Reports', '授权自动公开提交')
    button.operator('wm.axismeld_crash_reports', text=title, translate=False,
                    icon='LOCKED' if can_revoke else 'URL').action = 'DISABLE' if can_revoke else 'ENABLE'


classes = (WM_OT_axismeld_crash_reports,)
