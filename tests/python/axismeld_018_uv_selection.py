# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private factory desktop with --enable-event-simulate. Optional -- --only=keys,undo."""
import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy

from axismeld.uv_editor import buttons, selection, shortcuts
from axismeld.uv_editor.geometry import maps
from axismeld.uv_editor.navigation import visible_bounds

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
GROUPS = ('keys', 'loops', 'convert', 'independent', 'sticky', 'undo')
RUN = next((arg.split('=', 1)[1].split(',') for arg in sys.argv if arg.startswith('--only=')), GROUPS)
assert RUN and set(RUN) <= set(GROUPS)
REPORT = dict(passed=False, requested=RUN, completed=[], checks={})


def save():
    (OUT / 'result.json').write_text(json.dumps(REPORT, indent=2), encoding='utf8')


def fixture():
    bpy.ops.object.select_all(action='DESELECT')
    for name in ('West', 'East'):
        data = bpy.data.meshes.new(name)
        data.from_pydata([(x, y, 0) for y in range(6) for x in range(8)], [],
                         [(i, i+1, i+9, i+8) for i in range(40) if i % 8 != 7])
        data.update()
        data.uv_layers.new(name='Active')
        data.uv_layers.new(name='Other')
        data.uv_layers.active_index = 0
        obj = bpy.data.objects.new(name, data)
        C.scene.collection.objects.link(obj)
        C.view_layer.objects.active = obj
        obj.select_set(True)
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    selection.select_mask(C, 'uv', 0)
    for m in maps(C):
        active, other = m.bm.loops.layers.uv.values()
        for f in m.faces:
            for l in f.loops:
                x, y, _ = l.vert.co
                l[active].uv = ((x + (f.index % 7 >= 5)) / 8, y / 8)
                l[other].uv = (2 + x / 10, 3 + y / 10)
                l[active].pin_uv = l.vert.index in {17, 18, 19}
                l[other].pin_uv = l.vert.index == 0
        m.faces[33].hide_set(True)
        m.update()
    assert len(maps(C)) == 2


def guard():
    return {m.obj.name: (m.obj.data.uv_layers.active_index, tuple(m.bm.loops.layers.uv.keys()),
                         [(f.index, f.hide, l.vert.index,
                           [(tuple(l[a].uv), l[a].pin_uv) for a in m.bm.loops.layers.uv.values()])
                          for f in m.bm.faces for l in f.loops]) for m in maps(C)}


def mesh_state():
    return {m.obj.name: (tuple(e.select for seq in (m.bm.verts, m.bm.edges, m.bm.faces) for e in seq),
                         [(f.index, f.uv_select, [(l.uv_select_vert, l.uv_select_edge) for l in f.loops])
                          for f in m.bm.faces if f.hide or not f.select]) for m in maps(C)}


def edge(l):
    return tuple(sorted(v.index for v in l.edge.verts))


def seed(mask, ids, *, independent=False, sticky='SHARED_LOCATION', empty_second=False):
    ts = C.tool_settings
    if independent:
        ts.use_uv_select_sync = False
        ts.mesh_select_mode = (False, False, True)
        assert bpy.ops.mesh.select_all(action='DESELECT') == DONE
        for m in maps(C):
            for f in m.bm.faces:
                if not f.hide and f.index != 32:
                    f.select_set(True)
            m.bm.select_flush_mode()
            m.update()
        ts.uv_select_mode = {'uv': 'VERTEX', 'edge': 'EDGE', 'face': 'FACE'}[mask]
        ts.uv_sticky_select_mode = sticky
    else:
        selection.select_mask(C, mask, 0)
    for m in maps(C):
        want = set() if empty_second and m.obj.name == 'East' else ids
        if mask == 'face':
            m.select(faces=[f for f in m.faces if f.index in want])
        elif mask == 'edge':
            m.select(edges=[l for l in m.loops if edge(l) in want])
        else:
            m.select(vertices=[l for l in m.loops if l.vert.index in want and l.face.index % 7 < 5])


def current(m):
    if m.mode == 'FACE':
        return {f.index for f in m.faces if m.face(f)}
    if m.mode == 'EDGE':
        return {edge(l) for l in m.loops if m.edge(l)}
    return {l.vert.index for l in m.selected}


def run(key, expect=DONE):
    result = shortcuts.run(C, key, direct=True)
    assert result == expect, (key, result)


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
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == DONE
    yield from range(20)
    win = next(w for w in C.window_manager.windows if w.parent == main)
    area = next(a for a in win.screen.areas if a.type == 'IMAGE_EDITOR')
    region = next(r for r in area.regions if r.type == 'WINDOW')

    def view():
        return C.temp_override(window=win, area=area, region=region)

    with view():
        fixture()
        before = guard()
    yield from range(9)
    with view():
        assert shortcuts.enabled(C)
        for key in ('grow', 'shrink', 'loop_grow', 'loop_shrink', 'to_edges', 'to_uv', 'direct_faces'):
            assert buttons.route(key) == ('uv.axismeld_uv_command', dict(action=key, value=0)), buttons.route(key)
        km = C.window_manager.keyconfigs.user.keymaps['UV Editor']
        REPORT['native'] = [(i.idname, i.type, i.value) for i in km.keymap_items
                            if i.active and i.idname in {'uv.select_more', 'uv.select_less'}]
        left, bottom, right, top = visible_bounds(C)
        mouse = dict(x=region.x + int((left + right)/2), y=region.y + int((bottom + top)/2))

    def send(key, *, ctrl=False, shift=True):
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', **mouse)
        yield from range(3)
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type=key, value=value, ctrl=ctrl, shift=shift, **mouse)
            yield from range(4)

    def check(label, mode, expected, *, sync=True, empty_second=False):
        ts = C.tool_settings
        actual = {m.obj.name: sorted(current(m)) for m in maps(C)}
        REPORT['checks'][label] = actual
        save()
        assert ts.use_uv_select_sync == sync and buttons.active_mask(ts) == mode, (label, buttons.active_mask(ts))
        assert actual == {'West': sorted(expected), 'East': [] if empty_second else sorted(expected)}, (label, actual)
        assert guard() == before, label

    square = {i + j*8 for i in range(1, 4) for j in range(1, 4)}
    for group in RUN:
        REPORT['running'] = group
        save()
        if group == 'keys':
            with view():
                seed('uv', {18})
            yield from send('PERIOD')
            with view():
                check('grow_key', 'uv', square)
            yield from send('COMMA')
            with view():
                check('shrink_key', 'uv', {18})
                seed('uv', {18, 19})
            yield from send('PERIOD', ctrl=True)
            with view():
                check('along_key', 'uv', {17, 18, 19, 20})
            yield from send('COMMA', ctrl=True)
            with view():
                check('shrink_along_key', 'uv', {18, 19})
                seed('edge', {(18, 19)})
            yield from send('F12', ctrl=True, shift=False)
            with view():
                check('convert_key', 'uv', {18, 19})
        if group == 'loops':
            with view():
                seed('uv', {18})
                run('loop_grow', {'CANCELLED'})
                check('no_direction', 'uv', {18})
                seed('edge', {(18, 19)}, empty_second=True)
                run('loop_grow')
                check('edge_loop', 'edge', {(17, 18), (18, 19), (19, 20)}, empty_second=True)
                run('loop_shrink')
                check('edge_tips', 'edge', {(18, 19)}, empty_second=True)
                seed('face', {15, 16})
                run('loop_grow')
                check('face_strip', 'face', {14, 15, 16, 17})
                run('loop_shrink')
                check('face_tips', 'face', {15, 16})
                seed('face', {16})
                run('grow')
                check('face_grow', 'face', {8, 9, 10, 15, 16, 17, 22, 23, 24})
                run('shrink')
                check('face_shrink', 'face', {16})
                seed('uv', {21})
                run('grow')
                check('cut', 'uv', {12, 13, 20, 21, 28, 29})
                assert all(l.face.index % 7 < 5 for m in maps(C) for l in m.selected)
                seed('vertex', {21})
                run('grow')
                check('shared_mesh_vertex', 'vertex', {12, 13, 14, 20, 21, 22, 28, 29, 30})
        if group == 'convert':
            with view():
                seed('edge', {(18, 19)})
                run('to_edges')
                check('edges_identity', 'edge', {(18, 19)})
                run('to_faces')
                check('connected_faces', 'face', {9, 16})
                run('to_faces')
                check('faces_identity', 'face', {9, 16})
                seed('uv', {18, 19})
                run('contained_edges')
                check('both_endpoints', 'edge', {(18, 19)})
                run('direct_faces')
                check('direct_faces', 'face', {9, 16})
                seed('edge', {(18, 19), (19, 27), (26, 27), (18, 26)})
                run('contained')
                check('closed_face', 'face', {16})
                seed('uv', {18})
                run('to_edges')
                check('one_endpoint', 'edge', {(10, 18), (17, 18), (18, 19), (18, 26)})
        if group == 'independent':
            with view():
                seed('uv', {18, 19}, independent=True)
                old = mesh_state()
                for key, mask, want in (
                    ('loop_grow', 'uv', {17, 18, 19, 20}), ('loop_shrink', 'uv', {18, 19}),
                    ('contained_edges', 'edge', {(18, 19)}), ('direct_faces', 'face', {9, 16}),
                    ('to_uv', 'uv', {10, 11, 18, 19, 26, 27}),
                ):
                    run(key)
                    check('off_' + key, mask, want, sync=False)
                    assert mesh_state() == old, key
                seed('face', {25}, independent=True)
                old = mesh_state()
                run('grow')
                check('off_unselected_face', 'face', {17, 18, 24, 25, 31}, sync=False)
                assert mesh_state() == old
        if group == 'sticky':
            with view():
                seed('uv', set(), independent=True, sticky='DISABLED')
                for m in maps(C):
                    m.select(vertices=[l for l in m.loops if l.vert.index == 18 and l.face.index == 16])
                old = mesh_state()
                run('grow')
                check('single_corner', 'uv', {18, 19, 26, 27}, sync=False)
                assert all(len(m.selected) == 4 for m in maps(C))
                run('to_edges')
                check('corner_sides', 'edge', {(18, 19), (19, 27), (26, 27), (18, 26)}, sync=False)
                assert all(sum(m.edge(l) for l in m.loops) == 4 for m in maps(C))
                assert C.tool_settings.uv_sticky_select_mode == 'DISABLED' and mesh_state() == old
        if group == 'undo':
            with view():
                seed('uv', {18, 19}, independent=True)
                old = mesh_state()
                assert bpy.ops.ed.undo_push(message='Before UV conversion') == DONE
                run('contained_edges')
                check('before_undo', 'edge', {(18, 19)}, sync=False)
                assert bpy.ops.ed.undo() == DONE
            yield from range(8)
            with view():
                check('undo', 'uv', {18, 19}, sync=False)
                assert mesh_state() == old
                assert bpy.ops.ed.redo() == DONE
            yield from range(8)
            with view():
                check('redo', 'edge', {(18, 19)}, sync=False)
                assert mesh_state() == old
        REPORT['completed'].append(group)
        print('UV_SELECTION_018_PASS', group, flush=True)
        save()
        yield from range(3)
    REPORT['passed'] = True
    REPORT.pop('running')
    save()
    print('AXISMELD_018_UV_SELECTION_PASS', flush=True)


def tick():
    try:
        next(steps)
        return .03
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        REPORT['failure'] = traceback.format_exc()
        save()
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


steps = suite()
bpy.app.timers.register(tick, first_interval=1.)
