# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private desktop, --factory-startup --offline-mode --enable-event-simulate [-- --only=ring,undo]."""
import json
import os
from pathlib import Path
import sys
import traceback

import bpy

from axismeld.uv_editor import buttons, marking, selection, shortcuts
from axismeld.uv_editor.geometry import maps
from axismeld.uv_editor.navigation import visible_bounds
from axismeld.workflows import uv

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
GROUPS = ('shell', 'border', 'independent', 'sticky', 'ring', 'undo')
RUN = next((arg.split('=', 1)[1].split(',') for arg in sys.argv if arg.startswith('--only=')), GROUPS)
assert RUN and set(RUN) <= set(GROUPS)
REPORT = dict(passed=False, requested=RUN, completed=[], checks={})

LEFT = {i for i in range(35) if i % 7 < 5 and i != 16}
POINTS = {y * 8 + x for y in range(6) for x in range(6)}
BORDER = {i for i in POINTS if i % 8 in {0, 5} or i // 8 in {0, 5}} | {18, 19, 26, 27}


def save():
    (OUT / 'result.json').write_text(json.dumps(REPORT, indent=2), encoding='utf8')


def fixture():
    bpy.ops.object.select_all(action='DESELECT')
    for name in ('First', 'Second'):
        data = bpy.data.meshes.new(name)
        verts = [(x, y, 0) for y in range(6) for x in range(8)]
        faces = [(i, i+1, i+9, i+8) for i in range(40) if i % 8 != 7]
        # An extra face shares just the UV at vertex 0. The grid has a UV
        # split at x=5, with the same mesh vertices on both sides.
        verts.extend([(-1, 0, 0), (-1, -1, 0), (0, -1, 0)])
        faces.append((0, 48, 49, 50))
        data.from_pydata(verts, [], faces)
        data.update()
        data.uv_layers.new(name='Primary')
        data.uv_layers.new(name='Untouched')
        data.uv_layers.active_index = 0
        ob = bpy.data.objects.new(name, data)
        C.scene.collection.objects.link(ob)
        C.view_layer.objects.active = ob
        ob.select_set(True)
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    selection.select_mask(C, 'uv', 0)
    for m in maps(C):
        a, b = m.bm.loops.layers.uv.values()
        for f in m.faces:
            for l in f.loops:
                x, y, _ = l.vert.co
                l[a].uv = ((x + (f.index % 7 >= 5)) / 8, y / 8)
                l[b].uv = (2+x/10, 3+y/10)
                l[a].pin_uv = l.vert.index in {0, 9, 18, 27}
                l[b].pin_uv = l.vert.index == 2
        m.faces[16].hide_set(True)
        m.update()
    assert len(maps(C)) == 2
    for m in maps(C):
        assert sorted(len(s) for s in m.shells) == [4, 40, 96]


def guard():
    return {m.obj.name: (m.obj.data.uv_layers.active_index, tuple(m.bm.loops.layers.uv.keys()),
                         [(f.index, f.hide, l.vert.index,
                           [(tuple(l[a].uv), l[a].pin_uv) for a in m.bm.loops.layers.uv.values()])
                          for f in m.bm.faces for l in f.loops]) for m in maps(C)}


def protected():
    return {m.obj.name: (tuple(e.select for seq in (m.bm.verts, m.bm.edges, m.bm.faces) for e in seq),
                         [(f.index, f.uv_select, [(l.uv_select_vert, l.uv_select_edge) for l in f.loops])
                          for f in m.bm.faces if f.hide or not f.select]) for m in maps(C)}


def seed(mask, *, independent=False, sticky='SHARED_LOCATION', first_only=False):
    ts = C.tool_settings
    if independent:
        ts.use_uv_select_sync = False
        ts.mesh_select_mode = (False, False, True)
        assert bpy.ops.mesh.select_all(action='DESELECT') == DONE
        modes = {}
        for m in maps(C):
            # ToolSettings updates the active edit mesh only. A vertex-mode
            # flush on the other object can fill the deliberately omitted
            # interior face from its four already-selected neighbours.
            modes[m.obj.name] = sorted(m.bm.select_mode)
            m.bm.select_mode = {'FACE'}
            for f in m.bm.faces:
                if not f.hide and f.index != 17:
                    f.select_set(True)
            m.bm.select_flush_mode()
            m.update()
        REPORT.setdefault('fixture_modes', []).append(modes)
        ts.uv_select_mode = {'uv': 'VERTEX', 'edge': 'EDGE', 'face': 'FACE'}[mask]
        ts.uv_sticky_select_mode = sticky
    else:
        selection.select_mask(C, mask, 0)
    for m in maps(C):
        if independent:
            shown = {f.index for f in m.faces}
            assert shown == set(range(36)) - {16, 17}, ('fixture', m.obj.name, shown)
        if first_only and m.obj.name == 'Second':
            m.select()
            continue
        f = next(f for f in m.faces if f.index == 8)
        if mask == 'face':
            m.select(faces=[f])
        elif mask == 'edge':
            m.select(edges=[f.loops[0]])
        else:
            m.select(vertices=[f.loops[0]])


def run(key, expect=DONE):
    status = shortcuts.run(C, key, direct=True)
    assert status == expect, (key, status)


def current(m):
    if m.mode == 'FACE':
        return {f.index for f in m.faces if m.face(f)}
    if m.mode == 'EDGE':
        return {tuple(sorted(v.index for v in l.edge.verts)) for l in m.loops if m.edge(l)}
    return {l.vert.index for l in m.selected}


def edge_set(faces, border=False):
    values = {}
    for f in faces:
        i = 8*(f//7) + f % 7
        for edge in ((i, i+1), (i+1, i+9), (i+8, i+9), (i, i+8)):
            values[edge] = values.get(edge, 0) + 1
    return {e for e, count in values.items() if not border or count == 1}


def choose_border(win, region, origin):
    draws = []
    original = marking._bpy.axismeld_uv_marking_draw

    def capture(*args):
        result = original(*args)
        draws.append(args)
        return result

    def send(kind, value, pos):
        win.event_simulate(type=kind, value=value, x=pos[0], y=pos[1], ctrl=True)

    def find(depth, label):
        for _ in range(35):
            yield
            for buttons_, _, centers, _, _, scale, _ in reversed(draws):
                if len(centers) != depth:
                    continue
                for box in buttons_:
                    if box[0] == label:
                        return region.x + round(box[1]*scale), region.y + round(box[2]*scale)
        raise AssertionError((depth, label, [b[0] for b in draws[-1][0]] if draws else []))

    marking._bpy.axismeld_uv_marking_draw = capture
    try:
        send('MOUSEMOVE', 'NOTHING', origin)
        yield from range(3)
        send('RIGHTMOUSE', 'PRESS', origin)
        pos = yield from find(1, marking._label(C, ':uvs'))
        send('MOUSEMOVE', 'NOTHING', pos)
        pos = yield from find(2, marking._label(C, 'shell_border_uv'))
        assert any(b[0] == marking._label(C, 'to_border') for b in draws[-1][0])
        send('MOUSEMOVE', 'NOTHING', pos)
        yield from range(4)
        assert any(b[0] == marking._label(C, 'shell_border_uv') and b[5] for b in draws[-1][0])
        send('RIGHTMOUSE', 'RELEASE', pos)
        yield from range(6)
        assert not marking._active
    finally:
        marking._bpy.axismeld_uv_marking_draw = original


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
        assert buttons.route('shell') == ('uv.axismeld_uv_command', {'action': 'shell'})
        assert uv.EDITOR_ACTIONS['shell'][3] == 'uv.select_linked'
    yield from range(9)

    def check(label, mode, expected, *, sync=True, first_only=False):
        ts = C.tool_settings
        actual = {m.obj.name: sorted(current(m)) for m in maps(C)}
        REPORT['checks'][label] = actual
        save()
        assert ts.use_uv_select_sync == sync and buttons.active_mask(ts) == mode, (label, buttons.active_mask(ts))
        assert actual == {'First': sorted(expected), 'Second': [] if first_only else sorted(expected)}, (label, actual)
        assert guard() == before, label
        if mode in {'uv', 'edge'} and ts.uv_sticky_select_mode != 'SHARED_VERTEX':
            for m in maps(C):
                assert not any(m.vertex(l) for l in m.loops if l.face.index % 7 >= 5), label

    for group in RUN:
        REPORT['running'] = group
        save()
        if group == 'shell':
            with view():
                for mask, expected in (('face', LEFT), ('edge', edge_set(LEFT)), ('uv', POINTS)):
                    seed(mask)
                    run('shell')
                    check('shared_point_' + mask, mask, expected)
                    run('shell', {'CANCELLED'})
                seed('face', first_only=True)
                run('shell')
                check('one_object', 'face', LEFT, first_only=True)
        if group == 'border':
            with view():
                seed('face')
                run('shell_border_uv')
                check('hole', 'uv', BORDER)
                run('shell_border_uv', {'CANCELLED'})
                seed('edge')
                run('to_border')
                check('legacy_edges', 'edge', edge_set(LEFT, border=True))
                seed('vertex')
                run('shell_border_uv')
                check('geometry_to_uv', 'uv', BORDER)
        if group == 'independent':
            with view():
                seed('face', independent=True)
                old = protected()
                run('shell')
                check('independent_faces', 'face', LEFT - {17}, sync=False)
                assert protected() == old
                run('shell_border_uv')
                check('independent_border', 'uv', BORDER | {20, 28}, sync=False)
                assert protected() == old
        if group == 'sticky':
            with view():
                seed('uv', independent=True, sticky='DISABLED')
                old = protected()
                run('shell')
                check('separate_corners', 'uv', POINTS, sync=False)
                assert all(all(l.face.index in LEFT for l in m.selected) for m in maps(C))
                assert C.tool_settings.uv_sticky_select_mode == 'DISABLED' and protected() == old
                seed('uv', independent=True, sticky='SHARED_VERTEX')
                old = protected()
                run('shell_border_uv', {'CANCELLED'})
                check('unrepresentable', 'uv', {9}, sync=False)
                assert C.tool_settings.uv_sticky_select_mode == 'SHARED_VERTEX' and protected() == old
        if group == 'ring':
            with view():
                seed('face')
                left, bottom, right, top = visible_bounds(C)
                origin = region.x + int((left + right)/2), region.y + int((bottom + top)/2)
            yield from choose_border(win, region, origin)
            with view():
                check('ring_border', 'uv', BORDER)
        if group == 'undo':
            with view():
                seed('face', independent=True)
                old = protected()
                assert bpy.ops.ed.undo_push(message='Before shell selection') == DONE
                run('shell')
                run('shell_border_uv')
                check('converted', 'uv', BORDER | {20, 28}, sync=False)
            for action, label, mode, expected in (
                    ('undo', 'undo_border', 'face', LEFT - {17}),
                    ('undo', 'undo_shell', 'face', {8}),
                    ('redo', 'redo_shell', 'face', LEFT - {17}),
                    ('redo', 'redo_border', 'uv', BORDER | {20, 28})):
                with view():
                    assert getattr(bpy.ops.ed, action)() == DONE
                yield from range(8)
                with view():
                    check(label, mode, expected, sync=False)
                    assert protected() == old
        REPORT['completed'].append(group)
        print('UV_019_PASS', group, flush=True)
        save()
        yield from range(3)
    REPORT['passed'] = True
    REPORT.pop('running')
    save()
    print('AXISMELD_019_UV_PASS', flush=True)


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
