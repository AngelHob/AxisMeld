# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise native UV drag snapping on the private desktop. See AXISMELD_016_NATIVE_CASES."""

import json
import math
import os
from pathlib import Path
import sys
import tempfile
import traceback

import bmesh
import bpy
from axismeld.uv_editor import precision, shortcuts

C = bpy.context
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
ROOT = Path(os.environ.get('AXISMELD_TEST_ROOT', ART)).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT) and ART.is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
ART.mkdir(parents=True, exist_ok=True)
OUT = Path(tempfile.mkdtemp(prefix='native016-', dir=ART))
UV = ((.337, .431), (.517, .431), (.517, .555), (.337, .555),
      (.671, .653), (.846, .653), (.846, .813), (.671, .813))
CENTER = (.427, .493)
REPORT = []


def wait(n=3):
    for _ in range(n):
        yield


def log(**data):
    REPORT.append(data)
    line = json.dumps(data, ensure_ascii=False)
    with (OUT / 'events.jsonl').open('a', encoding='utf8') as stream:
        print(line, file=stream)
    print('NATIVE016', line, flush=True)


def view(win, area):
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return C.temp_override(window=win, area=area, region=region)


def fixture():
    bpy.ops.object.select_all(action='DESELECT')
    me = bpy.data.meshes.new('NativeSnap')
    me.from_pydata([(x + shift, y, 0) for shift in (0, 2) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))],
                   [], [(0, 1, 2, 3), (4, 5, 6, 7)])
    me.update()
    backup = me.uv_layers.new(name='Unedited')
    for i, item in enumerate(backup.uv):
        item.vector = ((i + 1) / 16, (12 - i) / 16)
    layer = me.uv_layers.new(name='NativeSnap')
    for item, point in zip(layer.uv, UV, strict=True):
        item.vector = point
    me.uv_layers.active_index = 1
    ob = bpy.data.objects.new('NativeSnap', me)
    C.scene.collection.objects.link(ob)
    C.view_layer.objects.active = ob
    ob.select_set(True)
    ts = C.tool_settings
    ts.use_uv_select_sync = True
    ts.use_uv_select_island = False
    ts.uv_sticky_select_mode = 'SHARED_LOCATION'
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.select_all(action='DESELECT')


def points(reset=False):
    from axismeld.uv_editor.selection import select_mask
    assert not C.window.modal_operators
    if reset:
        select_mask(C, 'uv', 0)
    me = C.edit_object.data
    bm = bmesh.from_edit_mesh(me)
    layer = bm.loops.layers.uv.active
    loops = [loop for face in bm.faces for loop in face.loops]
    if reset:
        if not bm.uv_select_sync_valid:
            bm.uv_select_sync_from_mesh(sticky_select_mode=C.tool_settings.uv_sticky_select_mode)
        for f in bm.faces:
            f.uv_select = False
        for i, loop in enumerate(loops):
            loop[layer].uv = UV[i]
            loop.uv_select_vert = i in (0, 2)
            loop.uv_select_edge = False
        bm.uv_select_sync_to_mesh()
        bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)
    assert layer.name == 'NativeSnap'
    other = bm.loops.layers.uv['Unedited']
    assert [tuple(l[other].uv) for l in loops] == [((i + 1) / 16, (12 - i) / 16) for i in range(8)]
    return dict(uv=[tuple(l[layer].uv) for l in loops],
                selected=[i for i, l in enumerate(loops) if l.uv_select_vert])


def project(region, uv):
    x, y = region.view2d.view_to_region(*uv, clip=False)
    return (region.x + x, region.y + y)


def tool(win):
    ref = win.workspace.tools.from_space_image_mode('UV')
    return ref.idname if ref else None


def modal(win):
    result = []
    for op in win.modal_operators:
        row = dict(id=op.bl_idname)
        try:
            props = op.properties
            for name in ('constraint_axis', 'release_confirm', 'snap', 'orient_type', 'mode'):
                val = getattr(props, name, None)
                if val is not None:
                    row[name] = list(val) if name == 'constraint_axis' else str(val)
        except (AttributeError, RuntimeError, ReferenceError) as ex:
            row['inspection_error'] = str(ex)
        result.append(row)
    return dict(operators=result, precision=bool(precision._active), held=bool(precision._held))


def event(win, pt, key='MOUSEMOVE', value='NOTHING', **mods):
    win.event_simulate(type=key, value=value, x=round(pt[0]), y=round(pt[1]), **mods)
    yield from wait()


def tap(win, pt, key, **mods):
    for val in ('PRESS', 'RELEASE'):
        yield from event(win, pt, key, val, **mods)



ROUTES = ('blank', 'x', 'y', 'middle')
CASES = {f'{route}.{key}': (route, key, key) for route in ROUTES for key in 'XVJ'}
CASES.update({
    'rotate.J': ('rotate', 'J', 'rotate'),
    'scale.J': ('scale', 'J', 'scale'),
    'stack.latest': ('blank', 'XV', 'V'),
    'stack.pop': ('x', 'XVJjv', 'X'),
    'stack.clear': ('middle', 'XJjx', 'raw'),
    'stack.earlier': ('y', 'XJx', 'J'),
    'miss.V': ('blank', 'V', 'raw'),
    'cancel.keys': ('x', 'VJ', 'cancel'),
    'cancel.outside': ('middle', 'X', 'cancel'),
    'compat.off': ('blank', 'X', 'native_x'),
    'compat.rebind': ('blank', 'J', 'raw'),
    'compat.alt': ('pan', 'J', 'pan'),
    'guard.remap': ('blank', 'K', 'J'),
    'guard.addon': ('blank', 'X', 'native_x'),
    'guard.numeric': ('x', 'J', 'number'),
    'guard.static': ('blank', 'V', 'V'),
    'guard.soft': ('blank', 'V', 'moving'),
    'guard.blender': ('blank', 'X', 'native_x'),
})


def cases():
    requested = set(os.environ.get('AXISMELD_016_NATIVE_CASES', 'all').replace(' ', '').split(','))
    labels = {k: {'all', k, k.split('.')[0], 'move' if v[0] in ROUTES and k.split('.')[0] in ROUTES
                  else 'other'} for k, v in CASES.items()}
    assert requested <= set.union(*labels.values()), requested
    return [name for name, tags in labels.items() if tags & requested]


def point_shift(p, dx, dy):
    return round(p[0] + dx), round(p[1] + dy)


def plan(r, route, wanted):
    center = project(r, CENTER)
    unit = C.preferences.view.gizmo_size * C.preferences.system.ui_scale
    blank = project(r, (.618, .488))
    start = {'x': point_shift(center, .72 * unit, 0), 'y': point_shift(center, 0, .72 * unit),
             'rotate': point_shift(center, 1.2 * unit, 0),
             'scale': point_shift(center, .72 * unit, 0)}.get(route, blank)
    mid = point_shift(start, .24 * unit, 0 if route in ('rotate', 'scale') else .13 * unit)
    anchor = start if route in ('middle', 'pan') else mid
    length = mid[0] - center[0]
    dest = project(r, (CENTER[0] + .121, CENTER[1] + .082))
    end = point_shift(anchor, dest[0] - center[0], dest[1] - center[1])
    if wanted in ('V', 'moving'):
        end = point_shift(project(r, UV[4]), 5, -4)
    elif route == 'rotate':
        angle = math.radians(19.5)
        end = point_shift(center, length * math.cos(angle), length * math.sin(angle))
    elif route == 'scale':
        end = point_shift(center, 1.54 * length, 0)
    for p in (start, mid, end):
        assert r.x < p[0] < r.x + r.width and r.y < p[1] < r.y + r.height, p
    def uv(p):
        return r.view2d.region_to_view(p[0] - r.x, p[1] - r.y)
    raw = tuple(a - b for a, b in zip(uv(end), uv(anchor)))
    nearest = min((math.dist(end, project(r, coord)), i) for i, coord in enumerate(UV) if i not in (0, 2))
    return dict(start=start, mid=mid, end=end, origin=center, raw=raw, nearest=nearest)


def expected(route, wanted, geometry, before):
    result = list(before['uv'])
    if wanted in ('cancel', 'pan'):
        return result
    raw = geometry['raw']
    if wanted == 'rotate':
        a = math.radians(15)
        for i in (0, 2):
            x, y = (result[i][j] - CENTER[j] for j in range(2))
            result[i] = (CENTER[0] + x * math.cos(a) - y * math.sin(a),
                         CENTER[1] + x * math.sin(a) + y * math.cos(a))
    elif wanted == 'scale':
        for i in (0, 2):
            x, y = result[i]
            result[i] = (CENTER[0] + (x - CENTER[0]) * 1.6, y)
    else:
        if wanted == 'V':
            distance, index = geometry['nearest']
            assert index == 4 and 0 < distance < 30
            delta = [t - c for t, c in zip(UV[index], CENTER)]
        elif wanted == 'number':
            delta = [2., 0.]
        elif wanted == 'X':
            delta = [round((c + d) * 8) / 8 - c for c, d in zip(CENTER, raw)]
        elif wanted == 'J':
            delta = [round(d * 10) / 10 for d in raw]
        else:
            delta = list(raw)
        if route == 'x' or wanted == 'native_x':
            delta[1] = 0
        if route == 'y':
            delta[0] = 0
        for i in ((0, 1, 2, 3, 4) if wanted == 'moving' else (0, 2)):
            result[i] = tuple(a + d for a, d in zip(result[i], delta))
    return result


def bound_step():
    km = C.window_manager.keyconfigs.user.keymaps['UV Editor']
    item, = [i for i in km.keymap_items if i.idname == 'uv.axismeld_uv_hold_step' and i.active]
    return item


def settings():
    f = C.window_manager.axismeld_uv_fields
    ed = C.space_data.uv_editor
    return (f.use_shortcuts, f.move_snap, f.angle_snap, f.scale_snap, f.axis, f.move_increment,
            f.angle_increment, f.scale_increment, ed.grid_shape_source, tuple(ed.custom_grid_subdivisions),
            C.tool_settings.use_snap_uv, bound_step().type)


def setup():
    f = C.window_manager.axismeld_uv_fields
    f.use_shortcuts = True
    f.axis = f.move_snap = f.angle_snap = f.scale_snap = 'OFF'
    f.move_increment, f.angle_increment, f.scale_increment = .1, 15., .2
    C.tool_settings.use_snap_uv = False
    C.tool_settings.use_proportional_edit = False
    f.grid_mode, f.grid_divisions, f.grid_subdivisions = 'FIXED', 8, 1
    ed = C.space_data.uv_editor
    ed.grid_shape_source = 'FIXED'
    ed.custom_grid_subdivisions = (8, 8)
    assert bound_step().type == 'J'
    assert bpy.ops.image.view_all(fit_view=True) == {'FINISHED'}
    initial = points(True)
    assert initial['selected'] == [0, 2]
    C.area.tag_redraw()
    return initial



def validate(info):
    case = info['case']
    route, _, wanted = CASES[case]
    op = {'rotate': 'TRANSFORM_OT_rotate', 'scale': 'TRANSFORM_OT_resize',
          'pan': 'IMAGE_OT_view_pan'}.get(route, 'TRANSFORM_OT_translate')
    rows = [row for row in info['drag']['operators'] if row['id'] == op]
    assert len(rows) == 1 and not info['drag']['precision'], ('entry', info['drag'])
    if route != 'pan':
        constraint = [route in ('x', 'scale'), route == 'y', False]
        assert rows[0]['constraint_axis'] == constraint, (case, rows[0])
    assert info['config_before'] == info['config_after'], 'persistent settings changed'
    assert info['released'] == dict(operators=[], precision=False, held=False), info['released']
    before, after = info['before'], info['after']
    assert before['selected'] == after['selected'] == [0, 2], after['selected']
    if wanted in ('cancel', 'pan'):
        assert before == after, ('cancel or navigation', after)
        if wanted == 'pan':
            assert info['origin_after'] != info['geometry']['origin'], 'pan did not move the view'
        return
    if case == 'miss.V':
        assert info['geometry']['nearest'][0] > 30
    tolerance = .0005 if wanted in ('native_x', 'raw', 'moving') else .00001
    for i, (observed, target) in enumerate(zip(after['uv'], info['expected'], strict=True)):
        if i in (0, 2) or (wanted == 'moving' and i <= 4):
            assert math.dist(observed, target) < tolerance, (case, i, observed, target)
        else:
            assert observed == target, ('unexpected change', i, observed, target)


def gesture(win, area, info, temporary_bindings):
    case = info['case']
    route, sequence, wanted = CASES[case]
    with view(win, area):
        info['before'] = setup()
    yield from wait(5)
    r = next(r for r in area.regions if r.type == 'WINDOW')
    blank = project(r, (.618, .488))
    yield from event(win, blank)
    yield from tap(win, blank, {'rotate': 'E', 'scale': 'R'}.get(route, 'W'))
    yield from wait(4)
    info['tool'] = tool(win)
    assert info['tool'] == 'builtin.' + (route if route in ('rotate', 'scale') else 'move')
    with view(win, area):
        if case == 'compat.off':
            C.window_manager.axismeld_uv_fields.use_shortcuts = False
        if case in {'compat.rebind', 'guard.remap'}:
            bound_step().type = 'K'
        if case == 'guard.numeric':
            C.window_manager.axismeld_uv_fields.move_increment = .3
        if case in {'guard.static', 'guard.soft'}:
            ts = C.tool_settings
            ts.use_proportional_edit = True
            ts.use_proportional_connected = False
            ts.proportional_edit_falloff = 'CONSTANT'
            ts.proportional_size = .2 if case == 'guard.soft' else .01
        if case == 'guard.addon':
            km = C.window_manager.keyconfigs.addon.keymaps.new(name='UV Editor')
            temporary_bindings.append((km, km.keymap_items.new('uv.select_all', 'X', 'PRESS')))
        if case == 'guard.blender':
            C.preferences.view.use_axismeld_blender_ui = True
    yield from wait(5)
    with view(win, area):
        info['config_before'] = settings()
        assert bound_step().type == ('K' if case in {'compat.rebind', 'guard.remap'} else 'J')
        assert shortcuts.enabled(C) == (case not in {'compat.off', 'guard.blender'})
        assert C.space_data.uv_editor.grid_shape_source == 'FIXED'
        assert tuple(C.space_data.uv_editor.custom_grid_subdivisions) == (8, 8)
    geo = info['geometry'] = plan(r, route, wanted)
    info['expected'] = expected(route, wanted, geo, info['before'])
    start, mid, end = geo['start'], geo['mid'], geo['end']
    button = 'MIDDLEMOUSE' if route in ('middle', 'pan') else 'LEFTMOUSE'
    mods = dict(alt=True) if route == 'pan' else {}
    yield from event(win, start)
    if mods:
        yield from event(win, start, 'LEFT_ALT', 'PRESS', **mods)
    yield from event(win, start, button, 'PRESS', **mods)
    yield from event(win, mid, **mods)
    yield from event(win, end, **mods)
    info['drag'] = modal(win)
    if not win.modal_operators:
        yield from event(win, end, button, 'RELEASE', **mods)
        if mods:
            yield from event(win, end, 'LEFT_ALT', 'RELEASE')
        raise AssertionError('No native modal drag')
    held = []
    info['events'] = []
    # The endpoint is fixed throughout the key sequence. No move to refresh a stale snap.
    if case == 'guard.numeric':
        yield from event(win, end, 'TWO', 'PRESS', unicode='2')
        yield from event(win, end, 'TWO', 'RELEASE')
    for token in sequence:
        key = token.upper()
        press = token.isupper()
        if not press:
            held.remove(key)
        trigger = held[0] if held else 'NONE'
        yield from event(win, end, key, 'PRESS' if press else 'RELEASE', key_modifier=trigger, **mods)
        if press:
            held.append(key)
        info['events'].append((token, modal(win)))
    modifier = held[0] if held else 'NONE'
    if wanted == 'cancel':
        if case == 'cancel.outside':
            end = (r.x + r.width // 2, r.y + r.height + 5)
            assert end[1] < win.height
            yield from event(win, end, key_modifier=modifier)
        yield from tap(win, end, 'ESC', key_modifier=modifier)
    yield from event(win, end, button, 'RELEASE', key_modifier=modifier, **mods)
    while held:
        key = held.pop()
        yield from event(win, end, key, 'RELEASE', key_modifier=held[0] if held else 'NONE', **mods)
    if mods:
        yield from event(win, end, 'LEFT_ALT', 'RELEASE')
    yield from wait()
    info['released'] = modal(win)
    assert not win.modal_operators, info['released']
    with view(win, area):
        info['after'] = points()
        info['config_after'] = settings()
        info['origin_after'] = project(C.region, CENTER)
    validate(info)


def suite():
    print('NATIVE016_OUTPUT', OUT, flush=True)
    selected = cases()
    assert selected
    log(selected=selected)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(12)
    main = next(w for w in C.window_manager.windows if not w.parent)
    if not main.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(20)
    area = max((a for a in main.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    with view(main, area):
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == {'FINISHED'}
    yield from wait(20)
    win = next(w for w in C.window_manager.windows if w.parent == main)
    area = next(a for a in win.screen.areas if a.type == 'IMAGE_EDITOR')
    with view(win, area):
        fixture()
        assert shortcuts.enabled(C)
    yield from wait(8)
    passed = []
    for case in selected:
        info = dict(case=case)
        temporary_bindings = []
        try:
            yield from gesture(win, area, info, temporary_bindings)
        except Exception:
            info['error'] = traceback.format_exc()
        else:
            passed.append(case)
        finally:
            if case in {'compat.rebind', 'guard.remap'}:
                bound_step().type = 'J'
            for km, item in temporary_bindings:
                km.keymap_items.remove(item)
            if case == 'guard.blender':
                C.preferences.view.use_axismeld_blender_ui = False
            if case == 'compat.off':
                C.window_manager.axismeld_uv_fields.use_shortcuts = True
        log(**info)
        if win.modal_operators:
            break
        yield from wait(5)
    report = dict(selected=selected, passed=passed, missing=[k for k in selected if k not in passed],
                  details=REPORT)
    (OUT / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), 'utf8')
    assert passed == selected, report['missing']
    print('AXISMELD_016_NATIVE_PASS', len(passed), flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .028
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1.)
