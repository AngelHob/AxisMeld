# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the Sets filter and viewport shortcuts on a private Windows desktop."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    if sys.platform != 'win32':
        raise SystemExit('This test requires a Windows private desktop')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--blender', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    args = p.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment
    from axismeld_monitor_runner import run_private
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    binary = args.blender.resolve(strict=True)
    cmd = [str(binary), '--offline-mode', '--disable-autoexec',
           '--enable-event-simulate', '--window-border', '--window-geometry', '70', '70', '1440', '900',
           '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    env = isolated_environment(root)
    result = run_private(cmd, env, log, timeout=180)
    with binary.open('rb') as stream:
        result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    data = log.read_bytes()
    path = root / 'events.json'
    cases = json.loads(path.read_text(encoding='utf8')) if path.exists() else {}
    result['cases'] = len(cases)
    result['failures'] = [label for label, record in cases.items() if not record['passed']]
    result['passed'] = (len(cases) == 5 and not result['returncode'] and
                        not result['foreground'] and not result['failures'] and
                        b'AXISMELD_SET_FOCUS_COMPLETE' in data and b'Traceback' not in data)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(data)
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)

import bpy
from axismeld import menubar_runtime
from bl_ui import space_axismeld_sets as editor

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False
C.preferences.view.language = 'zh_HANS'
C.preferences.view.use_translate_interface = True
C.preferences.edit.use_global_undo = True
records = {}


def settle(n=5):
    for _ in range(n):
        yield


def sidebar(window):
    area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    ui = next(r for r in area.regions if r.type == 'UI')
    main = next(r for r in area.regions if r.type == 'WINDOW')
    return area, ui, main


def event(window, point, kind, value, **kwargs):
    window.event_simulate(x=point[0], y=point[1], type=kind, value=value, **kwargs)


def key(window, point, kind, char='', **mods):
    event(window, point, kind, 'PRESS', **({'unicode': char} if char else {}), **mods)
    yield from settle(2)
    event(window, point, kind, 'RELEASE', **mods)
    yield from settle(5)


def snap(window, label):
    with C.temp_override(window=window):
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / (label + '.png'))) == {'FINISHED'}


def read(window):
    area, ui, main = sidebar(window)
    tool = C.workspace.tools.from_space_view3d_mode(C.mode, create=False)
    return dict(page=ui.active_panel_category, visible=area.spaces.active.show_region_ui,
                selected=sorted(item.name for item in C.selected_objects),
                tool=tool.idname, obj=C.active_object.name, x=C.active_object.location.x,
                name=C.view_layer.name, lock=C.active_object.lock_location[0], mode=C.mode,
                hidden=C.active_object.hide_viewport)


def save(label, value, passed):
    records[label] = dict(value, passed=passed)
    (ROOT / 'events.json').write_text(json.dumps(records, indent=2), encoding='utf8')
    print('PASS' if passed else 'FAIL', label, flush=True)


def select_page(w, page):
    area, ui, main = sidebar(w)
    if ui.active_panel_category != page:
        ui.active_panel_category = page
        yield from settle(10)
    assert ui.active_panel_category == page and ui.width >= 200
    with C.temp_override(window=w, area=area, region=main):
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
    yield from settle(3)


def hover(w, point):
    event(w, point, 'MOUSEMOVE', 'NOTHING')
    yield from settle(4)


def point_at(w, px, py):
    _, ui, _ = sidebar(w)
    scale = C.preferences.system.ui_scale
    x = ui.x + round(px * scale)
    y = ui.y + (ui.height if py > 0 else 0) - round(py * scale)
    assert ui.x < x < ui.x + ui.width and ui.y < y < ui.y + ui.height
    return x, y


def seed_history(label):
    for value in (1, 7):
        C.active_object.location.x = value
        C.view_layer.update()
        assert bpy.ops.ed.undo_push(message=label + str(value)) == {'FINISHED'}


def current(w):
    area, _, main = sidebar(w)
    with C.temp_override(window=w, area=area, region=main):
        return dict(read(w), query=editor.state(C).query)


def text_history(w, point, native):
    label = 'text-shift-z' if native else 'text-y'
    seed_history(label)
    yield from hover(w, point)
    yield from key(w, point, 'Z', ctrl=True)
    original = read(w)
    data = dict(point=point, before=current(w))
    passed = original['x'] == 1 and original['tool'] == 'builtin.select_box'
    yield from key(w, point, 'LEFTMOUSE')
    yield from key(w, point, 'TWO', '2')
    yield from key(w, point, 'A', ctrl=True)
    typed = ''
    for char in 'wer':
        yield from key(w, point, char.upper(), char)
        typed += char
        data[char] = current(w)
        passed &= data[char] == dict(original, query=typed)
    snap(w, label + '-typed')
    yield from key(w, point, 'Z', ctrl=True)
    data['undo'] = current(w)
    passed &= read(w) == original and data['undo']['query'] != typed
    yield from key(w, point, 'Z' if native else 'Y', ctrl=True, shift=native)
    data['redo'] = current(w)
    snap(w, label + '-redo')
    yield from key(w, point, 'RET')
    data['after'] = current(w)
    save(label, data, passed and data['after'] == data['redo'] == dict(original, query=typed))


def shortcuts(w, point, label):
    if label == 'blank':
        seed_history(label)
        yield from hover(w, point)
    # After Return send the first tool key without any intervening mouse movement.
    wanted = current(w)
    data = dict(point=point, before=wanted.copy())
    passed = wanted['page'] == 'Sets' and wanted['tool'] == 'builtin.select_box'
    for kind, tool in zip('WERQ', ('move', 'rotate', 'scale', 'select_box')):
        yield from key(w, point, kind, kind.lower())
        data[kind] = current(w)
        wanted['tool'] = 'builtin.' + tool
        passed &= data[kind] == wanted
    if label == 'blank':
        for kind, x in (('Z', 1), ('Y', 7)):
            yield from key(w, point, kind, ctrl=True)
            data[kind] = current(w)
            wanted['x'] = x
            passed &= data[kind] == wanted
    save(label, data, passed)
    snap(w, label)


def native_interface(w):
    with C.temp_override(window=w):
        assert bpy.ops.screen.userpref_show(section='INTERFACE') == {'FINISHED'}
    yield from settle(12)
    prefs, area = next((win, a) for win in C.window_manager.windows for a in win.screen.areas if a.type == 'PREFERENCES')
    with C.temp_override(window=prefs, area=area):
        assert bpy.ops.wm.axismeld_interface_mode(native=True) == {'FINISHED'}
    yield from settle(12)
    with C.temp_override(window=prefs, area=area):
        assert bpy.ops.wm.window_close() == {'FINISHED'}
    yield from settle(12)
    assert C.preferences.view.use_axismeld_blender_ui
    assert C.window_manager.keyconfigs.active.name == 'Blender'
    area, ui, main = sidebar(w)
    area.spaces.active.show_region_ui = True
    yield from settle(12)
    yield from select_page(w, 'Item')
    point = point_at(w, 55, -60)
    yield from hover(w, point)
    before = read(w)
    data = {'before': before}
    for kind in ('W', 'E', 'R', 'A'):
        yield from key(w, point, kind, ctrl=kind == 'A')
        data[kind] = read(w)
        yield from key(w, point, 'ESC')
    save('native-interface', data, all(data[kind] == dict(before, tool='builtin.select_circle')
                                       for kind in ('W', 'E', 'R', 'A')))


def suite():
    w = C.window
    assert w.workspace.get('axismeld_maya_layout')
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    yield from settle(10)
    area, _, main = sidebar(w)
    with C.temp_override(window=w, area=area, region=main):
        source = menubar_runtime.source_token(C)
        assert bpy.ops.object.axismeld_set_editor('EXEC_DEFAULT', source=source, action='OPEN') == {'FINISHED'}
    yield from settle(16)
    assert read(w)['page'] == 'Sets' and read(w)['visible']
    yield from select_page(w, 'Sets')
    point = point_at(w, 115, 45)
    snap(w, 'open')
    yield from text_history(w, point, native=False)
    yield from text_history(w, point, native=True)
    yield from shortcuts(w, point, 'filter')
    yield from shortcuts(w, point_at(w, 55, -60), 'blank')
    yield from native_interface(w)


steps = suite()


def tick():
    try:
        next(steps)
        return .032
    except StopIteration:
        print('AXISMELD_SET_FOCUS_COMPLETE', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=.9)
