# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private desktop. Use --enable-event-simulate for modifiers, omit for GHOST doubles."""
import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy

from axismeld.uv_editor import buttons, selection
from axismeld.uv_editor.geometry import maps
from axismeld.uv_editor.navigation import visible_bounds

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
OUT = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve(strict=True)
assert __debug__ and bpy.app.factory_startup and not bpy.app.background and not bpy.app.online_access
assert not bpy.data.filepath and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True
SIM = '--enable-event-simulate' in sys.argv
PROFILE_ONLY = '--uv-profile' in sys.argv
EXTRA = PROFILE_ONLY or '--uv-extra' in sys.argv
assert not (SIM and EXTRA)
SKIP = {case for arg in sys.argv if arg.startswith('--uv-skip=') for case in arg.split('=', 1)[1].split(',')}
DONE = {'FINISHED'}
REPORT = dict(passed=False, driver='simulated-first-click-and-rebound-second' if SIM else 'ghost', checks={})


def save():
    (OUT / 'result.json').write_text(json.dumps(REPORT, indent=2), encoding='utf8')


def fixture():
    bpy.ops.object.select_all(action='DESELECT')
    data = bpy.data.meshes.new('Cut grid')
    verts = [(x, y, 0) for y in range(5) for x in range(7)]
    faces = [(i, i + 1, i + 8, i + 7) for i in range(28) if i % 7 < 6]
    if EXTRA:
        for i in range(8192):
            n = len(verts)
            verts.extend([(10+i, 0, 0), (11+i, 0, 0), (11+i, 1, 0), (10+i, 1, 0)])
            faces.append((n, n+1, n+2, n+3))
    data.from_pydata(verts, [], faces)
    data.update()
    data.uv_layers.new(name='Game')
    data.uv_layers.new(name='Untouched')
    data.uv_layers.active_index = 0
    obj = bpy.data.objects.new('Cut grid', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.objects.active = obj
    obj.select_set(True)
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    selection.select_mask(C, 'edge', 0)
    C.space_data.show_gizmo = False
    assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box', space_type='IMAGE_EDITOR') == DONE
    assert bpy.ops.image.view_all(fit_view=True) == DONE


def fingerprint():
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    return [(l.vert.index, f.hide, *(tuple(l[layer].uv) for layer in bm.loops.layers.uv.values()))
            for f in bm.faces for l in f.loops]


def selected():
    m, = maps(C)
    if m.mode == 'EDGE':
        return {tuple(sorted(v.index for v in l.edge.verts)) for l in m.loops if m.edge(l)}
    if m.mode == 'FACE':
        return {f.index for f in m.faces if m.face(f)}
    return {l.vert.index for l in m.selected}


def protected():
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    return (tuple(e.select for group in (bm.verts, bm.edges, bm.faces) for e in group),
            [(f.index, f.uv_select, [(l.uv_select_vert, l.uv_select_edge) for l in f.loops])
             for f in bm.faces if f.hide or not f.select])


def profile(xy):
    """Compare search + topology only on identical data. Excludes writes and UI."""
    from time import perf_counter
    from types import SimpleNamespace
    from axismeld.uv_editor import double_select as ds

    selection.select_mask(C, 'edge', 0)
    px, py = xy(2.5, 2)
    event = SimpleNamespace(mouse_region_x=px, mouse_region_y=py, ctrl=False, shift=False)
    status = bpy.ops.uv.select(location=C.region.view2d.region_to_view(px, py), deselect_all=True)
    assert 'FINISHED' in status and selected() == {(16, 17)}, (status, selected())
    timings = {'scan_all_ms': [], 'active_local_ms': []}
    for local in (True, False, False, True, True, False):
        start = perf_counter()
        m, = maps(C)
        event.ctrl = not local  # force the full screen scan without changing selection
        hit = ds._hit(C, event, [m])
        assert hit and hit[2] == local, (local, bool(hit), m.bm.select_history.active)
        loop = hit[1]
        if local:
            chosen = ds._target(m, loop, set(), False)
            assert not {'edges', 'shells', 'loops'} & vars(m).keys()
        else:
            shell = next(shell for shell in m.shells if loop in shell)
            faces = {l.face for l in shell}
            rows = ds.Rows((f, tuple(m.segment(l) for l in f.loops)) for f in faces)
            edges = rows.expand('EDGE', m.segment(loop))
            chosen = {l for l in shell if m.segment(l) in edges}
        timings['active_local_ms' if local else 'scan_all_ms'].append(round((perf_counter()-start)*1000, 3))
        assert {tuple(sorted(v.index for v in l.edge.verts)) for l in chosen} == {(i, i+1) for i in range(14, 19)}
    REPORT['profile'] = dict(faces=len(m.faces), **timings)
    save()


def independent(view, click, xy, before, main):
    with view():
        ts = C.tool_settings
        ts.use_uv_select_sync = False
        ts.mesh_select_mode = (False, False, True)
        ts.uv_sticky_select_mode = 'SHARED_LOCATION'
        # A gap in the selected faces splits the left shell. Other shells
        # remain available in Edit Mode but cannot participate in UV picking.
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(C.edit_object.data)
        for f in bm.faces:
            if f.index < 24 and f.index % 6 != 3:
                f.select_set(True)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)
        del bm, f
        ts.use_uv_select_island = True
        assert not bpy.ops.uv.axismeld_uv_double_select.poll()
        ts.use_uv_select_island = False
    yield from range(5)
    # Another UV header in the same scene must not reset the explicit choice.
    second = max((a for a in main.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    second.ui_type = 'UV'
    second.tag_redraw()
    yield from range(12)
    with view():
        assert main.scene == C.scene and second.ui_type == 'UV' and not ts.use_uv_select_sync
        REPORT['second_editor_respected_sync_off'] = True
    cases = (
        ('EDGE', 'SHARED_LOCATION', (1.5, 2), {(14, 15), (15, 16), (16, 17)}),
        ('FACE', 'SHARED_LOCATION', (.5, 1.5), {i for i in range(24) if i % 6 < 3}),
        ('VERTEX', 'DISABLED', (1, 2), {i for i in range(35) if i % 7 < 4}),
        ('EDGE', 'DISABLED', (3, .5), {(i, i+1) for i in (0, 1, 2, 28, 29, 30)}
         | {(i, i+7) for i in (0, 3, 7, 10, 14, 17, 21, 24)}),
    )
    assert SKIP <= {'independent_' + mode + '_' + sticky for mode, sticky, _, _ in cases}
    REPORT['skipped'] = sorted(SKIP)
    for mode, sticky, point, expect in cases:
        case = 'independent_' + mode + '_' + sticky
        if case in SKIP:
            continue
        with view():
            ts.uv_select_mode = mode
            ts.uv_sticky_select_mode = sticky
            maps(C)[0].select()
            assert bpy.ops.uv.axismeld_uv_double_select.poll()
            state = protected()
        yield from range(4)
        with view():
            assert not ts.use_uv_select_sync and maps(C)[0].mode == mode, case
        yield from click(*point)
        with view():
            actual = selected()
            REPORT['checks'][case] = sorted(actual)
            save()
            assert actual == expect, (case, actual, expect)
            assert not ts.use_uv_select_sync and ts.uv_select_mode == mode and ts.uv_sticky_select_mode == sticky
            assert protected() == state, case
            assert fingerprint() == before and C.edit_object.data.uv_layers.active_index == 0
            print('UV_SELECT_017', case, len(actual), flush=True)
    with view():
        profile(xy)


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
        if EXTRA:
            assert C.tool_settings.use_uv_select_sync, 'Expected initial Maya sync'
            REPORT['initial_sync'] = True
        fixture()
    yield from range(12)
    with view():
        left, bottom, right, top = visible_bounds(C)
        step = int(min((right - left) / 9, (top - bottom) / 6))
        assert step > 20, (left, bottom, right, top)
        x0, y0 = int((left + right - 7 * step) / 2), int((bottom + top - 4 * step) / 2)

        def xy(x, y):
            return x0 + round(x * step), y0 + round(y * step)

        m, = maps(C)
        for f in m.faces:
            for l in f.loops:
                x, y, _ = l.vert.co
                l[m.layer].uv = region.view2d.region_to_view(*xy(x + (f.index % 6 == 5), y))
        if not EXTRA:
            assert sorted(map(len, m.shells)) == [16, 80]
        m.select()
        del m, f, l
        before = fingerprint()
        assert bpy.ops.ed.undo_push(message='Before double selection') == DONE
        assert bpy.ops.uv.axismeld_uv_double_select.poll()
        configs = C.window_manager.keyconfigs

        def bindings():
            return [i for i in configs.user.keymaps['UV Editor'].keymap_items
                    if i.idname == 'uv.axismeld_uv_double_select']

        assert len(bindings()) == 3 and all(i.value == 'DOUBLE_CLICK' and i.active for i in bindings())
        if PROFILE_ONLY:
            REPORT['driver'] = 'profile-only'
        elif SIM:
            # WM_event_add_simulate explicitly disables double click detection.
            for item in bindings():
                item.type = 'BUTTON7MOUSE'
                item.value = 'PRESS'
            configs.update()
        else:
            sys.path.insert(0, str(Path(__file__).parent))
            from axismeld_outliner_double_click import _window_client
            post = _window_client(win)
            post(0x0006, 1, 1, 1)
            C.preferences.inputs.mouse_double_click_time = 450
    yield from range(10)

    def click(x, y, *, double=True, **mods):
        px, py = xy(x, y)
        px += region.x
        py += region.y
        if SIM:
            def send(key, value):
                win.event_simulate(type=key, value=value, x=px, y=py, **mods)
            send('MOUSEMOVE', 'NOTHING')
            yield from range(3)
            for key in (('LEFTMOUSE', 'BUTTON7MOUSE') if double else ('LEFTMOUSE',)):
                send(key, 'PRESS')
                send(key, 'RELEASE')
                yield from range(4)
        else:
            assert not mods
            py = win.height - py - 1
            post(0x0200, px, py)
            yield from range(4)
            for _ in range(2 if double else 1):
                post(0x0200, px, py)
                post(0x0201, px, py, 1)
                post(0x0202, px, py)
                yield
        yield from range(8)

    def check(case, expected, mask='edge'):
        with view():
            actual = selected()
            REPORT['checks'][case] = sorted(actual)
            save()
            assert actual == expected, (case, actual, expected)
            assert fingerprint() == before and C.edit_object.data.uv_layers.active_index == 0
            assert buttons.active_mask(C.tool_settings) == mask and C.tool_settings.use_uv_select_sync
            print('UV_SELECT_017', case, len(actual), flush=True)

    def reset(mask):
        with view():
            selection.select_mask(C, mask, 0)
            maps(C)[0].select()
        yield from range(5)

    border = {(i, i + 1) for i in (*range(5), *range(28, 33))}
    border |= {(i, i + 7) for i in (*range(0, 28, 7), *range(5, 33, 7))}
    if PROFILE_ONLY:
        with view():
            profile(xy)
    elif EXTRA:
        yield from independent(view, click, xy, before, main)
    elif not SIM:
        yield from click(5, 1.5)
        check('shell_border', border)
        yield from click(1.5, 2)
        check('inner_loop', {(i, i + 1) for i in range(14, 19)})
        yield from reset('face')
        yield from click(2.5, 1.5)
        check('face_shell', {i for i in range(24) if i % 6 < 5}, 'face')
        yield from reset('uv')
        yield from click(2, 2)
        check('uv_shell', {i for i in range(35) if i % 7 < 6}, 'uv')
    else:
        yield from click(.5, 2, double=False)
        check('single', {(14, 15)})
        yield from click(3.5, 2, shift=True)
        check('partial_loop', {(i, i + 1) for i in range(14, 18)})
        yield from click(2.5, 2, ctrl=True)
        check('subtract_loop', set())
        yield from click(1.5, 1, double=False)
        yield from click(1.5, 2, shift=True)
        check('full_ring', {(i, i + 1) for i in range(1, 30, 7)})
        yield from click(2.5, 1, double=False)
        yield from click(2.5, 3, shift=True)
        check('partial_ring', {(i, i + 1) for i in (9, 16, 23)})
        yield from reset('face')
        yield from click(.5, 1.5, double=False)
        yield from click(3.5, 1.5, shift=True)
        check('face_row', set(range(6, 10)), 'face')
        yield from click(6.5, .5, shift=True)
        check('append_shell', set(range(6, 10)) | {5, 11, 17, 23}, 'face')
        yield from click(1.5, 1.5, ctrl=True)
        check('subtract_shell', {5, 11, 17, 23}, 'face')
        yield from reset('uv')
        yield from click(1, 2, double=False)
        yield from click(4, 2, shift=True)
        check('uv_row', set(range(15, 19)), 'uv')
        with view():
            fields = C.window_manager.axismeld_uv_fields
            fields.use_shortcuts = False
            assert not bpy.ops.uv.axismeld_uv_double_select.poll()
            fields.use_shortcuts = True
            C.tool_settings.use_uv_select_island = True
            assert not bpy.ops.uv.axismeld_uv_double_select.poll()
    REPORT['passed'] = True
    save()
    print('AXISMELD_017_UV_SELECT_PASS', flush=True)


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
