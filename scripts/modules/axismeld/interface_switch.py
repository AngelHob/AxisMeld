# SPDX-FileCopyrightText: 2026 AxisMeld contributors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Coordinate one application-wide preference swap and asynchronous workspace notifiers."""
import time

import bpy

from . import uv_editor

# Workspaces use native notifiers. Multiple windows targeting one workspace are
# serialized by space_axismeld_layout, and restored screens may open other windows.
_POLL_SECONDS = .035
_TIMEOUT_SECONDS = 6
_request = None
last_error = ''


def _windows(context):
    return tuple(w for w in context.window_manager.windows if not w.parent and not w.screen.is_temporary)


def busy(context):
    from bl_ui import space_axismeld_workspaces as workspaces
    manager = context.window_manager
    if manager.is_interface_locked or bpy.app.is_job_running('RENDER') or workspaces.switch_pending():
        return True
    # Do not reload add-ons or invalidate keymaps while a modal tool owns a handler.
    return any(w.modal_operators for w in manager.windows)


def cancel():
    """Called on file load and script reload. No RNA references cross a file load."""
    global _request
    _request = None
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)


def request(context, native):
    global _request, last_error
    if _request is not None:
        if _request.started:
            return native == _request.native
        # Two clicks before the next event loop: only the last choice matters.
        cancel()
    if context.preferences.view.use_axismeld_blender_ui == native:
        return True
    if not _windows(context) or busy(context):
        return False
    last_error = ''
    _request = _Switch(native)
    bpy.app.timers.register(_tick)
    return True


def _swap(context, native, *, rollback=False):
    from . import hotkey_probe
    hotkey_probe.reset()
    if bpy.app.factory_startup:
        # An explicit factory diagnostic has no personal profile on disk.
        context.preferences.view.use_axismeld_blender_ui = native
    elif bpy.ops.wm.axismeld_profile('EXEC_DEFAULT', False, native=native, rollback=rollback) != {'FINISHED'}:
        raise RuntimeError('Could not activate the requested user preferences')
    if context.preferences.view.use_axismeld_blender_ui != native:
        raise RuntimeError('The active preference set did not change')
    if native:
        uv_editor.suspend_interface()


def _redraw(context):
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            area.tag_redraw()


class _Switch:
    def __init__(self, native):
        self.native = native
        self.started = False
        self.origins = {}
        self.keymap = ''
        self.deadline = 0.0

    def begin(self, context, layout, workspaces):
        windows = _windows(context)
        if not windows or busy(context) or layout._interface_pending:
            raise RuntimeError('Finish the active tool or workspace change first')
        self.origins = {w.as_pointer(): w.workspace.session_uid for w in windows}
        self.keymap = context.window_manager.keyconfigs.active.name
        if self.native:
            workspaces.save_session(context, strict=True)
        # Capture the live, possibly renamed screen, not the startup workspace.
        for window in windows:
            layout.remember_interface(window)
        self.started = True
        with context.temp_override(window=windows[0]):
            _swap(context, self.native)
            if not layout._apply_interface(context, switching=True):
                raise RuntimeError('Cannot activate the requested workspace or keymap')
        self.deadline = time.monotonic() + _TIMEOUT_SECONDS

    def finish(self, context, layout, workspaces):
        windows = _windows(context)
        if not windows:
            raise RuntimeError('No main window remains')
        if (layout._interface_pending or workspaces.switch_pending() or
                any(layout._tagged(w.workspace) == self.native for w in windows)):
            if time.monotonic() >= self.deadline:
                raise RuntimeError('A window did not switch to the requested workspace')
            return False
        active = context.window_manager.keyconfigs.active.name
        if ((active == layout.bar.PRESET_NAME) == self.native or
                context.preferences.view.use_axismeld_blender_ui != self.native):
            raise RuntimeError('Unexpected active key configuration or interface')
        if not bpy.app.factory_startup:
            with context.temp_override(window=windows[0]):
                if bpy.ops.wm.axismeld_profile('EXEC_DEFAULT', False, native=self.native,
                                               remember=True) != {'FINISHED'}:
                    raise RuntimeError('Could not remember the interface for the next session')
        for window in windows:
            layout.remember_interface(window)
        layout.quick.reset()
        layout.command.reset()
        _redraw(context)
        return True

    def rollback(self, context, layout):
        if not self.started:
            return
        layout._interface_pending.clear()
        windows = _windows(context)
        if not windows:
            return
        if context.preferences.view.use_axismeld_blender_ui == self.native:
            with context.temp_override(window=windows[0]):
                _swap(context, not self.native, rollback=True)
        if not layout._set_keymap(context, self.keymap):
            raise RuntimeError('Unable to restore the previous keymap')
        originals = {w.session_uid: w for w in bpy.data.workspaces}
        for window in windows:
            target = originals.get(self.origins.get(window.as_pointer()))
            if target and window.workspace != target:
                layout.queue_interface_window(window, target)
        _redraw(context)


def _tick():
    global _request, last_error
    from bl_ui import space_axismeld_layout as layout, space_axismeld_workspaces as workspaces
    context = bpy.context
    switch = _request
    if switch is None:
        return None
    try:
        if not switch.started:
            switch.begin(context, layout, workspaces)
            return _POLL_SECONDS
        if not switch.finish(context, layout, workspaces):
            return _POLL_SECONDS
    except Exception as error:
        # Timer callbacks no longer own an operator report list. Keep the error
        # both in the console and in a visible notification, including rollback failures.
        last_error = str(error)
        try:
            switch.rollback(context, layout)
        except Exception as rollback_error:
            last_error += f' (rollback: {rollback_error})'
        print('AxisMeld: interface switch failed:', last_error)
        windows = _windows(context)
        _request = None
        if windows:
            with context.temp_override(window=windows[0]):
                context.window_manager.popup_menu(
                    lambda menu, ctx: menu.layout.label(text=last_error, translate=False),
                    title=layout._t(context, 'Interface Switch', '界面切换'), icon='ERROR')
        return None
    _request = None
    return None
