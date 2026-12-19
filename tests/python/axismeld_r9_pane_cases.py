# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 private window: switch to the native Video Sequencer and return."""

import bpy
from axismeld import hotbox_runtime
from axismeld_r5_panel_cases import _row, _switch


def _sequencer(api):
    win = api['win']
    area, _ = api['loc']()
    origin = area.spaces.active.as_pointer()
    workspace = win.workspace
    lock = 'axismeld_layout_locked'
    saved = workspace.get(lock)
    command = 'panel.camera_sequencer'
    previous = next((s for s in area.spaces if s.type == 'SEQUENCE_EDITOR'), None)
    view_type = previous.view_type if previous else 'SEQUENCER'
    identity = previous.as_pointer() if previous else None

    def state():
        scene = win.scene
        editor = scene.sequence_editor
        return (scene.camera, scene.frame_current,
                tuple(s.as_pointer() for s in editor.strips_all) if editor else (),
                {a.as_pointer(): a.ui_type for a in win.screen.areas if a != area},
                {w.as_pointer() for w in bpy.context.window_manager.windows})

    before = state()
    try:
        workspace[lock] = 1
        with api['view']():
            _row(command, False)
            assert hotbox_runtime.dispatch(bpy.context, command) == {'CANCELLED'}
        assert area.spaces.active.as_pointer() == origin
        workspace[lock] = 0
        for step in range(2):
            with api['view']():
                _row(command, True)
                assert hotbox_runtime.dispatch(bpy.context, command) == {'FINISHED'}
            yield from api['wait'](8)
            assert area.type == 'SEQUENCE_EDITOR' and area.axismeld_has_view3d_history
            page = area.spaces.active
            if identity is None:
                identity = page.as_pointer()
            assert page.as_pointer() == identity
            assert page.view_type == (view_type if not step else 'PREVIEW')
            if not step:
                page.view_type = 'PREVIEW'
                yield from api['wait'](5)
            else:
                page.view_type = view_type
            _switch(win, area, 'VIEW_3D')
            yield from api['wait'](6)
            assert area.spaces.active.as_pointer() == origin and not area.axismeld_has_view3d_history
            assert state() == before
        api['log']('R9_SEQUENCER', origin, identity, view_type)
    finally:
        try:
            for page in area.spaces:
                if page.type == 'SEQUENCE_EDITOR' and page.as_pointer() == identity:
                    if page.view_type != view_type:
                        page.view_type = view_type
                    break
            if area.type == 'SEQUENCE_EDITOR' and area.axismeld_has_view3d_history:
                _switch(win, area, 'VIEW_3D')
        finally:
            if saved is not None:
                workspace[lock] = saved
            elif lock in workspace:
                del workspace[lock]
    yield from api['wait'](6)


def cases():
    return [('panel_sequencer', _sequencer)]
