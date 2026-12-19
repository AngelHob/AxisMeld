# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 private window runner: Animation Editors opens a separate Video Sequencer."""

import bpy

from axismeld import hotbox_runtime, menubar_actions
from axismeld_r5_animation_cases import _windows
from bl_ui import space_axismeld_menubar as bar


def _sequencer(api):
    ctx, win = bpy.context, api['win']
    manager = ctx.window_manager
    parent = 'maya.common.windows.animation_editors'
    identifier, command = parent + '.camera_sequencer', 'editor.sequencer'
    before = {w.as_pointer() for w in manager.windows}

    def original():
        scene = win.scene
        sequences = scene.sequence_editor
        return (win.workspace.session_uid, win.screen.session_uid,
                tuple((a.as_pointer(), a.spaces.active.as_pointer(), a.ui_type) for a in win.screen.areas),
                scene.session_uid, scene.camera, scene.frame_current,
                tuple(s.as_pointer() for s in sequences.strips_all) if sequences else ())

    initial = original()
    with api['view']():
        assert menubar_actions.PANEL_BINDINGS[identifier, 'SequenceEditor'] == command
        main, = [n for n in bar._menu_nodes(ctx, parent) if n['id'] == identifier]
        assert main['kind'] == 'action' and main['action_key'] == command, main
        row, = [n for n in _windows(ctx)[parent] if n['id'] == identifier]
        assert row['command'] == command and row['enabled'] and not row['children'], row
        assert hotbox_runtime.dispatch(ctx, command) == {'FINISHED'}
    yield from api['wait'](10)
    child, = [w for w in manager.windows if w.as_pointer() not in before]
    assert child.screen != win.screen
    area, = child.screen.areas
    assert area.type == 'SEQUENCE_EDITOR'
    try:
        assert area.spaces.active.view_type == 'SEQUENCER_PREVIEW'
        assert child.scene == win.scene and original() == initial
        api['log']('R11_SEQUENCER', command, area.spaces.active.view_type)
    finally:
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with ctx.temp_override(window=child, area=area, region=region):
            assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from api['wait'](10)
    assert {w.as_pointer() for w in manager.windows} == before and original() == initial


def cases():
    return [('window_sequencer', _sequencer)]
