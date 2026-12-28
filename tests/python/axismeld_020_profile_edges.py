# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Failure after swapping preferences and recovery with no ordinary workspace."""
import json
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import axismeld_020_profiles as profiles
from axismeld import interface_switch
from bl_ui import space_axismeld_layout as layout


def rollback(window):
    # This failure is later than a malformed file: the target is already live.
    profiles.assert_mode(window, True, preset='Industry_Compatible')
    assert profiles.axis != profiles.legacy
    before = profiles.files(profiles.legacy)
    target = profiles.axis / 'userpref.blend'
    assert not target.exists()
    origin = window.workspace.session_uid
    applied = []
    original = layout._apply_interface

    def fail_after_swap(context, *, switching=False):
        if not switching:
            return original(context)
        applied.append((context.preferences.view.use_axismeld_blender_ui,
                        Path(bpy.utils.user_resource('CONFIG')).resolve()))
        context.preferences.filepaths.save_version = 7
        context.preferences.is_dirty = True
        return False

    layout._apply_interface = fail_after_swap
    try:
        with profiles.viewport(window):
            assert interface_switch.request(bpy.context, False)
        for _ in range(160):
            yield .08
            if interface_switch._request is None:
                break
    finally:
        layout._apply_interface = original
    assert applied == [(False, profiles.axis)], applied
    assert interface_switch.last_error == 'Cannot activate the requested workspace or keymap', (
        interface_switch.last_error)
    assert interface_switch._request is None and not layout._interface_pending
    profiles.assert_mode(window, True, preset='Industry_Compatible')
    assert window.workspace.session_uid == origin
    assert profiles.user_keys() == ['F19']
    assert bpy.context.preferences.filepaths.save_version == 17
    assert profiles.files(profiles.legacy) == before and not target.exists()
    profiles.trace('rollback-after-swap', targetWritten=False, originalKey=profiles.user_keys())


def tagged_only(window):
    profiles.assert_mode(window, False)
    original = window.workspace.session_uid
    before = {ws.session_uid for ws in bpy.data.workspaces}
    for ws in bpy.data.workspaces:
        ws['axismeld_maya_layout'] = 1
    assert all(layout._tagged(ws) for ws in bpy.data.workspaces)
    yield from profiles.open_preferences(window)
    yield from profiles.switch(window, True)
    assert window.workspace.session_uid not in before
    assert sum(not layout._tagged(ws) for ws in bpy.data.workspaces) == 1
    with profiles.viewport(window):
        assert not bpy.ops.workspace.delete.poll()
    yield from profiles.switch(window, False)
    assert window.workspace.session_uid == original
    assert before <= {ws.session_uid for ws in bpy.data.workspaces}
    profiles.trace('append-native-layout', preserved=len(before))


def suite():
    yield .7
    window, = (w for w in bpy.context.window_manager.windows if not w.parent)
    yield from {'rollback': rollback, 'tagged': tagged_only}[profiles.step](window)
    (profiles.root / 'profiles.json').write_text(json.dumps(profiles.observed, indent=2), encoding='utf-8')


if __name__ == '__main__':
    profiles.steps = suite()
    bpy.app.timers.register(profiles.tick, first_interval=.8, persistent=True)
