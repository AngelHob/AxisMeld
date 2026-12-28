# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A native workspace operation must never remove a hidden project workspace."""
import json
from pathlib import Path
import sys

import bmesh
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import axismeld_020_profiles as profiles
from axismeld_020_profiles import ctx, layout, viewport


def axis_screens():
    return {ws.session_uid: sorted(screen.session_uid for screen in ws.screens)
            for ws in bpy.data.workspaces if layout._tagged(ws)}


def weld_context(window, allowed):
    with viewport(window):
        assert ctx.mode == 'EDIT_MESH' and ctx.edit_object.data.total_edge_sel == 2
        ctx.space_data.shading.show_xray = False
        assert bpy.ops.mesh.axismeld_target_weld.poll() == allowed
        assert bpy.ops.mesh.axismeld_merge_border_edges.poll() == allowed
        assert bpy.ops.view3d.axismeld_hotbox.poll() == allowed


def suite():
    yield .65
    window, = [w for w in ctx.window_manager.windows if not w.parent]
    profiles.assert_mode(window, False)
    ctx.preferences.use_preferences_save = False
    ctx.preferences.view.show_splash = False
    with viewport(window):
        assert bpy.ops.mesh.primitive_plane_add() == {'FINISHED'}
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert bpy.ops.mesh.select_mode(type='EDGE') == {'FINISHED'}
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        mesh = ctx.edit_object.data
        bm = bmesh.from_edit_mesh(mesh)
        for edge in bm.edges:
            if edge.verts[0].co.x == edge.verts[1].co.x:
                edge.select_set(True)
        bmesh.update_edit_mesh(mesh)
    yield .2
    weld_context(window, True)
    yield from profiles.open_preferences(window)
    hidden = axis_screens()
    origin = window.workspace
    assert hidden and origin.session_uid in hidden
    yield from profiles.switch(window, True)
    assert axis_screens() == hidden, (hidden, axis_screens())
    weld_context(window, False)
    active = window.workspace
    active.name = 'Maya Native'
    window.workspace = origin
    yield .35
    assert window.workspace == active
    native_count = len(bpy.data.workspaces) - len(hidden)
    assert native_count > 1
    with viewport(window):
        assert bpy.ops.workspace.delete_all_others('EXEC_DEFAULT', False) == {'FINISHED'}
    yield .5
    assert len(bpy.data.workspaces) == len(hidden) + 1
    assert axis_screens() == hidden, (hidden, axis_screens())
    with viewport(window):
        assert not bpy.ops.workspace.delete.poll()
        assert not bpy.ops.workspace.delete_all_others.poll()
    yield from profiles.switch(window, False)
    assert window.workspace == origin
    weld_context(window, True)
    assert axis_screens() == hidden, (hidden, axis_screens())
    profiles.trace('native-deletion-preserved-axis', removed=native_count - 1, kept=len(hidden))
    (profiles.root / 'profiles.json').write_text(json.dumps(profiles.observed, indent=2), encoding='utf-8')


if __name__ == '__main__':
    profiles.steps = suite()
    bpy.app.timers.register(profiles.tick, first_interval=.8, persistent=True)
