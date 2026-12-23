# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise normal AxisMeld startup and Blender Local View without an experimental override."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
FLAG = 'AXISMELD_TEST_ISOLATE_COMPONENTS'


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--helpers', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=('switch', 'factory'), default='switch')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment
    from axismeld_monitor_runner import run_private

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    helper = (args.helpers / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    env = {k: v for k, v in isolated_environment(root).items() if k.upper() != FLAG}
    flags = ['--factory-startup'] if args.case == 'factory' else []
    log = root / 'events.log'
    cmd = [str(exe), *flags, '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(helper), args.case, 'filtered']
    result = dict(binary=digest(exe), helper=digest(helper), script=digest(SCRIPT), case=args.case, passed=False)
    try:
        result.update(run_private(cmd, env, log, timeout=150))
        text = log.read_bytes()
        trace = root / 'states.jsonl'
        rows = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        failures = {r['stage']: r['errors'] for r in rows if r['errors']}
        expected = ['startup', 'native-before', 'native-default', 'native-default-exit',
                    'native-explicit', 'native-explicit-exit']
        if args.case == 'switch':
            expected[1:1] = ['maya-before', 'maya-key', 'maya-key-exit', 'switched']
        stages = [r['stage'] for r in rows]
        passed = (result['foreground'] == result['returncode'] == 0 and result['samples'] > 0
                  and b'ISOLATE_DEFAULTS_COMPLETE' in text and b'Traceback' not in text
                  and b'Not freed memory blocks' not in text and text.rstrip().endswith(b'Blender quit')
                  and not failures and stages == expected and all((root / (k + '.png')).is_file() for k in stages))
        result.update(passed=passed, failures=failures, stages=stages)
        sys.stdout.buffer.write(text[-2600:])
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import bpy
from axismeld import face_isolation
from bl_ui import space_axismeld_layout as layout

HELPER, CASE, mode = sys.argv[-3:]
sys.path.insert(0, str(Path(HELPER).parent))
import axismeld_panel_isolate_window as panel

assert Path(panel.__file__).resolve() == Path(HELPER) and not bpy.app.timers.is_registered(panel.tick)
C, ROOT = bpy.context, panel.ROOT
assert mode == 'filtered' and FLAG not in os.environ and not C.preferences.filepaths.use_scripts_auto_execute
assert bpy.app.factory_startup == (CASE == 'factory')


def main_window():
    return next(w for w in C.window_manager.windows if not w.parent and not w.screen.is_temporary)


def viewport():
    win = main_window()
    area = max(panel.views(win), key=lambda a: a.width * a.height)
    return C.temp_override(window=win, area=area, region=panel.region(area))


def durable(state):
    s = state['stable']
    return {k: s[k] for k in ('vertices', 'edges', 'faces', 'attrs', 'hidden')}


def check(stage, maya, *, before=None, local=False, expected=()):
    with viewport():
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / (stage + '.png'))) == {'FINISHED'}
        win, view = C.window, C.space_data
        info = dict(workspace=win.workspace.name, uid=win.workspace.session_uid, screen=win.screen.name,
                    keyconfig=C.window_manager.keyconfigs.active.name, maya=layout.is_maya(C),
                    tagged=layout._tagged(win.workspace), native=C.preferences.view.use_axismeld_blender_ui,
                    factory=bpy.app.factory_startup, override_present=FLAG in os.environ,
                    local=bool(view.local_view), mode=C.mode)
        errors = []
        if info['override_present'] or info['maya'] != maya or info['tagged'] != maya:
            errors.append('layout')
        if info['native'] != (not maya and CASE == 'switch'):
            errors.append('preference')
        if info['keyconfig'] != ('AxisMeld_Maya_2026' if maya else 'Blender'):
            errors.append('keyconfig')
        if info['local'] != local:
            errors.append('local-view')
        if before is not None:
            state = panel.state()
            sh = view.shading
            visible = sorted(o.name for o in C.scene.objects if o.visible_get(view_layer=C.view_layer, viewport=view))
            mask = tuple(view.axismeld_isolate_faces() or ())
            info.update(state=state, visible=visible, mask=mask, expected=expected,
                        shading=sh.type, xray=sh.show_xray, shadows=sh.show_shadows,
                        face_supported=face_isolation.supported(C))
            if sh.type != 'SOLID' or sh.show_xray or sh.show_shadows:
                errors.append('view-setup')
            if visible != (['Panel'] if local else ['Control', 'Panel']):
                errors.append('object-visibility')
            if mask != expected:
                errors.append('face-filter')
            if state != before or state['stable']['hidden'] or state['selection']['FACE'] != [0]:
                errors.append('mesh-or-selection')
            if any(o.hide_get() or o.hide_viewport or o.hide_render for o in C.scene.objects):
                errors.append('object-hidden')
        with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(dict(stage=stage, errors=errors, **info)), file=stream)
        print(stage, info['workspace'], info['keyconfig'], info.get('mask'), errors, flush=True)
        assert not any(e in errors for e in ('layout', 'keyconfig', 'preference')), info
        return info['uid']


def ctrl_one():
    with viewport():
        win, r = C.window, C.region
        point = dict(x=r.x + r.width // 2, y=r.y + r.height // 2)
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', **point)
    yield from panel.settle(5)
    for key, value, ctrl in (('LEFT_CTRL', 'PRESS', True), ('ONE', 'PRESS', True),
                             ('ONE', 'RELEASE', True), ('LEFT_CTRL', 'RELEASE', False)):
        win.event_simulate(type=key, value=value, ctrl=ctrl, **point)
    yield from panel.settle(16)


def switch():
    with viewport():
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        assert bpy.ops.screen.userpref_show(section='INTERFACE') == {'FINISHED'}
    yield from panel.settle(14)
    prefs, area = next((w, a) for w in C.window_manager.windows for a in w.screen.areas if a.type == 'PREFERENCES')
    with C.temp_override(window=prefs, area=area):
        assert bpy.ops.wm.axismeld_interface_mode(native=True) == {'FINISHED'}
    yield from panel.settle(16)
    with C.temp_override(window=prefs, area=area):
        assert bpy.ops.wm.window_close() == {'FINISHED'}
    yield from panel.settle(14)


def suite():
    yield from panel.settle(22)
    config = Path(bpy.utils.user_resource('CONFIG'))
    assert not any((config / file).exists() for file in ('startup.blend', 'userpref.blend'))
    start = check('startup', CASE == 'switch')
    with viewport():
        panel.seed()
        # Leave the product's startup shading and camera untouched.
        if CASE == 'factory':
            panel.configure(C.area)
    yield from panel.settle(14)
    with viewport():
        first = panel.state()
        assert first['selection']['FACE'] == [0] and not first['stable']['hidden']
    if CASE == 'switch':
        check('maya-before', True, before=first)
        yield from ctrl_one()
        check('maya-key', True, before=first, local=True, expected=(0,))
        with viewport():
            assert C.space_data.local_view, 'Ctrl+1 did not enter Local View'
        yield from ctrl_one()
        check('maya-key-exit', True, before=first)
        yield from switch()
        assert check('switched', False) != start
        with viewport():
            assert C.active_object.name == 'Panel' and bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
            panel.configure(C.area)
        yield from panel.settle(14)

    with viewport():
        native = panel.state()
        assert durable(native) == durable(first)
    check('native-before', False, before=native)
    for key, options in (('default', {}), ('explicit', dict(frame_selected=False, allow_empty=True))):
        for active in (True, False):
            with viewport():
                assert bpy.ops.view3d.localview('EXEC_DEFAULT', **options) == {'FINISHED'}
            yield from panel.settle(15)
            check('native-' + key + ('' if active else '-exit'), False, before=native, local=active)
    assert not any((config / file).exists() for file in ('startup.blend', 'userpref.blend'))


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('ISOLATE_DEFAULTS_COMPLETE', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1.0)
