# SPDX-License-Identifier: GPL-2.0-or-later
"""Duplicate a nonempty shelf from the Chinese editor in a narrow private window."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def launch():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--blender', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    p.add_argument('--names-only', action='store_true')
    args = p.parse_args()
    assert sys.platform == 'win32' and __debug__
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    exe = args.blender.resolve(strict=True)
    script = Path(__file__).resolve()
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--factory-startup', '--window-border',
           '--window-geometry', '20', '20', '1024', '768', '--enable-event-simulate',
           '--python-exit-code', '1', '--python', str(script)]
    binary, source = digest(exe), digest(script)
    log = root / 'events.log'
    env = isolated_environment(root)
    env['AXISMELD_TEST_NAMES'] = '1' if args.names_only else ''
    images = ('create', 'created', 'renamed', 'cancel-create', 'native-edit') if args.names_only else (
        'cancel-editor', 'cancel-name', 'copy-editor', 'copy-name', 'typed', 'reloaded')
    result = run_private(cmd, env, log, timeout=90)
    data = log.read_bytes()
    passed = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
              and b'SHELF_DUPLICATE_OK' in data and data.rstrip().endswith(b'Blender quit')
              and not any(k in data for k in (b'Traceback', b'BLI_assert failed', b'Not freed memory blocks'))
              and all((root / (name + '.png')).is_file() for name in images)
              and (binary, source) == (digest(exe), digest(script)))
    result.update(passed=passed, binary=binary, script=source, names_only=args.names_only)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    raise SystemExit(0 if passed else 1)


def wait(n=10):
    for _ in range(n):
        yield


def scenario(root):
    import bpy
    import numpy as np
    ctx = bpy.context
    win = ctx.window
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait()
    bpy.ops.workspace.axismeld_maya_layout()
    yield from wait(22)
    from bl_ui import space_axismeld_shelf as shelf
    path = shelf.path().resolve()
    assert path.is_relative_to(root)
    backup = path.with_suffix('.json.bak')
    tab, name = 'Animation', 'review'
    gear, target = (19, 84), (405, 206)
    ok = {'FINISHED'}
    edit = bpy.ops.wm.axismeld_shelf_edit

    def log(stage, **fields):
        row = dict(stage=stage, active=shelf.active(ctx), tabs=list(shelf.pages()),
                   modals=[op.bl_idname for op in win.modal_operators], **fields)
        with (root / 'events.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(row, ensure_ascii=False), file=stream)

    def event(point, key='MOUSEMOVE', value='NOTHING', **kw):
        log('event', point=point, key=key, value=value, **kw)
        win.event_simulate(type=key, value=value, x=point[0], y=win.height-point[1], **kw)
        yield from wait(4)

    def tap(point, key, **kw):
        yield from event(point, key, 'PRESS', **kw)
        yield from event(point, key, 'RELEASE')

    def click(point):
        yield from event(point)
        yield from tap(point, 'LEFTMOUSE')

    def shot(label):
        image = root / (label + '.png')
        assert bpy.ops.screen.screenshot(filepath=str(image)) == ok
        log(label)
        return image

    def field(label):
        # Locate the factory dialog's blue OK button, below the sole text input.
        image = bpy.data.images.load(str(shot(label)), check_existing=False)
        try:
            w, h = image.size
            rgb = np.asarray(image.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1]
            r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
            blue = (b > .25) & (b > 1.35*g) & (g > 1.2*r)
            hits = []
            for y in range(65, min(420, h)):
                bounds = np.flatnonzero(np.diff(np.r_[False, blue[y], False])).reshape(-1, 2)
                for left, right in bounds:
                    if 116 <= right-left <= 152 and 160 <= left < 440:
                        hits.append((int(left), y))
            if not hits:
                return None
            x, y = (int(n) for n in np.median(hits, axis=0))
            assert sum(abs(a-x) <= 4 and abs(b-y) <= 12 for a, b in hits) >= 5, hits
            log('field', ok=[x, y], input=[x+195, y-30])
            return x + 195, y - 30
        finally:
            bpy.data.images.remove(image)

    def open_dialog(label):
        yield from click(gear)
        # Shelf Tabs, Button Display, Shelf Editor. Do not follow the
        # previous fixed row position into the display-style submenu.
        for key in ('HOME', 'DOWN_ARROW', 'DOWN_ARROW', 'RIGHT_ARROW'):
            yield from tap(gear, key)
        yield from wait(12)
        # Move left, move right, create after, duplicate. Use the keyboard
        # highlight so translation and menu width do not move the target.
        for key in ('HOME', 'DOWN_ARROW', 'DOWN_ARROW', 'DOWN_ARROW'):
            yield from tap(gear, key)
        shot(label + '-editor')
        yield from tap(target, 'RET')
        yield from wait()
        point = field(label + '-name')
        assert point, 'Naming dialog missing'
        return point

    def state():
        return ctx.workspace, ctx.workspace.tools.from_space_view3d_mode('OBJECT').idname, ctx.selected_objects

    log('setup', size=[win.width, win.height], locale=bpy.app.translations.locale)
    assert bpy.app.translations.locale == 'zh_HANS' and 900 <= win.width <= 1024 and win.height >= 650
    original = state()
    assert bpy.ops.wm.axismeld_shelf_tab(tab=tab) == ok
    if os.environ.get('AXISMELD_TEST_NAMES') == '1':
        # Exercise the real text control, including shortcut letters and Numpad Enter.
        def type_name(text):
            for letter in text:
                yield from tap(target, letter.upper(), unicode=letter)

        before = list(shelf.pages().items())
        yield from event(target)
        assert edit('INVOKE_DEFAULT', action='new', tab=tab) == {'RUNNING_MODAL'}
        yield from wait()
        shot('create')
        yield from type_name('qwer')
        yield from tap(target, 'NUMPAD_ENTER')
        yield from wait()
        assert list(shelf.pages().items()) == before + [('qwer', [])] and shelf.active(ctx) == 'qwer'
        shot('created')
        saved = path.read_bytes()
        assert edit('INVOKE_DEFAULT', action='rename', tab='qwer') == {'RUNNING_MODAL'}
        yield from wait()
        yield from type_name('customized')
        yield from tap(target, 'RET')
        yield from wait()
        assert list(shelf.pages().items()) == before + [('customized', [])]
        assert shelf.active(ctx) == 'customized' and backup.read_bytes() == saved
        shot('renamed')
        locked = path.read_bytes(), backup.read_bytes()
        assert edit('INVOKE_DEFAULT', action='new_after', tab='customized', index=len(before)) == {'RUNNING_MODAL'}
        yield from wait()
        yield from type_name('draft')
        yield from tap(target, 'ESC')
        yield from wait()
        assert (path.read_bytes(), backup.read_bytes()) == locked and shelf.active(ctx) == 'customized'
        shot('cancel-create')

        calls = []

        class WM_OT_test_shelf_form(bpy.types.Operator):
            bl_idname = 'wm.test_shelf_form'
            bl_label = 'Test Native Dialog'
            first: bpy.props.StringProperty()
            second: bpy.props.StringProperty(default='kept')

            def invoke(self, context, event):
                return context.window_manager.invoke_props_dialog(self)

            def draw(self, context):
                row = self.layout.row()
                row.activate_init = True
                row.prop(self, 'first')
                self.layout.prop(self, 'second')

            def execute(self, context):
                calls.append([self.first, self.second])
                return {'FINISHED'}

        bpy.utils.register_class(WM_OT_test_shelf_form)
        assert bpy.ops.wm.test_shelf_form('INVOKE_DEFAULT') == {'RUNNING_MODAL'}
        yield from wait()
        yield from type_name('native')
        yield from tap(target, 'RET')
        yield from wait()
        assert not calls
        shot('native-edit')
        yield from tap(target, 'RET')
        yield from wait()
        assert calls == [['native', 'kept']]
        bpy.utils.unregister_class(WM_OT_test_shelf_form)
        assert state() == original and not win.modal_operators
        assert (path.read_bytes(), backup.read_bytes()) == locked
        log('names-verified', calls=calls, profile=digest(path))
        return
    assert bpy.ops.screen.axismeld_bar(element='TABS') == ok
    for _ in range(2):
        assert edit(action='separator') == ok
    yield from wait()
    before = {k: v.copy() for k, v in shelf.pages().items()}
    disk = path.read_bytes(), backup.read_bytes()
    assert len(before[tab]) == 8 and before[tab][-2:] == ['|', '|']
    yield from open_dialog('cancel')
    yield from tap(target, 'ESC')
    yield from wait()
    assert field('cancelled') is None
    assert disk == (path.read_bytes(), backup.read_bytes())
    assert shelf.active(ctx) == tab and list(shelf.pages().items()) == list(before.items())
    point = yield from open_dialog('copy')
    # The name field should have keyboard focus immediately after posting.
    for char in name:
        yield from tap(point, char.upper(), unicode=char)
    shot('typed')
    yield from tap(point, 'RET')
    yield from wait()
    assert field('after-enter') is None, 'Enter must finish the single-field prompt'
    shot('confirmed')
    wanted = list(before.items())
    wanted.insert(list(before).index(tab)+1, (name, before[tab].copy()))
    assert list(shelf.pages().items()) == wanted and shelf.active(ctx) == name
    assert backup.read_bytes() == disk[0]
    assert edit(action='remove', index=7, expected='|') == ok
    wanted[list(before).index(tab)+1][1].pop()
    assert list(shelf.pages().items()) == wanted
    assert list(json.loads(path.read_bytes())['shelves'].items()) == wanted
    saved = path.read_bytes(), backup.read_bytes()
    assert edit(action='reload') == ok
    yield from wait()
    shot('reloaded')
    assert (path.read_bytes(), backup.read_bytes()) == saved
    assert list(shelf.pages().items()) == wanted and shelf.active(ctx) == name
    assert state() == original and not win.modal_operators and ctx.workspace['axismeld_hidden_bars'] == 4
    log('verified', source=shelf.pages()[tab], copy=shelf.pages()[name], profile=digest(path))


def start():
    import bpy
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
    assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(root)
    assert not bpy.data.filepath and bpy.context.preferences.system.ui_scale == 1.0
    prefs = bpy.context.preferences
    prefs.use_preferences_save = False
    prefs.view.show_splash = prefs.view.show_tooltips = False
    prefs.view.language = 'zh_HANS'
    prefs.view.use_translate_interface = True
    steps = scenario(root)

    def tick():
        try:
            next(steps)
            return .025
        except StopIteration:
            print('SHELF_DUPLICATE_OK', flush=True)
            bpy.ops.wm.quit_blender()
        except BaseException:
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)
    bpy.app.timers.register(tick, first_interval=1)


if __name__ == '__main__':
    start() if 'bpy' in sys.modules else launch()
