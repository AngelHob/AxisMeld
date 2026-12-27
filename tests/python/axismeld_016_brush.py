# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Real UV editor strokes. Run with event simulation on a private factory desktop."""

import json
import os
from pathlib import Path
import sys
import tempfile
import traceback

import bmesh
import bpy
from axismeld.uv_editor import brush


C = bpy.context
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert ART.is_relative_to(ROOT)
ART.mkdir(parents=True, exist_ok=True)
OUT = Path(tempfile.mkdtemp(prefix='brush016-', dir=ART))
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True
WIN, = C.window_manager.windows
AREA = max((a for a in WIN.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
XS = (0, 42, 96, 153, 201, 249, 282, 300)
DONE = {'FINISHED'}
RESULT = {}


def editor():
    return C.temp_override(window=WIN, area=AREA, region=next(r for r in AREA.regions if r.type == 'WINDOW'))


def wait(count=4):
    for _ in range(count):
        yield


def save():
    (OUT / 'result.json').write_text(json.dumps(RESULT, indent=2), encoding='utf8')


def fixture():
    # Three disconnected strips share the exact same UVs. Only the last is hidden.
    bpy.ops.object.select_all(action='DESELECT')
    me = bpy.data.meshes.new('UVStroke016')
    n = len(XS)
    positions = [(x, y, z) for z in range(3) for y in (0, 1) for x in range(n)]
    faces = [(i, i + 1, i + n + 1, i + n) for z in range(3)
             for i in range(2 * z * n, 2 * z * n + n - 1)]
    me.from_pydata(positions, [], faces)
    me.update()
    me.uv_layers.new(name='Editable')
    me.uv_layers.new(name='Untouched')
    me.uv_layers.active_index = 0
    ob = bpy.data.objects.new('UVStroke016', me)
    C.scene.collection.objects.link(ob)
    C.view_layer.objects.active = ob
    ob.select_set(True)
    C.tool_settings.use_uv_select_sync = False
    C.tool_settings.uv_select_mode = 'VERTEX'
    C.tool_settings.uv_sculpt_all_islands = False
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    assert bpy.ops.mesh.select_all(action='SELECT') == DONE
    return me


def setup_pixels(me):
    region = C.region
    assert region.width > 440 and region.height > 200, (region.width, region.height)
    x, y = (region.width - 300) // 2, region.height // 2
    bm = bmesh.from_edit_mesh(me)
    bm.verts.index_update()
    uv, other = (bm.loops.layers.uv[name] for name in ('Editable', 'Untouched'))
    pin = True
    for face in bm.faces:
        for loop in face.loops:
            z, row = divmod(loop.vert.index, 2 * len(XS))
            j, i = divmod(row, len(XS))
            loop[uv].uv = region.view2d.region_to_view(x + XS[i], y + 40 * j)
            loop[other].uv = (row / 40., z / 4.)
            loop[uv].pin_uv = pin and loop.vert.index == 1
            if loop[uv].pin_uv:
                pin = False
            loop.uv_select_vert = loop.uv_select_edge = True
        face.uv_select = True
        if z == 2:
            face.hide_set(True)
    bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)
    fields = C.window_manager.axismeld_uv_fields
    fields.brush_size, fields.brush_strength, fields.brush_falloff = 4, .5, 1.
    fields.brush_pin_border = False
    return x + region.x, y + region.y


def snapshot(me):
    bm = bmesh.from_edit_mesh(me)
    layers = bm.loops.layers.uv
    return [(loop.vert.index, tuple(loop[layers['Editable']].uv), tuple(loop[layers['Untouched']].uv),
             loop[layers['Editable']].pin_uv, f.hide) for f in bm.faces for loop in f.loops]


def restore(me, before):
    me.uv_layers.active_index = 0
    C.tool_settings.uv_sculpt_all_islands = False
    bm = bmesh.from_edit_mesh(me)
    uv = bm.loops.layers.uv['Editable']
    for loop, item in zip((loop for f in bm.faces for loop in f.loops), before, strict=True):
        loop[uv].uv = item[1]
        loop[uv].pin_uv = item[3]
    bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)
    assert snapshot(me) == before


def drag(me, start, key, count, variant='paint'):
    def event(kind, state, offset):
        WIN.event_simulate(type=kind, value=state, x=start[0] + offset, y=start[1])

    with editor():
        assert bpy.ops.uv.axismeld_uv_stroke('INVOKE_REGION_WIN', action=key) == {'RUNNING_MODAL'}
    event('MOUSEMOVE', 'NOTHING', 0)
    yield from wait(2)
    event('LEFTMOUSE', 'PRESS', 0)
    yield from wait(2)
    assert brush._active and brush.clear in bpy.app.handlers.load_pre
    before = snapshot(me)
    length = 0 if variant == 'pause' else 300
    for step in range(1, count + 1):
        event('MOUSEMOVE', 'NOTHING', length * step // count)
        if variant != 'cancel':
            yield from wait(1)
    assert snapshot(me) == before, 'preview wrote to live UV data'
    assert brush._active
    if variant == 'cancel':
        event('ESC', 'PRESS', 300)
        event('ESC', 'RELEASE', 300)
    elif variant == 'switch':
        me.uv_layers.active_index = 1
        assert me.uv_layers.active.name == 'Untouched'
    elif variant == 'repin':
        bm = bmesh.from_edit_mesh(me)
        pinned = next(l for f in bm.faces for l in f.loops if l.vert.index == 2)
        pinned[bm.loops.layers.uv.active].pin_uv = True
        bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)
        del bm, pinned
    event('LEFTMOUSE', 'RELEASE', length)
    for _ in range(80):
        yield
        if not brush._active:
            break
    yield from wait(2)
    assert not brush._active and brush.clear not in bpy.app.handlers.load_pre
    assert not any(op.bl_idname == 'UV_OT_axismeld_uv_stroke' for op in WIN.modal_operators)
    return snapshot(me)


def verify(before, after, *, all_shells=False):
    moved = set()
    values = {}
    for a, b in zip(before, after, strict=True):
        assert a[0] == b[0] and a[2:] == b[2:], (a, b)
        index = b[0]
        assert values.setdefault(index, b[1]) == b[1], ('split welded point', index)
        if a != b:
            moved.add(index)
    wanted = {0, 2, 3, 4, 5, 6, 7}
    if all_shells:
        wanted.update(range(2 * len(XS), 3 * len(XS)))
    assert moved == wanted, (moved, wanted)
    return sorted(moved)


def run():
    print('BRUSH016_OUTPUT', OUT, flush=True)
    C.preferences.view.use_axismeld_blender_ui = False
    C.workspace['axismeld_maya_layout'] = 1
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    with editor():
        me = fixture()
    AREA.ui_type = 'UV'
    yield from wait(10)
    with editor():
        assert bpy.ops.image.view_all(fit_view=True) == DONE
    yield from wait(10)
    with editor():
        start = setup_pixels(me)
    yield from wait()
    before = snapshot(me)
    assert sum(item[3] for item in before) == 1 and any(item[4] for item in before)
    for key in ('smudge', 'smear'):
        expected = None
        for count in (1, 2, 100):
            with editor():
                restore(me, before)
            after = yield from drag(me, start, key, count)
            moved = verify(before, after)
            if expected is not None:
                assert expected == after, (key, count)
            expected = after
            RESULT[f'{key}.{count}'] = moved
            save()
    # A locally unbalanced strip should unfold once on press. Holding still must not reapply it.
    with editor():
        restore(me, before)
    once = yield from drag(me, start, 'unfold_tool', 0, 'pause')
    assert once != before and once[1:] == before[1:]
    with editor():
        restore(me, before)
    paused = yield from drag(me, start, 'unfold_tool', 16, 'pause')
    assert paused == once
    RESULT['pause'] = True
    save()
    for variant in ('all', 'cancel', 'switch', 'repin', 'restart'):
        with editor():
            restore(me, before)
            C.tool_settings.uv_sculpt_all_islands = variant == 'all'
        after = yield from drag(me, start, 'smudge', 1, variant)
        if variant in {'all', 'restart'}:
            verify(before, after, all_shells=variant == 'all')
        elif variant == 'repin':
            assert sum(row[3] for row in after) == 2
            assert [row[:3] for row in after] == [row[:3] for row in before]
        else:
            assert after == before, variant
        RESULT[variant] = True
        save()
    print('AXISMELD_016_BRUSH_PASS', flush=True)


def tick():
    try:
        next(steps)
        return .02
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        RESULT['failure'] = traceback.format_exc()
        save()
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


steps = run()
bpy.app.timers.register(tick, first_interval=1.)
