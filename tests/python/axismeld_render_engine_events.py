# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the installed renderer menu with a temporary engine. Never request a render."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import traceback

MENU = 'menubar.arnold'
USING = 'maya.menubar.rendering.render.render_using'
LIGHTS = 'maya.menubar.arnold.lights'
TOOLS = 'maya.menubar.arnold.utilities'
ENGINES = [('BLENDER_EEVEE', 'EEVEE'), ('CYCLES', 'Cycles'), ('BLENDER_WORKBENCH', 'Workbench')]


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--background-only', action='store_true')
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    log = root / 'engine.log'
    command = [str(args.blender.resolve(strict=True)), '--offline-mode', '--disable-autoexec']
    script = ['--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    if args.background_only:
        with log.open('xb') as stream:
            job = subprocess.run([*command, '--factory-startup', '--background', '--threads', '2', *script],
                                 env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=90)
        result = {'returncode': job.returncode}
        expected = b'RENDER_ENGINE_BACKGROUND_PASS'
    else:
        from axismeld_monitor_runner import run_private
        result = run_private([*command, '--enable-event-simulate', '--window-geometry',
                              '60', '60', '1920', '1000', *script], env, log)
        expected = b'RENDER_ENGINE_WINDOW_PASS'
    data = log.read_bytes()
    sys.stdout.buffer.write(data)
    print(result)
    if result['returncode'] or result.get('foreground') or expected not in data or b'Traceback' in data:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)

import bpy
from axismeld import menubar_actions, menubar_runtime
from bl_ui import space_axismeld_menubar as ui

CTX = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)


class TestEngine(bpy.types.RenderEngine):
    bl_idname = 'AXISMELD_RENDER_ENGINE_TEST'
    bl_label = 'Test Engine · Custom'
    renders = 0

    def render(self, depsgraph):
        TestEngine.renders += 1


def check_rows():
    rows = ui._menu_nodes(CTX, MENU)
    assert len(rows) == 14 and rows[0]['kind'] == 'engine_selector'
    assert rows[0]['id'] == USING and ui._NODES[MENU]['label'] == 'Arnold'
    assert getattr(bpy.types, ui._MENU_NAMES[MENU]).bl_label == 'Renderer'
    assert rows[0] in ui._menu_nodes(CTX, 'menubar.rendering.render')
    icons = bpy.types.UILayout.bl_rna.functions['operator'].parameters['icon'].enum_items
    for row in rows + ui._menu_nodes(CTX, LIGHTS) + ui._menu_nodes(CTX, TOOLS):
        assert 'Arnold' not in row['label'] and row['kind'] != 'disabled'
        assert row.get('icon', 'NONE') in icons, row
    return rows


def background():
    rows = check_rows()
    render = CTX.scene.render
    before = render.engine
    bpy.utils.register_class(TestEngine)
    try:
        for engine, label in [*ENGINES, (TestEngine.bl_idname, TestEngine.bl_label)]:
            render.engine = engine
            assert ui._engine_title(CTX) == label, (engine, ui._engine_title(CTX))
            assert check_rows() == rows and render.engine == engine
            print('ENGINE', engine, label, flush=True)
    finally:
        render.engine = before
        bpy.utils.unregister_class(TestEngine)
    assert not bpy.types.UILayout.enum_item_name(render, 'engine', TestEngine.bl_idname)
    # Use native calls without a window override or HUD in a background process.
    lights = ui._menu_nodes(CTX, LIGHTS)
    volume, = (n for n in rows if n.get('action_key') == 'create.volume')
    for row, kind in zip([*lights, volume], ('SUN', 'POINT', 'SPOT', 'AREA', 'VOLUME'), strict=True):
        key = row['action_key']
        _, name, args, *_ = menubar_actions._CREATES[key.removeprefix('create.')]
        assert getattr(bpy.ops.object, name)(**args) == {'FINISHED'}
        obj = CTX.active_object
        assert (obj.data.type if obj.type == 'LIGHT' else obj.type) == kind
        print('CREATED', key, kind, flush=True)
    assert not TestEngine.renders and render.engine == before
    print('RENDER_ENGINE_BACKGROUND_PASS')


def window():
    assert os.environ['AXISMELD_TEST_DESKTOP']
    prefs = CTX.preferences
    prefs.use_preferences_save = False
    prefs.view.show_splash = False
    prefs.view.use_translate_interface = True
    wm = CTX.window_manager
    win, = wm.windows
    assert wm.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    top = {}

    def watch(_self, context):
        if context.window == win:
            top.update(area=context.area, region=context.region)

    bpy.types.TOPBAR_HT_upper_bar.append(watch)
    with CTX.temp_override(window=win):
        wm.axismeld_viewport_menus = 'RENDERING'
    yield .6
    bpy.types.TOPBAR_HT_upper_bar.remove(watch)
    assert top['area'].type == 'TOPBAR'
    scene = win.scene
    render = scene.render
    before = render.engine, render.filepath, scene.frame_current, len(scene.objects)
    rows = check_rows()

    def event(key):
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type=key, value=value, x=410, y=510)

    def popup(name, shot):
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=410, y=510)
        yield .1
        with CTX.temp_override(window=win, **top):
            assert bpy.ops.wm.call_menu(name=ui._MENU_NAMES[name]) in ({'INTERFACE'}, {'FINISHED'})
        yield .35
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / (shot + '.png'))) == {'FINISHED'}
        if name == USING:
            # This menu contains only the live engine choices. Select its
            # first entry from the test plug-in, without touching Render.
            assert render.engine == TestEngine.bl_idname
            event('HOME')
            yield .15
            event('RET')
            yield .4
            assert render.engine == 'BLENDER_EEVEE', (shot, render.engine)
            assert ui._engine_title(CTX) == 'EEVEE'
        else:
            event('ESC')
        yield .2

    bpy.utils.register_class(TestEngine)
    try:
        for language in ('en_US', 'zh_HANS'):
            prefs.view.language = language
            yield .3
            for engine, label in [*ENGINES, (TestEngine.bl_idname, TestEngine.bl_label)]:
                render.engine = engine
                yield .3
                expected = bpy.app.translations.pgettext_iface(label)
                title = ui._engine_title(CTX)
                print('ENGINE', language, engine, title, flush=True)
                assert title == expected, (language, engine, title, expected)
                assert check_rows() == rows
                yield from popup(MENU, language + '-' + engine)
                assert render.engine == engine
            yield from popup(USING, language + '-choices')
            yield from popup(LIGHTS, language + '-lights')
            yield from popup(TOOLS, language + '-utilities')
            print('PASS renderer menu', language, flush=True)
    finally:
        render.engine = before[0]
        bpy.utils.unregister_class(TestEngine)
    yield .25
    assert before == (render.engine, render.filepath, scene.frame_current, len(scene.objects))

    def run(action):
        with CTX.temp_override(window=win, **top):
            token = menubar_runtime.source_token(CTX)
            assert menubar_runtime.available(CTX, 'action', action, token)[0], action
            assert bpy.ops.wm.axismeld_menubar_execute(
                'EXEC_DEFAULT', False, kind='action', key=action, token=token) == {'FINISHED'}

    run('create.light_area')
    yield .3
    assert win.view_layer.objects.active.data.type == 'AREA' and len(scene.objects) == before[3] + 1
    run('properties.render')
    yield .4
    assert any(a.type == 'PROPERTIES' and a.spaces.active.context == 'RENDER'
               for w in wm.windows for a in w.screen.areas)
    assert render.engine == before[0] and not TestEngine.renders and not bpy.app.is_job_running('RENDER')
    print('RENDER_ENGINE_WINDOW_PASS', flush=True)


if bpy.app.background:
    background()
else:
    steps = window()

    def tick():
        try:
            return next(steps)
        except StopIteration:
            bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        except BaseException:
            traceback.print_exc()
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(1)
    bpy.app.timers.register(tick, first_interval=.6)
