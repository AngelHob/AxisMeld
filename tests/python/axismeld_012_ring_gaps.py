# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Remaining 0.1.12 radial menu exposures. Requires diagnostic build dev75 for live use."""
from copy import deepcopy
import json
import os
from pathlib import Path
import sys

PLAN = {
    'model': ('context.modeling_vertex.normals', 'context.modeling_edge.merge',
              'context.modeling_edge.spin', 'context.modeling_edge.normals'),
    'convert': tuple('context.convert.' + key for key in ('edges', 'shrink', 'uv', 'loop', 'ring', 'faces', 'grow')),
    'masks': tuple('tools.component_mask.' + key for key in ('parameters', 'pivots', 'misc')),
    'east': ('zone.east.attributes',),
    'dynamic': ('tools.bevel.segments', 'tools.bevel.miter'),
    'personal': ('zone.custom1.E',),
    'surface': ('tools.component_mask.parameters',),
}
PREVIOUS = {
    'context.modeling_vertex.merge': 'context_modeling_events',
    'context.convert.vertices': 'context_entries_events',
    'tools.component_mask.points': 'r3_navigation_cases',
    'tools.component_mask.lines': 'r14_mask_cases',
}


def inventory(folder):
    from axismeld_subrings_test import branches
    measured = json.loads((folder / 'probe75/complete.json').read_text('utf8'))['groups']
    paths = {key.split('/', 2)[2] for key in measured if key.startswith('sub/')}
    cases = {key: group for group in ('model', 'convert', 'masks', 'east') for key in PLAN[group]}
    result = {}
    for node in branches():
        key = node['id']
        if key.startswith('zone.custom'):
            result[key] = 'custom depth variant'
        elif key in paths:
            result[key] = 't75'
        else:
            result[key] = PREVIOUS.get(key) or cases.get(key)
        assert result[key], key
    assert set(cases) == {key for key in result if result[key] in PLAN}
    (folder / 'rings/branches3d.json').write_text(json.dumps(result, indent=2), 'utf8')
    from collections import Counter
    print('BRANCH_INVENTORY', len(result), dict(Counter(result.values())))


if 'bpy' not in sys.modules:
    inventory(Path(sys.argv[1]))
    raise SystemExit

import mmap
import struct
import traceback
import zlib
from time import perf_counter
import bpy
import numpy as np
from axismeld import hotbox_runtime, hotbox_zones, hotbox_catalog, marking_profile

C = bpy.context
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT) and ART.is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = C.preferences.view.show_tooltips = False
GROUP = os.environ['AM_RING_GAPS']
CASES = os.environ.get('AM_RING_ONLY', ','.join(PLAN[GROUP])).split(',')
assert set(CASES) <= set(PLAN[GROUP]) and len(set(CASES)) == len(CASES)
LIGHT = GROUP in ('dynamic', 'personal')
CLAMP = os.environ.get('AM_RING_CLAMP') == '1'
assert not CLAMP or LIGHT
SLOT = mmap.mmap(-1, 65536 + 16777216, tagname='Local\\AMProbe75-' + str(os.getpid()))
HOTBOX = 'VIEW3D_OT_axismeld_hotbox'


def pause(count=6):
    for _ in range(count):
        yield


def write_png(path, pixels):
    def chunk(name, payload):
        return struct.pack('>I', len(payload)) + name + payload + struct.pack('>I', zlib.crc32(name + payload))
    h, w = pixels.shape[:2]
    raw = b''.join(b'\x00' + row.tobytes() for row in pixels[::-1])
    path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>2I5B', w, h, 8, 2, 0, 0, 0)) +
                     chunk(b'IDAT', zlib.compress(raw, 1)) + chunk(b'IEND', b''))


def arm(target):
    word = target.encode('ascii')
    SLOT[128:128 + len(word)] = word
    struct.pack_into('<12q', SLOT, 0, 1, *([0] * 10), len(word))


def midpoint(r):
    return round(r[1] + r[3] / 2), round(r[2] + r[4] / 2)


def sample(frame, image, r):
    x, y = frame['offset']
    a, b = round(r[1]) - x + 3, round(r[2]) - y + 3
    return image[b:b + round(r[4]) - 6, a:a + round(r[3]) - 6]


def suite():
    win = C.window
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    if LIGHT:
        path = bpy.utils.preset_find('Blender_Light', 'interface_theme', ext='.xml')
        assert path and Path(path).name == 'Blender_Light.xml'
        assert bpy.ops.script.execute_preset(filepath=path,
                                             menu_idname='USERPREF_MT_interface_theme_presets') == {'FINISHED'}
        C.preferences.view.ui_scale = 1.25
    yield from pause(16)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from pause(25)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    if CLAMP:
        source = next(r for r in area.regions if r.type == 'WINDOW')
        with C.temp_override(window=win, area=area, region=source):
            assert bpy.ops.screen.screen_full_area(use_hide_panels=True) == {'FINISHED'}
        yield from pause(20)
        area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    cx, cy = region.x + region.width // 2, region.y + region.height // 2
    scale = C.preferences.system.ui_scale
    theme = C.preferences.themes[0].user_interface.wcol_menu
    config = dict(scale=scale, clamp=CLAMP, theme='Blender_Light' if LIGHT else 'factory', inner=list(theme.inner),
                  text=list(theme.text), window=[win.width, win.height],
                  region=[region.x, region.y, region.width, region.height])
    print('RING_GAPS_CONFIG', GROUP, config, flush=True)
    if LIGHT:
        # Blender Light deliberately uses a dark menu in a light general interface.
        regular = C.preferences.themes[0].user_interface.wcol_regular
        config['regular'] = list(regular.inner)
        assert abs(scale - 1.25) < .01 and sum(regular.inner[:3]) > sum(regular.text[:3])

    def view():
        return C.temp_override(window=win, area=area, region=region)

    def owners():
        return [op.bl_idname for op in win.modal_operators]

    def send(key, pt, val='PRESS', **mods):
        win.event_simulate(type=key, value=val, x=pt[0], y=pt[1], **mods)

    def move(pt, mods):
        send('MOUSEMOVE', pt, 'NOTHING', **mods)

    def capture(stage, expected):
        start = perf_counter()
        while True:
            state, = struct.unpack_from('<q', SLOT)
            assert state in (1, 2) and perf_counter() - start < 2, (target, stage, expected, state, owners())
            if state == 2:
                break
            yield
        _, _, _, _, _, _, x, y, w, h, length, _ = struct.unpack_from('<12q', SLOT)
        frame = json.loads(SLOT[512:512 + length])
        pixels = np.frombuffer(SLOT, dtype=np.uint8, count=w*h*4, offset=65536).reshape(h, w, 4)[:, :, :3].copy()
        SLOT[:8] = bytes(8)
        filename = target + '-' + stage + '.png'
        write_png(ART / filename, pixels)
        frame.update(file=filename, offset=[x, y], size=[w, h], owners=owners())
        row[stage] = frame
        save()
        assert frame['owners'] == [HOTBOX] and expected in frame['path'], (stage, frame)
        assert all(0 <= r[1] and 0 <= r[2] and r[1]+r[3] <= win.width + .01 and
                   r[2]+r[4] <= win.height + .01 for r in frame['rects'])
        return {r[0]: r for r in frame['rects'] if not r[7]}, pixels

    def state():
        with view():
            result = dict(mode=C.mode, active=C.active_object.name, selected=sorted(o.name for o in C.selected_objects),
                          tool=win.workspace.tools.from_space_view3d_mode(C.mode).idname)
            if obj.type == 'MESH':
                if obj.mode == 'EDIT':
                    obj.update_from_editmode()
                result['mesh'] = [(tuple(v.co), v.select) for v in obj.data.vertices]
                result['edges'] = [(tuple(e.vertices), e.select, e.use_edge_sharp) for e in obj.data.edges]
                result['faces'] = [(tuple(f.vertices), f.select) for f in obj.data.polygons]
                result['domain'] = tuple(C.tool_settings.mesh_select_mode)
            if GROUP == 'dynamic':
                tool = win.workspace.tools.from_space_view3d_mode('EDIT_MESH')
                props = tool.operator_properties('mesh.bevel')
                result['bevel'] = [props.segments, props.miter_outer]
            return result

    with view():
        settings = deepcopy(hotbox_runtime.DEFAULT_SETTINGS)
        if GROUP == 'personal':
            if CLAMP:
                settings['style'] = 'center'
            settings['center_buttons']['RIGHTMOUSE'] = 'zone.custom1'
            settings['marking_menus']['zone.custom1']['actions']['E'] = 'zone.custom2'
        hotbox_runtime.reload_settings(C, session={'schema_version': 1, 'settings': settings})
        if GROUP == 'surface':
            assert bpy.ops.surface.primitive_nurbs_surface_surface_add() == {'FINISHED'}
        elif C.active_object is None:
            assert bpy.ops.mesh.primitive_cube_add(calc_uvs=True) == {'FINISHED'}
        obj = C.active_object
        if GROUP in ('model', 'convert', 'dynamic'):
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        if GROUP == 'dynamic':
            assert bpy.ops.wm.tool_set_by_id(name='builtin.bevel') == {'FINISHED'}
            win.workspace.tools.from_space_view3d_mode('EDIT_MESH').operator_properties('mesh.bevel').affect = 'EDGES'
    catalog = hotbox_catalog.default_catalog(include_empty_rmb=True)
    hotbox_zones.attach(None, catalog, settings)

    def walk(nodes):
        for n in nodes:
            yield n
            yield from walk(n['children'])

    directions = {n['id']: {r['id']: r.get('direction') for r in n['children'] if r.get('direction')}
                  for n in walk(catalog) if n['id'] in CASES}
    directions['tools.bevel.segments'] = {'tools.bevel.segments.' + item: d for item, d in
                                         zip(('one','two','three','four','less','more'), ('W','N','E','S','SW','SE'))}
    directions['tools.bevel.miter'] = {'tools.bevel.miter.' + item: d for item, d in
                                      zip(('sharp','patch','arc'), ('W','S','E'))}
    yield from pause(18)
    for target in CASES:
        parent = target.rsplit('.', 1)[0]
        row = dict(target=target, group=GROUP, config=config)
        print('RING_GAPS_BEGIN', target, flush=True)

        def save():
            (ART / (target + '.json')).write_text(json.dumps(row, indent=2), 'utf8')

        if obj.mode == 'EDIT':
            domain = ('VERT' if 'vertex.' in target else 'FACE' if target.endswith(('.edges', '.shrink', '.uv', '.grow'))
                      else 'EDGE')
            with view():
                if tuple(C.tool_settings.mesh_select_mode) != tuple(d == domain for d in ('VERT','EDGE','FACE')):
                    assert bpy.ops.mesh.select_mode(type=domain) == {'FINISHED'}
                assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
        space = GROUP in ('east', 'personal')
        mask = GROUP in ('masks', 'surface')
        mods = {}
        if GROUP in ('convert', 'dynamic'):
            mods['ctrl'] = True
        if GROUP in ('model', 'dynamic') or mask:
            mods['shift'] = True
        button = 'LEFTMOUSE' if mask else 'RIGHTMOUSE'
        origin = (cx, cy)
        if LIGHT:
            upper = not target.endswith('.miter')
            origin = (region.x + 46 if upper else region.x + region.width - 54,
                      region.y + region.height - 44 if upper else region.y + 45)
        if CLAMP:
            if GROUP == 'personal':
                origin = (region.x + region.width - 25, cy)
            else:
                origin = (cx, region.y + region.height - 24 if upper else region.y + 24)
        move(origin, {})
        yield from pause(10)
        row['before'] = state()
        row['origin'] = origin
        if space:
            send('SPACE', origin)
            yield from pause(18)
            if GROUP == 'east':
                origin = cx + 410, cy
                move(origin, {})
                yield from pause(4)
        if mods.get('ctrl'):
            send('LEFT_CTRL', origin, ctrl=True)
        if mods.get('shift'):
            send('LEFT_SHIFT', origin, **mods)
        if mask:
            send('Q', origin, **mods)
            yield from pause()
        arm(parent)
        send(button, origin, **mods)
        root, _ = yield from capture('root', parent)
        assert target in root and root[target][6], (target, root)
        turn = midpoint(root[target])
        row['turn'] = turn
        arm(target)
        move(turn, mods)
        child, pixels = yield from capture('child', target)
        expected = directions[target]
        assert expected.keys() <= child.keys(), (target, expected, child)
        assert not (root.keys() & child.keys()), set(root) & set(child)
        active = [child[k] for k in expected]
        assert all(abs(r[4]-21*scale) < .15 for r in active), active
        contrasts = {r[0]: float(np.ptp(sample(row['child'], pixels, r).mean(axis=2))) for r in active}
        assert min(contrasts.values()) >= 10, contrasts
        row['contrast'] = contrasts
        # Use the fitted center of the visible child ring, even if its original anchor was clipped.
        vertical = [(child[k], d) for k, d in expected.items() if d in ('N', 'S')]
        back = turn
        if vertical:
            r, direction = vertical[0]
            back = round(r[1]+r[3]/2), round(r[2]+r[4]/2 + (-55 if direction=='N' else 55)*scale)
        row['back'] = back
        if CLAMP:
            assert max(abs(a-b) for a, b in zip(turn, back)) > 3 * scale, (origin, turn, back)
        if mask:
            send('Q', turn, 'RELEASE', **mods)
        if space:
            send('SPACE', turn, 'RELEASE')
        for modifier in ('shift', 'ctrl'):
            if mods.pop(modifier, False):
                send('LEFT_' + modifier.upper(), turn, 'RELEASE', **mods)
        yield from pause(5)
        assert owners() == [HOTBOX], owners()
        # Move outwards, but never release over a leaf or an option.
        item = next((r for r in active if r[6]), active[0])
        endpoint = midpoint(item)
        arm(target)
        move(endpoint, {})
        hovered, image = yield from capture('hover', target)
        assert child.keys() == hovered.keys()
        delta = np.abs(sample(row['child'], pixels, item).astype(np.int16) -
                       sample(row['hover'], image, hovered[item[0]]))
        row['hovered_item'] = item[0]
        row['hover_delta'] = int((delta.max(axis=2) >= 10).sum())
        if item[6]:
            assert row['hover_delta'] >= 8, (item, row['hover_delta'])
        arm(parent)
        move(back, {})
        restored, _ = yield from capture('return', parent)
        assert restored.keys() == root.keys(), (root.keys(), restored.keys())
        assert target not in row['return']['path']
        # This exact motion has just parked the parent. No command is armed.
        send(button, back, 'RELEASE')
        yield from pause(14)
        row['after'] = state()
        row['remaining'] = owners()
        save()
        assert row['before'] == row['after'] and not owners(), (row['before'], row['after'], owners())
        row['passed'] = True
        save()
        print('RING_GAPS_CASE', target, len(active), row['hover_delta'], turn, back, flush=True)
    print('RING_GAPS_PASS', GROUP, len(CASES), flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .012
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1.0)
