# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native UV Grab. AXISMELD_016_GRAB_CASES selects comma-separated cases on a private desktop."""

import json
import os
from pathlib import Path
import sys
import tempfile
import traceback

import bmesh
import bpy


C = bpy.context
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert ART.is_relative_to(ROOT)
ART.mkdir(parents=True, exist_ok=True)
OUT = Path(tempfile.mkdtemp(prefix='grab016-', dir=ART))
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True
WIN, = C.window_manager.windows
AREA = max((a for a in WIN.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
DONE = {'FINISHED'}
CANCEL = {'esc': 'ESC', 'right': 'RIGHTMOUSE', 'deactivate': 'WINDOW_DEACTIVATE'}
CASES = ('commit', 'border', 'islands', *CANCEL, 'switch', 'live', 'compat')
RESULT = {'passed': [], 'samples': {}}
XS = (-96, -20, 0, 22, 108)
YS = (-24, 0, 24)
SIZE = len(XS) * len(YS)
# Local vertex IDs in the middle row. The final cursor lands on FAR.
PIN_LAST, CENTER, PIN_FIRST, FAR = 6, 7, 8, 9


def cases():
    groups = {'options': {'border', 'islands'}, 'cancel': set(CANCEL), 'all': set(CASES)}
    names = set()
    for token in os.environ.get('AXISMELD_016_GRAB_CASES', 'all').split(','):
        token = token.strip()
        names.update(groups.get(token, {token}))
    assert names and names <= set(CASES), names
    return [case for case in CASES if case in names]


def save():
    (OUT / 'result.json').write_text(json.dumps(RESULT, indent=2), encoding='utf8')


def editor():
    return C.temp_override(window=WIN, area=AREA, region=next(r for r in AREA.regions if r.type == 'WINDOW'))


def wait(count=4):
    for _ in range(count):
        yield


def fixture():
    bpy.ops.object.select_all(action='DESELECT')
    me = bpy.data.meshes.new('Grab016')
    n = len(XS)
    positions = [(x, y, z) for z in range(3) for y in range(len(YS)) for x in range(n)]
    faces = [(i, i + 1, i + n + 1, i + n) for i in range(len(positions))
             if i % n < n - 1 and i % SIZE < SIZE - n]
    me.from_pydata(positions, [], faces)
    me.update()
    me.uv_layers.new(name='Editable')
    me.uv_layers.new(name='Untouched')
    me.uv_layers.active_index = 0
    ob = bpy.data.objects.new('Grab016', me)
    C.scene.collection.objects.link(ob)
    C.view_layer.objects.active = ob
    ob.select_set(True)
    C.tool_settings.use_uv_select_sync = True
    C.tool_settings.use_uv_select_island = False
    C.tool_settings.uv_sticky_select_mode = 'SHARED_LOCATION'
    C.tool_settings.mesh_select_mode = (True, False, False)
    C.view_layer.update()
    # A script-created object needs a global undo state before any edit-mode snapshots.
    assert bpy.ops.ed.undo_push(message='UV grab test object') == DONE
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    assert bpy.ops.mesh.select_all(action='SELECT') == DONE


def reset(case):
    ts = C.tool_settings
    C.space_data.uv_editor.use_live_unwrap = False
    C.edit_object.data.uv_layers.active_index = 0
    ts.uv_sculpt_all_islands = case == 'islands'
    ts.uv_sculpt_lock_borders = case == 'border'
    ts.uv_sculpt.size = 96
    ts.uv_sculpt.strength = .5
    ts.uv_sculpt.curve_distance_falloff_preset = 'LIN'
    region = C.region
    x, y = region.width // 2, region.height // 2
    assert x > 160 and y > 100
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    bm.verts.index_update()
    active, other = (bm.loops.layers.uv[k] for k in ('Editable', 'Untouched'))
    corners = {PIN_FIRST: [], PIN_LAST: []}
    for face in bm.faces:
        for loop in face.loops:
            i = loop.vert.index
            shell, local = divmod(i, SIZE)
            row, col = divmod(local, len(XS))
            loop[active].uv = region.view2d.region_to_view(x + XS[col] + 8 * shell, y + YS[row])
            loop[active].pin_uv = False
            loop[other].uv = (local / 20., shell / 4.)
            loop.uv_select_vert = loop.uv_select_edge = True
            if i in corners:
                corners[i].append(loop)
        face.uv_select = True
        if shell == 2:
            face.hide_set(True)
    assert all(len(loops) == 4 for loops in corners.values())
    corners[PIN_FIRST][0][active].pin_uv = True
    corners[PIN_LAST][-1][active].pin_uv = True
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)
    assert bpy.ops.ed.undo_push(message='Before native UV Grab ' + case) == DONE
    return x + region.x, y + region.y


def read(bm):
    # The wrapper is acquired before pressing the mouse. No from_edit_mesh call while native owns it.
    assert bm.is_valid
    active, other = (bm.loops.layers.uv[k] for k in ('Editable', 'Untouched'))
    assert bm.loops.layers.uv.active.name == 'Editable'
    return tuple((loop.vert.index, tuple(loop[active].uv), tuple(loop[other].uv),
                  loop[active].pin_uv, f.hide, f.select, loop.uv_select_vert, loop.uv_select_edge)
                 for f in bm.faces for loop in f.loops)


def running():
    return any(op.bl_idname == 'SCULPT_OT_uv_sculpt_grab' for op in WIN.modal_operators)


def verify(case, before, first, second):
    expected = {row * len(XS) + col for row in range(3) for col in (1, 2, 3)}
    if case == 'border':
        expected = {CENTER}
    if case == 'islands':
        expected.update({i + SIZE for i in expected})
    if case != 'compat':
        expected -= {PIN_FIRST, PIN_LAST}
    moved = {}
    for a, b, c in zip(before, first, second, strict=True):
        i = a[0]
        assert a[0] == b[0] == c[0] and a[2:] == b[2:] == c[2:], (a, b, c)
        if i not in expected:
            assert a == b == c, (case, 'unexpected change', i, a, b, c)
            continue
        dx, dx2 = b[1][0] - a[1][0], c[1][0] - a[1][0]
        assert dx > 1.e-6 and abs(dx2 - 2 * dx) < 2.e-6, (case, 'weight', i, dx, dx2)
        assert a[1][1] == b[1][1] == c[1][1], (case, 'off axis', i)
        assert moved.setdefault(i, dx2) == dx2, (case, 'split shared point', i)
    assert set(moved) == expected and FAR not in moved
    if case != 'border':
        assert 0 < moved[2] < moved[CENTER], (case, 'linear falloff', moved)
    return moved


def run(case):
    C.preferences.view.use_axismeld_blender_ui = case == 'compat'
    yield from wait()
    with editor():
        assert C.preferences.view.use_axismeld_blender_ui == (case == 'compat')
        assert C.workspace['axismeld_maya_layout'] == 1
        assert bpy.ops.wm.tool_set_by_id('EXEC_REGION_WIN', name='sculpt.uv_sculpt_grab',
                                         space_type='IMAGE_EDITOR') == DONE
    yield from wait()
    with editor():
        assert C.workspace.tools.from_space_image_mode('UV').idname == 'sculpt.uv_sculpt_grab'
        assert bpy.ops.sculpt.uv_sculpt_grab.poll()
        x, y = reset(case)
    yield from wait()

    def event(kind, value, offset=0):
        WIN.event_simulate(type=kind, value=value, x=x + offset, y=y)

    event('MOUSEMOVE', 'NOTHING')
    yield from wait()
    with editor():
        bm = bmesh.from_edit_mesh(C.edit_object.data)
        before = read(bm)
    assert [row[3] for row in before if row[0] == PIN_LAST] == [False, False, False, True]
    assert [row[3] for row in before if row[0] == PIN_FIRST] == [True, False, False, False]
    assert any(row[4] for row in before)
    if case == 'live':
        # The UV header normally suspends seam-based live unwrap at the next redraw.
        # Simulate a plug-in setting the option and invoking Grab in the same event.
        with editor():
            C.space_data.uv_editor.use_live_unwrap = True
            assert C.space_data.uv_editor.use_live_unwrap
            assert bpy.ops.sculpt.uv_sculpt_grab('INVOKE_REGION_WIN') == {'RUNNING_MODAL'}
    else:
        event('LEFTMOUSE', 'PRESS')
    yield from wait()
    assert running(), [op.bl_idname for op in WIN.modal_operators]
    event('MOUSEMOVE', 'NOTHING', 54)
    yield from wait()
    assert running()
    first = read(bm)
    event('MOUSEMOVE', 'NOTHING', 108)
    yield from wait()
    assert running()
    second = read(bm)
    # Dropping the wrapper removes CD_BM_ELEM_PYPTR, migrating loop CustomData
    # before release. A live solver must stop before touching its cached pointers.
    del bm
    if case in {'live', 'switch'}:
        assert any(a[1] != b[1] for a, b in zip(before, second))
        if case == 'switch':
            with editor():
                C.edit_object.data.uv_layers.active_index = 1
        event('MOUSEMOVE', 'NOTHING', 126)
        yield from wait()
        assert not running(), case
        event('LEFTMOUSE', 'RELEASE', 126)
        yield from wait()
        with editor():
            if case == 'switch':
                assert C.edit_object.data.uv_layers.active.name == 'Untouched'
                C.edit_object.data.uv_layers.active_index = 0
            assert read(bmesh.from_edit_mesh(C.edit_object.data)) == before, (case, 'not restored')
            C.space_data.uv_editor.use_live_unwrap = False
        return
    RESULT['samples'][case] = verify(case, before, first, second)
    save()
    if case in CANCEL:
        key = CANCEL[case]
        event(key, 'NOTHING' if case == 'deactivate' else 'PRESS', 108)
        yield from wait()
        assert not running(), (case, 'still modal')
        with editor():
            assert read(bmesh.from_edit_mesh(C.edit_object.data)) == before, (case, 'not restored')
        if case != 'deactivate':
            event(key, 'RELEASE', 108)
    event('LEFTMOUSE', 'RELEASE', 108)
    yield from wait()
    assert not running()
    with editor():
        after = read(bmesh.from_edit_mesh(C.edit_object.data))
        assert after == (before if case in CANCEL else second), (case, 'released')
        if case == 'commit':
            assert bpy.ops.ed.undo() == DONE
    if case == 'commit':
        yield from wait()
        with editor():
            assert C.mode == 'EDIT_MESH' and C.edit_object is not None, (C.mode, C.active_object)
            assert read(bmesh.from_edit_mesh(C.edit_object.data)) == before, 'single-step undo'


def suite():
    RESULT['selected'] = cases()
    print('GRAB016_OUTPUT', OUT, flush=True)
    C.preferences.view.use_axismeld_blender_ui = False
    C.workspace['axismeld_maya_layout'] = 1
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    with editor():
        fixture()
    AREA.ui_type = 'UV'
    yield from wait(10)
    with editor():
        assert bpy.ops.image.view_all(fit_view=True) == DONE
    yield from wait(10)
    for case in RESULT['selected']:
        RESULT['current'] = case
        save()
        print('GRAB016_CASE', case, flush=True)
        yield from run(case)
        RESULT['passed'].append(case)
        del RESULT['current']
        save()
    print('AXISMELD_016_GRAB_PASS', len(RESULT['passed']), flush=True)


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        RESULT['failure'] = traceback.format_exc()
        save()
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


steps = suite()
bpy.app.timers.register(tick, first_interval=1.)
