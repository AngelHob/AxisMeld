# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent Space workflow, center popup, edge and custom ring probes."""
import argparse
import hashlib
import json
from copy import deepcopy
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
STAGES = {
    'rows': 'all only-menu only restore-menu restored',
    'rmb': 'popup-on popup-list popup-off fallback wireframe',
    'edge': 'lower-left upper-right',
    'zones': 'zones north wireframe',
}
ALL = ['common', 'pane', 'modeling', 'rigging', 'animation', 'fx', 'rendering']
HOTBOX = 'VIEW3D_OT_axismeld_hotbox'


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--only', action='append', choices=STAGES)
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Windows with assertions required')
    tests = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(tests))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    wanted = list(dict.fromkeys(args.only or STAGES))
    result = dict(requested=wanted, hashes={}, cases={}, passed=False)
    try:
        for path in (exe, SCRIPT, tests / 'axismeld_panel_isolate_window.py',
                     tests / 'axismeld_hotbox_geometry_fixture.py', tests / 'axismeld_hotbox_image_fixture.py',
                     tests / 'axismeld_monitor_runner.py', tests / 'axismeld_test_environment.py'):
            with path.open('rb') as stream:
                result['hashes'][path.name] = hashlib.file_digest(stream, 'sha256').hexdigest()
        for case in wanted:
            out = root / case
            out.mkdir()
            log = out / 'events.log'
            cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
                   '--window-geometry', '40', '40', *(['990', '730'] if case == 'edge' else ['2040', '1080']), '--python-exit-code', '1',
                   '--python', str(SCRIPT), '--', str(tests), case, 'filtered']
            row = result['cases'][case] = {'passed': False}
            row.update(run_private(cmd, isolated_environment(out), log, timeout=135))
            data = log.read_bytes()
            sys.stdout.buffer.write(data[-1500:])
            sys.stdout.flush()
            states = out / 'states.jsonl'
            row['stages'] = ([json.loads(s)['stage'] for s in states.read_text('utf8').splitlines()]
                             if states.is_file() else [])
            row['passed'] = (row['returncode'] == row['foreground'] == 0 and row['samples'] > 0
                             and row['stages'] == STAGES[case].split()
                             and ('SPACE_WORKFLOW_OK ' + case).encode() in data
                             and not any(tag in data for tag in (b'Traceback', b'Not freed memory blocks',
                                                                 b'ERROR runtime property'))
                             and data.rstrip().endswith(b'Blender quit'))
            if not row['passed']:
                raise SystemExit('Failed ' + case)
        result['passed'] = True
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')


def send(key, value='PRESS'):
    C.window.event_simulate(type=key, value=value, x=pos[0], y=pos[1])


def move(x, y):
    pos[:] = round(x), round(y)
    assert 0 < pos[0] < C.window.width and 0 < pos[1] < C.window.height
    send('MOUSEMOVE', 'NOTHING')
    yield from panel.settle(6)


def shot(stage, **details):
    path = panel.ROOT / (stage + '.png')
    assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
    img = bpy.data.images.load(str(path), check_existing=False)
    try:
        w, h = img.size
        pix = np.empty(w*h*4, dtype=np.float32)
        img.pixels.foreach_get(pix)
        rgb = pix.reshape(h, w, 4)[:, :, :3]
        boxes = observed_menu_rectangles(menu_background_mask(rgb), 19*scale, 14*scale)
        boxes = [b for b in boxes if b[1] >= C.region.y - 1 and
                 b[3] <= C.region.y + C.region.height + 1 and b[3]-b[1] <= 40*scale]
        r, g, b = rgb.transpose(2, 0, 1)
        native = observed_menu_rectangles((r < .16) & (g > .35) & (b > .4), 37*scale, 12*scale)
    finally:
        bpy.data.images.remove(img)
    settings = runtime.current_settings()
    evidence = dict(stage=stage, window=[w, h], region=[C.region.x, C.region.y, C.region.width,
                    C.region.height], xy=pos, rows=settings['rows'], popup=settings['center_rmb_popups'],
                    shading=C.space_data.shading.type, modals=[op.bl_idname for op in C.window.modal_operators],
                    boxes=boxes, native=native, commands=observed, **details)
    with (panel.ROOT / 'states.jsonl').open('a', encoding='utf8') as f:
        print(json.dumps(evidence), file=f)
    assert (HOTBOX in evidence['modals']) == (stage != 'wireframe'), evidence
    return boxes, native


def post(stage, xy, rows=ALL, *, popup=False, zones=False):
    yield from move(*xy)
    raw = json.loads(runtime.snapshot(C))
    groups = {menu['id']: menu for menu in raw['menus']}
    assert raw['settings']['rows'] == rows and raw['settings']['center_rmb_popups'] == popup
    assert all(groups[key]['children'] for key in rows)
    visible = rows[:2] if popup else rows
    counts = {k: len(groups[k]['children']) for k in visible}
    expected = 1 if zones else 3 + sum(counts.values())
    send('SPACE')
    yield from panel.settle(15)
    boxes, _ = shot(stage, expected=expected, counts=counts)
    assert len(boxes) == expected, (stage, len(boxes), expected, boxes)
    assert all(0 <= l < r <= C.window.width and 0 <= b < t <= C.window.height for l,b,r,t in boxes)
    return groups, boxes


def close(button=None):
    send('ESC')
    send('ESC', 'RELEASE')
    if button:
        send(button, 'RELEASE')
    send('SPACE', 'RELEASE')
    yield from panel.settle()
    assert not list(C.window.modal_operators) and not observed


def control(groups, boxes, ids, stage):
    # Use the actual right-hand title bounds. Follow the registered ID path, never label substrings.
    row = [b for b in boxes if b[1] < pos[1] < b[3]]
    assert len(row) == 3, row
    x, y, x1, y1 = row[-1]
    anchor = (x, y, x1-x, y1-y)
    parent = next(n for n in groups['center']['children'] if n['id'] == 'center.controls')
    yield from move((x+x1)/2, (y+y1)/2)
    send('LEFTMOUSE')
    yield from panel.settle()
    native_fixture_surface(None)
    native_fixture_surface((0, 0, C.window.width, C.window.height))
    bounds = (C.region.x, C.region.y, C.region.width, C.region.height)
    for node_id in ids:
        children = parent['children']
        labels = [child['label'] for child in children]
        blf.size(0, C.preferences.ui_styles[0].widget.points * scale)
        page = native_page(anchor, labels, lambda t: blf.dimensions(0, t)[0]/scale + 40,
                           bounds, scale, submenu_indices=[i for i, n in enumerate(children)
                                                          if n['kind'] == 'menu'])
        i = next(i for i,n in enumerate(children) if n['id'] == 'center.controls.' + node_id)
        parent = children[i]
        assert parent['enabled'], parent
        anchor = page['items'][i]
        x,y,w,h = anchor
        print('CONTROL', parent['id'], anchor, flush=True)
        yield from move(x+w/2, y+h/2)
        yield from panel.settle(11)
    shot(stage, target=parent['id'])
    assert parent['kind'] == 'setting'
    send('LEFTMOUSE', 'RELEASE')
    yield from panel.settle()
    send('SPACE', 'RELEASE')
    yield from panel.settle(10)
    assert not list(C.window.modal_operators) and not observed


def rows(center):
    groups, boxes = yield from post('all', center)
    yield from control(groups, boxes, ['fx', 'fx.only'], 'only-menu')
    groups, boxes = yield from post('only', center, ['common', 'pane', 'fx'])
    yield from control(groups, boxes, ['restore_sets'], 'restore-menu')
    groups, _ = yield from post('restored', center)
    controls = next(n for n in groups['center']['children'] if n['id'] == 'center.controls')
    assert not next(n for n in controls['children'] if n['id'].endswith('.restore_sets'))['enabled']
    yield from close()


def stroke(button, stage):
    start = tuple(pos)
    send(button)
    yield from panel.settle()
    _, native = shot(stage)
    # The north action of a marking ring is two 28-unit rows above its center.
    x, y = start[0], start[1] + round(56*scale)
    assert any(l < x < r and b < y < t for l,b,r,t in native), (native, x, y)
    yield from move(x, y)
    assert C.space_data.shading.type == 'SOLID' and not observed
    send(button, 'RELEASE')
    yield from panel.settle()
    send('SPACE', 'RELEASE')
    yield from panel.settle(10)
    shot('wireframe')
    assert C.space_data.shading.type == 'WIREFRAME' and not list(C.window.modal_operators)
    assert observed == [('zone.action.wireframe', ['FINISHED'])], observed


def customized(center):
    base = runtime.marking_settings()
    updated = deepcopy(base)
    slots = ['zone.custom' + str(i) for i in range(1,5)]
    updated['marking_menus'][slots[0]]['actions']['N'] = 'zone.action.wireframe'
    if case == 'rmb':
        updated['center_buttons']['RIGHTMOUSE'] = slots[0]
    else:
        for zone, slot in zip(('north', 'east', 'south', 'west'), slots):
            updated['zone_buttons'][zone + '.LEFTMOUSE'] = slot
    runtime.apply_marking(C, base, updated)
    if case == 'zones':
        runtime.apply_setting(C, 'style', 'zones')
        assert runtime.marking_settings()['zone_buttons'] == updated['zone_buttons']
        yield from post('zones', center, zones=True)
        yield from move(center[0], center[1]+round(116*scale))
        yield from stroke('LEFTMOUSE', 'north')
    else:
        runtime.apply_setting(C, 'center_rmb_popups', 'toggle')
        yield from post('popup-on', center, popup=True)
        send('RIGHTMOUSE')
        yield from panel.settle()
        _, native = shot('popup-list')
        assert any(abs((t-b)/scale - 120) < 10 for l,b,r,t in native), native
        yield from close('RIGHTMOUSE')
        runtime.apply_setting(C, 'center_rmb_popups', 'toggle')
        assert runtime.marking_settings()['center_buttons'] == updated['center_buttons']
        yield from post('popup-off', center)
        yield from stroke('RIGHTMOUSE', 'fallback')


def suite():
    global scale
    yield from panel.settle(9)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.workspace['axismeld_maya_layout'] = 1
    C.preferences.view.language = 'en_US'
    C.preferences.view.use_translate_interface = False
    panel.configure(C.area)
    yield from panel.settle(12)
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    assert not C.preferences.view.use_axismeld_blender_ui
    scale = C.preferences.system.ui_scale
    theme = C.preferences.themes[0].user_interface
    theme.wcol_menu.inner_sel = (.8, .04, .65, 1)
    for palette in (theme.wcol_menu_back, theme.wcol_menu_item):
        palette.inner = palette.inner_sel = (.01, .85, .95, 1)
    runtime.reload_settings(C, session={'schema_version': 1, 'settings': {
        'rows': list(ALL), 'style': 'rows', 'transparency': 0, 'center_rmb_popups': False,
        'appearance': {'theme_background': False, 'background': [204, 10, 166], 'brightness': 0}}})
    original = runtime.dispatch

    def track(ctx, command, **kwargs):
        result = original(ctx, command, **kwargs)
        observed.append((command, sorted(result)))
        return result

    runtime.dispatch = track
    yield from panel.settle()
    r = C.region
    center = r.x + r.width//2, r.y + r.height//2
    try:
        if case == 'rows':
            yield from rows((center[0], r.y + int(.68*r.height)))
        elif case == 'edge':
            assert r.width/scale <= 1050, (r.width, scale)
            pad = round(34*scale)
            for name, point in [('lower-left', (r.x+pad, r.y+pad)),
                                ('upper-right', (r.x+r.width-pad, r.y+r.height-pad))]:
                yield from post(name, point)
                yield from close()
        else:
            yield from customized(center)
    finally:
        runtime.dispatch = original


def tick():
    try:
        win = next(w for w in C.window_manager.windows if not w.parent)
        area = max(panel.views(win), key=lambda a: a.width * a.height)
        with C.temp_override(window=win, area=area, region=panel.region(area)):
            next(steps)
        return .035
    except StopIteration:
        print('SPACE_WORKFLOW_OK', case, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
elif __name__ == '__main__':
    import bpy
    import blf
    import numpy as np
    from axismeld import hotbox_runtime as runtime
    tests, case, mode = sys.argv[-3:]
    sys.path.insert(0, tests)
    import axismeld_panel_isolate_window as panel
    from axismeld_hotbox_image_fixture import menu_background_mask, observed_menu_rectangles
    from axismeld_hotbox_geometry_fixture import native_page, native_fixture_surface

    C = bpy.context
    assert mode == 'filtered' and not bpy.app.timers.is_registered(panel.tick)
    assert not C.preferences.filepaths.use_scripts_auto_execute
    pos, observed = [0, 0], []
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.)
