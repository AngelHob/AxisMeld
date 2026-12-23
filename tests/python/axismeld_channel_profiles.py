# SPDX-License-Identifier: GPL-2.0-or-later
"""Incremental Channel Box checks. Run on one temporary private Windows desktop."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback

CASES = ('relative', 'clipboard', 'filter', 'keys')
OK, NO = {'FINISHED'}, {'CANCELLED'}


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def launch():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--blender', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    p.add_argument('--only', nargs='+', choices=CASES)
    args = p.parse_args()
    assert __debug__ and sys.platform == 'win32'
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    exe, root, script = args.blender.resolve(strict=True), args.output.resolve(), Path(__file__).resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    cases = [c for c in CASES if not args.only or c in args.only]
    env = isolated_environment(root)
    env['AXM_CHANNEL_CASES'] = ' '.join(cases)
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-border', '--window-geometry', '70', '70', '1440', '900',
           '--python-exit-code', '1', '--python', str(script)]
    log = root / 'events.log'
    result = dict(passed=False, cases=cases, binary=digest(exe), script=digest(script))
    try:
        result.update(run_private(cmd, env, log, timeout=150))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-1400:])
        events = root / 'events.jsonl'
        rows = [json.loads(s) for s in events.read_text('utf8').splitlines()] if events.exists() else []
        result['completed'] = [r['case'] for r in rows if r['step'] == 'passed']
        result['passed'] = (result['completed'] == cases and result['binary'] == digest(exe)
                            and result['script'] == digest(script) and result['samples'] > 0
                            and result['returncode'] == result['foreground'] == 0
                            and b'CHANNEL_PROFILES_OK' in data and data.rstrip().endswith(b'Blender quit')
                            and not any(t in data for t in (b'Traceback', b'BLI_assert failed',
                                                            b'Not freed memory blocks', b'ERROR runtime property')))
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def wait(n=6):
    for _ in range(n):
        yield


def objects():
    # Undo replaces RNA wrappers.
    return tuple(bpy.data.objects[name] for name in NAMES)


def values():
    return [(o.location.x, o.scale.y) for o in objects()]


def record(step, **extra):
    with (ROOT / 'events.jsonl').open('a', encoding='utf8') as out:
        print(json.dumps(dict(case=CASE, step=step, values=values(),
                              active=C.view_layer.objects.active.name,
                              selected=sorted(o.name for o in C.view_layer.objects if o.select_get()),
                              **extra), ensure_ascii=False), file=out)


def select(active, *others):
    for o in C.view_layer.objects:
        o.select_set(o in (active, *others))
    C.view_layer.objects.active = active
    C.view_layer.update()
    AREA.tag_redraw()


def override():
    return C.temp_override(window=WIN, area=AREA, region=UI)


def shot(name):
    with override():
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / (CASE+'-'+name+'.png'))) == OK


def point(row, numeric=False):
    scale = C.preferences.system.ui_scale
    # The fixed Channel Box has separate control, menu and object-name rows.
    if row < 0:
        return UI.x + round((100 if row == -1 else 38) * scale), UI.y + UI.height - round(38 * scale)
    x = round(UI.width * (.545 if numeric else .19))
    return UI.x + x, UI.y + UI.height - round((99 + 20 * row) * scale)


def send(pos, key, val, **kw):
    WIN.event_simulate(type=key, value=val, x=pos[0], y=pos[1], **kw)


def tap(pos, key, text='', **mods):
    for flag in mods:
        send(pos, 'LEFT_'+flag.upper(), 'PRESS', **mods)
        yield from wait(2)
    if key in {'LEFTMOUSE', 'RIGHTMOUSE', 'Z'}:
        send(pos, 'MOUSEMOVE', 'NOTHING', **mods)
        yield from wait(3)
    send(pos, key, 'PRESS', **mods, **({'unicode': text} if text else {}))
    yield from wait(2)
    send(pos, key, 'RELEASE', **mods)
    yield from wait(2)
    for flag in mods:
        send(pos, 'LEFT_'+flag.upper(), 'RELEASE')
        yield from wait(2)


def numeric(text, expected, alt=False):
    pos = point(0, True)
    yield from tap(pos, 'LEFTMOUSE', **({'alt': True} if alt else {}))
    codes = {'*': 'EIGHT', '+': 'EQUAL', '=': 'EQUAL', '-': 'MINUS', '/': 'SLASH',
             '0': 'ZERO', '1': 'ONE', '2': 'TWO', '5': 'FIVE', 'c': 'C', 'm': 'M'}
    for ch in text:
        yield from tap(pos, codes[ch], ch, **({'shift': True} if ch in '+*' else {}))
    shot('typing-'+str(len(list(ROOT.glob('relative-typing-*.png')))))
    yield from tap(pos, 'RET')
    yield from wait()
    record('input', text=text, alt=alt)
    assert values() == list(zip(expected, (3, 6, 9))), (text, values(), expected)


def relative():
    a, b, c = objects()
    a.location.x = 0
    c.lock_location[0] = True
    select(a, b, c)
    C.scene.unit_settings.system = 'METRIC'
    C.scene.unit_settings.scale_length = 1
    yield from wait()
    assert bpy.ops.ed.undo_push(message='Relative multiply') == OK
    yield from numeric('*=2', (0, 8, 8))
    yield from tap(point(0), 'Z', ctrl=True)
    yield from wait()
    record('undo')
    assert values() == [(0, 3), (4, 6), (8, 9)]
    a, b, c = objects()
    assert c.lock_location[0] and C.view_layer.objects.active == a and all(o.select_get() for o in objects())
    yield from numeric('+=25cm', (.25, 4.25, 8))
    yield from numeric('-=1', (-.75, 4.25, 8), alt=True)
    yield from numeric('/=0', (-.75, 4.25, 8))
    select(b)
    yield from wait()
    yield from numeric('/=2', (-.75, 2.125, 8))
    C.scene.unit_settings.system = 'NONE'


def view():
    with override():
        return dock._channel_view(C, dock._channel_token(C))


def show(mode):
    with override():
        token = dock._channel_token(C)
        assert bpy.ops.ui.axismeld_channel_filter(token=token, display=dock._channel_stamp(C, token),
                                               mode=mode) == OK
    yield from wait()
    record('filter', state=view())
    assert view()[0] == mode


def capture(operation, row=-1):
    # As in axismeld_channel_actions: forward real UILayout calls and retain only scalar fields.
    draw = dock._channel_menu
    observed = []

    class Forward:
        def __init__(self, layout):
            object.__setattr__(self, 'layout', layout)

        def __getattr__(self, name):
            return getattr(self.layout, name)

        def __setattr__(self, name, value):
            setattr(self.layout, name, value)

        def row(self, *args, **kwargs):
            return Forward(self.layout.row(*args, **kwargs))

        def operator(self, name, **kwargs):
            prop = self.layout.operator(name, **kwargs)
            if name == 'ui.axismeld_channel_action':
                writers.append(prop)
            return prop

    writers = []

    def watch(layout, context, clicked=None, *, section='ALL'):
        writers.clear()
        draw(Forward(layout), context, clicked, section=section)
        if clicked == (None if row < 0 else row):
            for prop in writers:
                if prop.operation == operation:
                    observed.append({k: getattr(prop, k) for k in
                                     ('operation', 'mask', 'token', 'display', 'targets',
                                      'paste_row', 'clipboard_stamp')})
        writers.clear()

    dock._channel_menu = watch
    try:
        yield from tap(point(row), 'LEFTMOUSE' if row < 0 else 'RIGHTMOUSE')
        yield from wait()
        shot(operation+'-'+str(row))
    finally:
        dock._channel_menu = draw
    yield from tap(point(row), 'ESC')
    yield from wait()
    assert observed and all(r == observed[0] for r in observed), observed
    return observed[0]


def execute(props, expected=OK):
    with override():
        result = bpy.ops.ui.axismeld_channel_action('EXEC_DEFAULT', True, **props)
    record(props['operation'], result=sorted(result), mask=props['mask'])
    assert result == expected, (result, expected)


def copy(mask):
    with override():
        token = dock._channel_token(C)
        assert bpy.ops.ui.axismeld_copy_channels(token=token, display=dock._channel_stamp(C, token), mask=mask) == OK


def clipboard():
    a, b, c = objects()
    copy(129)
    wanted = {('location', 0): 2, ('scale', 1): 3}
    assert dock._channel_clipboard == wanted
    select(b)
    yield from wait()
    yield from tap(point(7), 'LEFTMOUSE')
    assert view()[2] == 128
    single = yield from capture('PASTE', 0)
    assert single['mask'] == 1 and single['paste_row'] == 0 and single['clipboard_stamp']
    execute(single)
    assert values() == [(2, 3), (2, 6), (8, 9)] and view()[2] == 128
    header = yield from capture('PASTE')
    assert header['paste_row'] == -1
    copy(128)
    execute(header, NO)
    assert values()[1] == (2, 6)
    select(a)
    copy(129)
    select(b)
    yield from show('SELECTED')
    assert view()[1] == 128
    b.location.x = 4
    C.view_layer.update()
    execute((yield from capture('PASTE')))
    assert values() == [(2, 3), (4, 3), (8, 9)] and dock._channel_clipboard == wanted
    yield from show('ALL')


def filters():
    a, b, c = objects()
    baseline = values()
    yield from show('KEYED')
    assert view()[1] == 0
    shot('empty')
    yield from show('ALL')
    yield from tap(point(0), 'LEFTMOUSE')
    yield from tap(point(7), 'LEFTMOUSE', ctrl=True)
    assert view()[2] == 129
    yield from show('SELECTED')
    yield from tap(point(0), 'LEFTMOUSE')
    yield from tap(point(1), 'LEFTMOUSE', shift=True)
    assert view()[1:3] == (129, 129)
    shot('sparse')
    with override():
        token = dock._channel_token(C)
        assert bpy.ops.ui.axismeld_channel_action(operation='RESET', token=token, mask=2,
                                              display=repr(view()), targets=dock._channel_targets(C)) == NO
    yield from show('ALL')
    a.lock_scale[1] = True
    yield from show('UNLOCKED')
    assert view()[1] == 511-128
    assert a.keyframe_insert(data_path='scale', index=1, frame=1)
    yield from show('KEYED')
    assert view()[1] == 128 and values() == baseline
    yield from show('ALL')
    assert view()[1] == 511


def curves(obj):
    from bpy_extras.anim_utils import action_get_channelbag_for_slot
    data = obj.animation_data
    if not data or not data.action:
        return {}
    bag = action_get_channelbag_for_slot(data.action, data.action_slot)
    return {(fc.data_path, fc.array_index): [tuple(p.co) for p in fc.keyframe_points] for fc in bag.fcurves}


def keys():
    a, b, c = objects()
    b.rotation_mode = 'QUATERNION'
    b.lock_location[1] = True
    select(a, b)
    C.scene.frame_set(11, subframe=.25)
    yield from wait()
    yield from tap(point(0), 'LEFTMOUSE')
    yield from show('SELECTED')
    assert view()[1:3] == (1, 1)
    old = yield from capture('KEY_ALL', -2)
    C.scene.frame_set(11, subframe=.5)
    yield from wait()
    execute(old, NO)
    assert not any(curves(o) for o in objects())
    fresh = yield from capture('KEY_ALL', -2)
    assert old['targets'] != fresh['targets']
    assert bpy.ops.ed.undo_push(message='Key all transforms') == OK
    execute(fresh)
    yield from wait()
    for obj, rotation, count in ((a, 'rotation_euler', 3), (b, 'rotation_quaternion', 4)):
        wanted = {(path, i): [(11.5, getattr(obj, path)[i])]
                  for path, n in (('location', 3), (rotation, count), ('scale', 3)) for i in range(n)
                  if not (obj == b and path == 'location' and i == 1)}
        actual = curves(obj)
        record('keys', object=obj.name, channels=[f'{p}[{i}]' for p, i in actual])
        assert actual == wanted, (actual, wanted)
    assert not curves(c) and view()[1:3] == (1, 1)
    shot('keyed')
    yield from tap(point(0), 'Z', ctrl=True)
    yield from wait()
    assert not any(curves(o) for o in objects())
    assert C.scene.frame_current == 11 and C.scene.frame_subframe == .5
    assert objects()[1].lock_location[1] and view()[1:3] == (1, 1)
    yield from show('ALL')


def suite():
    global CASE, NAMES, WIN, AREA, UI
    WIN, = C.window_manager.windows
    assert WIN.workspace.get('axismeld_maya_layout')
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    AREA = next(a for a in WIN.screen.areas if a.type == 'VIEW_3D')
    UI = next(r for r in AREA.regions if r.type == 'UI')
    assert UI.active_panel_category == 'Channel Box' and UI.width > 120
    tasks = dict(relative=relative, clipboard=clipboard, filter=filters, keys=keys)
    for CASE in os.environ['AXM_CHANNEL_CASES'].split():
        NAMES = tuple(CASE+'_'+s for s in ('Active', 'Other', 'Guard'))
        C.scene.tool_settings.use_keyframe_insert_auto = False
        for n, x, y in zip(NAMES, (2, 4, 8), (3, 6, 9)):
            ob = bpy.data.objects['Cube'].copy()
            ob.name = n
            ob.location = (x, 7, 0)
            ob.scale = (1, y, 1)
            ob.rotation_mode = 'XYZ'
            C.scene.collection.objects.link(ob)
        C.view_layer.update()
        select(objects()[0])
        yield from wait(12)
        record('start')
        assert view()[:3] == ('ALL', 511, 0)
        yield from tasks[CASE]()
        yield from wait()
        assert not WIN.modal_operators and not bpy.data.filepath
        assert all(o.location.y == 7 for o in objects())
        record('passed')


def start():
    global C, ROOT
    C = bpy.context
    ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
    assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    C.preferences.use_preferences_save = False
    C.preferences.view.show_splash = C.preferences.view.show_tooltips = False
    C.preferences.view.language = 'en_US'
    C.preferences.edit.use_global_undo = True
    steps = suite()

    def tick():
        try:
            next(steps)
            return .035
        except StopIteration:
            print('CHANNEL_PROFILES_OK', flush=True)
            bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        except BaseException:
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)
    bpy.app.timers.register(tick, first_interval=1)


if __name__ == '__main__':
    if 'bpy' in sys.modules:
        import bpy
        from bl_ui import space_axismeld_dock as dock
        start()
    else:
        launch()
