# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Pin a private fixture's sidebar, restart and target two independent real viewports."""
import argparse
import json
import os
from pathlib import Path
import sys
import traceback


TAB = '插件测试架'
CATEGORY = 'AX Fixture'
SAMPLE = 'axismeld_test_shelf_sample'
OTHER = 'axismeld_test_shelf_foreign'
KEY = f'sidebar:{SAMPLE}:VIEW3D_PT_{SAMPLE}:{CATEGORY}'
FIXTURE = '''bl_info = {{"name": "{name}", "blender": (4, 3, 0), "category": "3D View"}}
import bpy
visible = True

class VIEW3D_PT_{name}(bpy.types.Panel):
    bl_label = "Fixture Panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "{category}"

    @classmethod
    def poll(cls, context):
        return visible

    def draw(self, context):
        self.layout.label(text="{name}")

def register():
    bpy.utils.register_class(VIEW3D_PT_{name})

def unregister():
    bpy.utils.unregister_class(VIEW3D_PT_{name})
'''


def launch():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment, gpu_backend_args

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    addons = Path(env['BLENDER_USER_SCRIPTS']) / 'addons'
    addons.mkdir()
    for name in (SAMPLE, OTHER):
        (addons / (name + '.py')).write_text(FIXTURE.format(name=name, category=CATEGORY), encoding='utf8')
    command = [str(args.blender.resolve(strict=True)), '--offline-mode', '--disable-autoexec',
               *gpu_backend_args(env), '--window-geometry', '80', '80', '1680', '980',
               '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    for phase in ('SEED', 'RESTART'):
        if phase == 'RESTART':
            # Hold only the fixture outside the add-ons directory until explicitly reinstalled.
            (addons / (SAMPLE + '.py')).rename(root / 'fixture.held')
        env['AXISMELD_SHELF_PHASE'] = phase
        log = root / (phase.lower() + '.log')
        status = run_private(command, env.copy(), log)
        output = log.read_bytes()
        sys.stdout.buffer.write(output)
        print(status, flush=True)
        if status['returncode'] or b'Traceback' in output or f'SHELF_PLUGIN_{phase}_PASS'.encode() not in output:
            raise SystemExit(1)


def suite(phase):
    import addon_utils
    import bpy
    from axismeld import interface_switch, menubar_runtime, shelf_plugins
    from bl_ui import space_axismeld_dock as dock, space_axismeld_shelf as shelf

    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    addons = (Path(os.environ['BLENDER_USER_SCRIPTS']) / 'addons').resolve(strict=True)
    assert os.environ['AXISMELD_TEST_DESKTOP'] and not bpy.app.background and not bpy.app.factory_startup
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
    assert addons.is_relative_to(root) and shelf.path().resolve().is_relative_to(root)
    assert not bpy.app.online_access and not bpy.data.filepath and phase in {'SEED', 'RESTART'}
    ctx = bpy.context
    ctx.preferences.use_preferences_save = False
    ctx.preferences.view.show_splash = False
    assert SAMPLE not in sys.modules and OTHER not in sys.modules
    sys.path.insert(0, str(addons))
    yield .5
    manager = ctx.window_manager
    main, = (w for w in manager.windows if not w.parent)

    def enable(name):
        module = addon_utils.enable(name, default_set=False)
        assert module and Path(module.__file__).resolve() == addons / (name + '.py')
        assert module.__addon_enabled__

    def reason():
        return shelf_plugins.Catalog(bpy.types, main.workspace).reason(KEY)

    def press(win, token='', *, pin=False, expected='FINISHED'):
        with ctx.temp_override(window=win):
            result = bpy.ops.wm.axismeld_shelf_plugin(
                'EXEC_DEFAULT', False, pin=pin, token=token, axismeld_shelf_index=-1 if pin else 0,
                axismeld_shelf_key=KEY, axismeld_shelf_revision=shelf._drag_token(TAB))
            assert result == {expected}, (result, expected, win.screen.name, reason())

    if phase == 'SEED':
        assert TAB not in shelf.pages() and not shelf._problem
        enable(SAMPLE)
        assert not reason(), reason()
        with ctx.temp_override(window=main):
            assert bpy.ops.wm.axismeld_shelf_edit('EXEC_DEFAULT', False, action='new', name=TAB) == {'FINISHED'}
        press(main, pin=True)
        press(main, pin=True, expected='CANCELLED')
        assert shelf.pages()[TAB] == [KEY]
        assert json.loads(shelf.path().read_bytes())['schema_version'] == 5
        addon_utils.disable(SAMPLE, default_set=False)
        assert reason() and shelf.pages()[TAB] == [KEY]
        return

    assert shelf.pages()[TAB] == [KEY] and reason() and not shelf._problem
    with ctx.temp_override(window=main):
        assert bpy.ops.wm.axismeld_shelf_tab('EXEC_DEFAULT', False, tab=TAB) == {'FINISHED'}
        assert bpy.ops.wm.window_new_main('EXEC_DEFAULT', False) == {'FINISHED'}
    yield .6
    other, = (w for w in manager.windows if w != main and not w.parent)
    assert other.screen != main.screen
    windows = (main, other)
    views, tokens = [], []
    for win in windows:
        with ctx.temp_override(window=win):
            assert shelf.is_maya(ctx)
            views.append(menubar_runtime.resolve_source(ctx).area)
            tokens.append(menubar_runtime.source_token(ctx))
            views[-1].spaces.active.show_region_ui = False
    assert views[0] != views[1] and tokens[0] and tokens[1] and tokens[0] != tokens[1]
    yield .5
    press(main, tokens[0], expected='CANCELLED')
    assert SAMPLE not in sys.modules
    held, destination = root / 'fixture.held', addons / (SAMPLE + '.py')
    assert not destination.exists() and held.read_text(encoding='utf8') == FIXTURE.format(name=SAMPLE, category=CATEGORY)
    held.rename(destination)
    enable(SAMPLE)
    assert not reason(), reason()
    print('SHELF_PLUGIN_REINSTALL_PASS', flush=True)
    enable(OTHER)
    assert 'share' in reason()[0]
    press(main, tokens[0], expected='CANCELLED')
    addon_utils.disable(OTHER, default_set=False)
    assert not reason()
    press(other, tokens[0], expected='CANCELLED')
    assert not any(a.spaces.active.show_region_ui for a in views)

    # The registration remains valid but Blender's native poll excludes the fixture's only panel.
    sample = sys.modules[SAMPLE]
    sample.visible = False
    notices = []
    original_notice = dock._plugin_notice
    try:
        dock._plugin_notice = lambda ctx, page, timeout: notices.append((ctx.window, page, timeout))
        press(main, tokens[0])
        for _ in range(50):
            yield .06
            if notices:
                break
        assert notices == [(main, CATEGORY, False)], notices
        # With UI animation enabled, the RNA flag follows the end of the fade-out.
        assert not dock._plugin_draws
        for _ in range(25):
            assert not views[1].spaces.active.show_region_ui
            if not views[0].spaces.active.show_region_ui:
                break
            yield .06
        assert not any(a.spaces.active.show_region_ui for a in views), [dock._current(a) for a in views]
        assert not reason()
        print('SHELF_PLUGIN_HIDDEN_PASS', flush=True)
    finally:
        dock._plugin_notice = original_notice
        sample.visible = True

    for index in (1, 0):
        win, view = windows[index], views[index]
        press(win, tokens[index])
        for _ in range(50):
            yield .06
            if dock._current(view) == CATEGORY:
                break
        assert dock._current(view) == CATEGORY, (index, dock._current(view), reason())
        assert not views[1 - index].spaces.active.show_region_ui
        assert sys.modules[SAMPLE].__addon_enabled__
        print('SHELF_PLUGIN_SOURCE_PASS', index, win.screen.name, flush=True)
        view.spaces.active.show_region_ui = False
        yield .5

    addon_utils.disable(SAMPLE, default_set=False)
    enable(OTHER)
    assert reason()
    press(main, tokens[0], expected='CANCELLED')
    assert not views[0].spaces.active.show_region_ui
    with ctx.temp_override(window=main):
        assert bpy.ops.wm.axismeld_shelf_edit('EXEC_DEFAULT', False, tab=TAB, action='remove', index=0,
                                               expected=KEY, revision=shelf._revision_token()) == {'FINISHED'}
    assert shelf.pages()[TAB] == [] and sys.modules[OTHER].__addon_enabled__
    addon_utils.disable(OTHER, default_set=False)
    with ctx.temp_override(window=main):
        assert bpy.ops.screen.userpref_show(section='INTERFACE') == {'FINISHED'}
    yield .5
    pref, area = next((w, a) for w in manager.windows for a in w.screen.areas if a.type == 'PREFERENCES')
    with ctx.temp_override(window=pref, area=area):
        assert bpy.ops.wm.axismeld_interface_mode(native=True) == {'FINISHED'}
    for _ in range(160):
        yield .06
        if not interface_switch._request:
            break
    assert not interface_switch.last_error and ctx.preferences.view.use_axismeld_blender_ui
    for win in windows:
        with ctx.temp_override(window=win):
            assert not bpy.ops.wm.axismeld_shelf_plugin.poll()
            assert not shelf.AXISMELD_MT_shelf_plugins.poll(ctx)


def run():
    import bpy
    phase = os.environ['AXISMELD_SHELF_PHASE']
    steps = suite(phase)

    def tick():
        try:
            return next(steps)
        except StopIteration:
            print(f'SHELF_PLUGIN_{phase}_PASS', flush=True)
            bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        except BaseException:
            traceback.print_exc()
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(1)

    bpy.app.timers.register(tick, first_interval=.6, persistent=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    if 'bpy' in sys.modules:
        run()
    else:
        launch()
