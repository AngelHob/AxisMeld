# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private desktop. Optional -- --only=camera,frame,collapsed for an incremental retry."""
import json
import os
from pathlib import Path
import sys
import traceback
from types import SimpleNamespace

import bpy

from axismeld.uv_editor import options, planar_preview, shortcuts
from axismeld.uv_editor.geometry import maps

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
OUT = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve(strict=True)
assert __debug__ and bpy.app.factory_startup and not bpy.app.background and not bpy.app.online_access
assert not bpy.data.filepath and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert '--enable-event-simulate' in sys.argv
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True
DONE = {'FINISHED'}
APPLY = ('unitize', 'normal', 'best_plane', 'contour', 'camera')
OTHER = dict(settings='unitize', cancel='unitize', frame='camera', collapsed='camera',
             behind='camera', missing='camera', transform='contour', suspend='normal')
GROUPS = (*APPLY, *OTHER)
RUN = next((arg.split('=', 1)[1].split(',') for arg in sys.argv if arg.startswith('--only=')), GROUPS)
assert RUN and set(RUN) <= set(GROUPS)
REPORT = dict(passed=False, requested=RUN, completed=[], checks={})


def save():
    (OUT / 'result.json').write_text(json.dumps(REPORT, indent=2), encoding='utf8')


def fixture():
    bpy.ops.object.select_all(action='DESELECT')
    camera = bpy.data.objects.new('UV Test Camera', bpy.data.cameras.new('Lens'))
    C.scene.collection.objects.link(camera)
    C.scene.camera = camera
    camera.data.type = 'ORTHO'
    camera.data.ortho_scale = 4
    C.scene.render.resolution_x = C.scene.render.resolution_y = 512
    C.scene.render.pixel_aspect_x = C.scene.render.pixel_aspect_y = 1.
    me = bpy.data.meshes.new('UV Faces')
    me.from_pydata([(-2, -.5, 0), (2, -.5, 0), (2, .5, 0), (-2, .5, 0),
                    (4, 0, 0), (6, 0, 0), (5, 1, 0),
                    (7, 0, 0), (8, 0, 0), (9, 1, 0), (8, 2, 0), (7, 1, 0),
                    (-2, 1, 0), (2, 1, 0), (0, 2, 0)], [],
                   [(0, 1, 2, 3), (4, 5, 6), (7, 8, 9, 10, 11), (12, 13, 14)])
    me.update()
    me.uv_layers.new(name='Paint')
    me.uv_layers.new(name='Light')
    me.uv_layers.active_index = 0
    ob = bpy.data.objects.new('UV Plate', me)
    C.scene.collection.objects.link(ob)
    ob.select_set(True)
    C.view_layer.objects.active = ob
    C.tool_settings.use_uv_select_sync = True
    C.tool_settings.mesh_select_mode = (False, False, True)
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    m, = maps(C)
    m.faces[-1].hide_set(True)
    m.faces[0].edges[0].seam = True
    a, b = m.bm.loops.layers.uv.values()
    for face in m.bm.faces:
        for loop in face.loops:
            loop[a].uv = (-2, 3) if not face.hide else (9, -7)
            loop[a].pin_uv = loop.vert.index == 0
            loop[b].uv = (4, loop.vert.index)
    m.update()


def prepare(group, action):
    camera = bpy.data.objects['UV Test Camera']
    C.scene.camera = None if group == 'missing' else camera
    camera.location = (10 if group == 'collapsed' else 1, 0, -6 if group == 'behind' else 6)
    camera.data.shift_x = 0
    C.edit_object.scale.x = 1.
    C.view_layer.update()
    f = C.window_manager.axismeld_uv_fields
    f.project_turn = f.project_clip = f.planar_keep_ratio = f.unitize_square = False
    f.project_keep_ratio = True
    assert bpy.ops.mesh.select_all(action='DESELECT') == DONE
    m, = maps(C)
    for face in m.faces[:3 if action == 'unitize' else 1]:
        face.select_set(True)
    m.bm.uv_select_sync_valid = False
    m.update()


def state():
    m, = maps(C)
    a, b = m.bm.loops.layers.uv.values()
    assert a.name == 'Paint' and b.name == 'Light' and m.layer.name == a.name
    selected = [f for f in m.faces if m.face(f)]
    values = tuple(tuple(l[a].uv) for f in selected for l in f.loops)
    guard = (tuple((f.hide, f.select) for f in m.bm.faces),
             tuple((e.seam, e.select) for e in m.bm.edges),
             tuple((tuple(v.co), v.select) for v in m.bm.verts),
             tuple((l[a].pin_uv, tuple(l[b].uv), tuple(l[a].uv) if f not in selected else None)
                   for f in m.bm.faces for l in f.loops))
    return values, guard


def settings(owner):
    return tuple(getattr(owner, key) for key in (
        'project_keep_ratio', 'planar_keep_ratio', 'project_turn', 'project_clip', 'unitize_square'))


def inspect(op, group):
    p = op._preview
    if group in {'behind', 'missing'}:
        assert p.error and not p.lines and not p.arrow
        op.project_turn = True
        assert op.check(C) and p.error
        return ()
    initial = tuple(map(tuple, p.lines[::2]))
    arrow = p.arrow
    assert len(arrow) == 3 and len(initial) == (12 if op.action == 'unitize' else 4)
    if op.action == 'unitize':
        assert initial[6] == (.5, 1.)
        op.unitize_square = True
        assert op.check(C)
        assert tuple(map(tuple, p.lines[::2]))[4:] == (
            (0, 0), (1, 0), (1, 1), (0, 0), (1, 0), (1, .5), (1, 1), (0, 1))
    elif op.action == 'best_plane':
        op.planar_keep_ratio = True
    elif op.action == 'normal':
        op.project_keep_ratio = False
        assert op.check(C) and tuple(p.lines[0]) == (0, 0)
        op.project_keep_ratio = True
        assert op.check(C) and tuple(map(tuple, p.lines[::2])) == initial
    elif op.action == 'camera':
        if group != 'collapsed':
            assert initial[0] == (-.25, .375), initial
        op.project_clip = True
    op.project_turn = True
    assert op.check(C)
    if group == 'collapsed':
        assert p.error and not p.lines and not p.arrow
        return ()
    result = tuple(map(tuple, p.lines[::2]))
    assert p.arrow and p.arrow != arrow and not p.error
    if op.action in {'normal', 'best_plane'}:
        assert result == ((.625, 0), (.625, 1), (.375, 1), (.375, 0)), result
    elif op.action == 'camera':
        assert result == ((.625, 0), (.625, .75), (.375, .75), (.375, 0)), result
    else:
        assert result[:4] == ((1, 0), (1, 1), (0, 1), (0, 0)), result
    if op.action == 'unitize':
        assert result[4:7] == ((1, 0), (1, 1), (0, 1))
    return result


def suite():
    main, = C.window_manager.windows
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from range(10)
    if not main.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == DONE
        yield from range(24)
    area = max((a for a in main.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    with C.temp_override(window=main, area=area, region=region):
        fixture()
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == DONE
    yield from range(20)
    win = next(w for w in C.window_manager.windows if w.parent == main)
    uv = next(a for a in win.screen.areas if a.type == 'IMAGE_EDITOR')
    r = next(r for r in uv.regions if r.type == 'WINDOW')
    xy = dict(x=r.x + r.width // 2, y=r.y + r.height // 2)

    def editor():
        return C.temp_override(window=win, area=uv, region=r)

    owners = []
    original = planar_preview.Preview.update
    draw = planar_preview.draw

    def remember(self, context, owner):
        owners.append(owner)
        return original(self, context, owner)

    def trace(kind, coords, color):
        draw(kind, coords, color)
        drawn.add((C.area == uv, kind, len(coords)))

    win.event_simulate(type='MOUSEMOVE', value='NOTHING', **xy)
    yield from range(4)
    planar_preview.draw = trace
    try:
        for group in RUN:
            action = OTHER.get(group, group)
            REPORT['running'] = group
            save()
            drawn = set()
            with editor():
                prepare(group, action)
                if group in APPLY or group == 'settings':
                    assert bpy.ops.ed.undo_push(message='UV projection fixture') == DONE
                before, saved = state(), settings(C.window_manager.axismeld_uv_fields)
                planar_preview.Preview.update = remember
                try:
                    # Exercise the Shift branch, without requiring screen coordinates for each button.
                    result = options.UV_OT_axismeld_uv_button.invoke(
                        SimpleNamespace(action=action, value=0), C, SimpleNamespace(shift=True, ctrl=False))
                    assert result == {'RUNNING_MODAL'}, result
                finally:
                    planar_preview.Preview.update = original
                op = owners[0]
                owners.clear()
                preview = op._preview
                handle = preview.cleanup
                if group not in {'behind', 'missing'}:
                    assert handle.alive
            yield from range(7)
            with editor():
                if group not in {'behind', 'missing'}:
                    assert (True, 'LINES', 2 * len(before[0])) in drawn and (True, 'TRIS', 3) in drawn, drawn
                points = inspect(op, group)
                op.run_after = group != 'settings'
                expected = tuple(getattr(op, k) for k in options.SPECS[action])
                REPORT['checks'][group] = dict(points=points, draws=sorted(drawn), error=preview.error)
                assert state() == before and settings(C.window_manager.axismeld_uv_fields) == saved
                if group == 'frame':
                    C.scene.camera.data.shift_x = .125
                    C.view_layer.update()
                if group == 'transform':
                    C.edit_object.scale.x = 2.
                    C.view_layer.update()
                if group == 'suspend':
                    planar_preview.suspend()
                    assert not preview.lines and not handle.alive
                del op
            yield from range(4)
            for value in ('PRESS', 'RELEASE'):
                win.event_simulate(type='ESC' if group == 'cancel' else 'RET', value=value, **xy)
                yield from range(5)
            with editor():
                assert (not handle or not handle.alive) and not planar_preview._open
                assert not preview.lines and not preview.arrow and not preview.batches
                f = C.window_manager.axismeld_uv_fields
                if group in APPLY or group == 'settings':
                    assert tuple(getattr(f, k) for k in options.SPECS[action]) == expected
                    if group == 'settings':
                        assert state() == before
                        assert shortcuts.run(C, action, direct=True) == DONE
                    assert state() == (points, before[1]), (group, state(), points, before)
                    assert bpy.ops.ed.undo() == DONE
                else:
                    assert settings(f) == saved and state() == before
            if group in APPLY or group == 'settings':
                yield from range(8)
                with editor():
                    assert state() == before
            REPORT['completed'].append(group)
            print('UV_021_PASS', group, flush=True)
            save()
    finally:
        planar_preview.draw = draw
    REPORT.pop('running')
    REPORT['passed'] = True
    save()
    print('AXISMELD_021_UV_PROJECTION_PASS', flush=True)


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        REPORT['failure'] = traceback.format_exc()
        save()
        traceback.print_exc()
        sys.stderr.flush()
        bpy.ops.wm.quit_blender()
    return None


steps = suite()
bpy.app.timers.register(tick, first_interval=1.)
