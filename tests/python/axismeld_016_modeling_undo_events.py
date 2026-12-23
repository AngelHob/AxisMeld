# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated factory desktop, exercise native edit-mode Undo and Redo."""
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_016_modeling import make

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)


def wait():
    for _ in range(5):
        yield


def snapshot():
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    bm.verts.index_update()
    return (tuple((tuple(v.co), v.select) for v in bm.verts),
            tuple(sorted((tuple(sorted(v.index for v in e.verts)), e.select) for e in bm.edges)),
            tuple((tuple(v.index for v in f.verts), f.select) for f in bm.faces))


def run():
    win, = C.window_manager.windows
    C.preferences.use_preferences_save = False
    C.preferences.view.show_splash = False
    C.preferences.edit.use_global_undo = True
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width*a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')

    def view():
        return C.temp_override(window=win, area=area, region=region)

    success = {'FINISHED'}
    for tool, params in (
        ('edge_smooth', dict(power=2, repeat=2)),
        ('straighten_vertices', dict(equidistant=True)),
        ('circle_vertices', dict(diameter=5, angle=2.8, priority=3)),
        ('select_loop_ring', dict(mode='LOOP', repeat=3, max_count=3)),
        ('select_loop_ring', dict(mode='RING', jump=1, reverse=True)),
    ):
        with view():
            if tool == 'select_loop_ring':
                bm = make([(i, j, 0) for j in range(9) for i in range(9)], faces=[
                    (i, i+1, i+10, i+9) for i in range(72) if i % 9 != 8])
                bpy.ops.mesh.select_mode(type='EDGE')
                bpy.ops.mesh.select_all(action='DESELECT')
                bm.edges.get((bm.verts[40], bm.verts[41])).select_set(True)
                bmesh.update_edit_mesh(C.edit_object.data, destructive=False)
            else:
                make([(i, .2*(i-3)**2, 0) for i in range(7)], [(i, i+1) for i in range(6)])
        yield from wait()
        with view():
            assert bpy.ops.ed.undo_push(message='Before ' + tool) == success
            before = snapshot()
            # Direct bpy calls suppress the operator's undo step unless explicitly requested.
            assert getattr(bpy.ops.mesh, 'axismeld_' + tool)('EXEC_DEFAULT', True, **params) == success, tool
            after = snapshot()
            assert before != after, tool
        yield from wait()
        with view():
            assert bpy.ops.ed.undo() == success
        yield from wait()
        with view():
            assert C.mode == 'EDIT_MESH', ('undo mode', tool, C.mode)
            assert before == snapshot(), ('undo', tool)
            assert bpy.ops.ed.redo() == success
        yield from wait()
        with view():
            assert after == snapshot(), ('redo', tool)
        print('undo_redo', tool, params, flush=True)
    print('AXISMELD_016_MODELING_UNDO_PASS', flush=True)


steps = run()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1)
