# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private desktop, --factory-startup --offline-mode --enable-event-simulate [-- --only=cancel,source]."""
import json
import os
from pathlib import Path
import sys
import traceback

import bpy

from axismeld.uv_editor import options, planar_preview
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
GROUPS = ('cancel', 'source', 'degenerate', 'settings', 'undo')
RUN = next((arg.split('=', 1)[1].split(',') for arg in sys.argv if arg.startswith('--only=')), GROUPS)
assert RUN and set(RUN) <= set(GROUPS)
REPORT = dict(passed=False, requested=RUN, completed=[], draws=[], ranges={})


def save():
    (OUT / 'result.json').write_text(json.dumps(REPORT, indent=2), encoding='utf8')


def fixture():
    bpy.ops.object.select_all(action='DESELECT')
    me = bpy.data.meshes.new('Plate')
    me.from_pydata([(1, 3, 0), (5, 3, 0), (5, 4, 0), (1, 4, 0), (0, 5, 0)], [],
                   [(0, 1, 2, 3), (0, 3, 4)])
    me.update()
    me.uv_layers.new(name='Paint')
    me.uv_layers.new(name='Light')
    me.uv_layers.active_index = 0
    attr = me.attributes.new('FaceGroup', 'INT', 'FACE')
    attr.data[0].value, attr.data[1].value = 27, 91
    ob = bpy.data.objects.new('Plate', me)
    C.scene.collection.objects.link(ob)
    ob.select_set(True)
    C.view_layer.objects.active = ob
    ob.shape_key_add(name='Basis')
    ob.shape_key_add(name='Lift').data[2].co.z = 1.25
    ob.active_shape_key_index = 0
    C.tool_settings.use_uv_select_sync = True
    C.tool_settings.mesh_select_mode = (False, False, True)
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    assert bpy.ops.mesh.select_all(action='SELECT') == DONE
    m, = maps(C)
    m.faces[1].hide_set(True)
    m.faces[0].edges[0].seam = True
    a, b = m.bm.loops.layers.uv.values()
    for f in m.bm.faces:
        for loop in f.loops:
            loop[a].uv = (-2, 3) if not f.hide else (9, -7)
            loop[a].pin_uv = loop.vert.index == 0
            loop[b].uv = (4, loop.vert.index)
    m.bm.uv_select_sync_valid = False
    m.update()


def state():
    m, = maps(C)
    assert len(m.faces) == 1 and m.face(m.faces[0])
    a, b = m.bm.loops.layers.uv.values()
    group = m.bm.faces.layers.int['FaceGroup']
    lift = m.bm.verts.layers.shape['Lift']
    protected = (a.name, b.name, tuple((f.hide, f.select, f[group]) for f in m.bm.faces),
                 tuple((e.seam, e.select) for e in m.bm.edges),
                 tuple((tuple(v.co), tuple(v[lift]), v.select) for v in m.bm.verts),
                 tuple((l[a].pin_uv, tuple(l[b].uv), tuple(l[a].uv) if f.hide else None)
                       for f in m.bm.faces for l in f.loops))
    return tuple(tuple(l[a].uv) for l in m.faces[0].loops), protected


def fields():
    return C.window_manager.axismeld_uv_fields


def settings():
    return tuple(getattr(fields(), key) for key in options.SPECS['planar'])


def check(label, preview, expected):
    assert len(preview.lines) == 8, (label, preview.message)
    pts = tuple(tuple(p) for p in preview.lines[::2])
    assert tuple(tuple(p) for p in preview.lines[1::2]) == pts[1:] + pts[:1]
    box = tuple(min(d) for d in zip(*pts)) + tuple(max(d) for d in zip(*pts))
    REPORT['ranges'][label] = box
    assert box == expected, (label, box)
    return pts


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

    # Inspect the real open operator. Change its RNA values directly, then use window
    # events for cancel/apply. The draw spy records only successful viewport calls.
    owners = []
    original = planar_preview.Preview.update
    draw = planar_preview.draw

    def remember(self, context, owner):
        owners.append(owner)
        return original(self, context, owner)

    def trace(kind, coords, color):
        draw(kind, coords, color)
        REPORT['draws'].append([C.area == uv, len(coords)])

    win.event_simulate(type='MOUSEMOVE', value='NOTHING', **xy)
    yield from range(4)
    planar_preview.draw = trace
    try:
        for group in RUN:
            REPORT['running'] = group
            save()
            with editor():
                f = fields()
                f.mapping_axis, f.planar_keep_ratio, f.project_turn, f.project_clip = 'AUTO', False, False, False
                if group == 'undo':
                    assert bpy.ops.ed.undo_push(message='UV preview fixture') == DONE
                before, saved = state(), settings()
                draws = len(REPORT['draws'])
                planar_preview.Preview.update = remember
                try:
                    assert bpy.ops.uv.axismeld_uv_options('INVOKE_REGION_WIN', action='planar') == {'RUNNING_MODAL'}
                finally:
                    planar_preview.Preview.update = original
                assert owners
                op = owners[0]
                owners.clear()
                preview = op._preview
                handle = preview.cleanup
                assert handle.alive
                check('initial', preview, (0, 0, 1, 1))
            yield from range(8)
            with editor():
                assert len(REPORT['draws']) > draws, REPORT
                op.mapping_axis, op.planar_keep_ratio = 'Z', True
                assert op.check(C)
                wide = check('wide', preview, (0, .375, 1, .625))
                op.project_turn = op.project_clip = True
                assert op.check(C)
                turned = check('turned', preview, (.375, 0, .625, 1))
                op.mapping_axis = 'Y'
                assert op.check(C) and preview.error and not preview.lines
                if group != 'degenerate':
                    op.mapping_axis, op.project_turn = 'Z', False
                    assert op.check(C) and check('restored', preview, (0, .375, 1, .625)) == wide
                    op.project_turn = True
                    assert op.check(C)
                op.run_after = group != 'settings'
                assert before == state() and settings() == saved
                if group == 'source':
                    m, = maps(C)
                    m.faces[0].loops[0][m.layer].uv = (-1, 3)
                    m.update()
                    before = state()
                    del m
                del op
            yield from range(5)
            for value in ('PRESS', 'RELEASE'):
                win.event_simulate(type='ESC' if group == 'cancel' else 'RET', value=value, **xy)
                yield from range(5)
            with editor():
                assert not handle.alive and not preview.lines and not preview.batches
                assert settings() == (('Z', True, True, True) if group in {'settings', 'undo'} else saved)
                assert state() == ((turned, before[1]) if group == 'undo' else before), (group, state(), before)
                if group == 'undo':
                    assert bpy.ops.ed.undo() == DONE
            if group == 'undo':
                yield from range(8)
                with editor():
                    assert state() == before
            REPORT['completed'].append(group)
            print('PLANAR_020_PASS', group, flush=True)
            save()
    finally:
        planar_preview.draw = draw
    assert REPORT['draws'] and all(ok and n == 8 for ok, n in REPORT['draws'])
    REPORT.pop('running')
    REPORT['passed'] = True
    save()
    print('AXISMELD_020_UV_PLANAR_PASS', flush=True)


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
