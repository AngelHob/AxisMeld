# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify Help menu projection and the guarded feedback launch in a private desktop."""
import argparse
from pathlib import Path
import os
import sys
import traceback


def launch():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    target = args.output.resolve()
    target.mkdir(parents=True, exist_ok=False)
    command = [str(args.blender.resolve(strict=True)), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
               '--window-geometry', '80', '80', '1680', '980', '--python-exit-code', '1',
               '--python', str(Path(__file__).resolve())]
    log = target / 'help.log'
    status = run_private(command, isolated_environment(target), log)
    output = log.read_bytes()
    sys.stdout.buffer.write(output)
    print(status)
    if status['returncode'] or b'Traceback' in output or b'HELP_FEEDBACK_PASS' not in output:
        raise SystemExit(1)


def suite():
    import bpy
    from axismeld import feedback
    from bl_ui import space_axismeld_menubar as ui
    from unittest.mock import patch

    ctx = bpy.context
    root = Path(os.environ['AXISMELD_TEST_ROOT'])
    assert os.environ['AXISMELD_TEST_DESKTOP'] and not bpy.app.background and not bpy.app.online_access
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
    ctx.preferences.use_preferences_save = False
    ctx.preferences.view.show_splash = False
    ctx.preferences.view.show_tooltips = False
    yield .5
    win = ctx.window
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    x, y = region.x + region.width // 2, region.y + region.height // 2

    def event(key):
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type=key, value=value, x=x, y=y)

    def override():
        return ctx.temp_override(window=win, area=area, region=region)

    def screenshot(name):
        path = root / (name + '.png')
        with override():
            assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
        assert path.stat().st_size > 10000

    with patch.object(feedback, 'open_editor', return_value=True) as editor:
        for lang in ('en_US', 'zh_HANS'):
            ctx.preferences.view.language = lang
            ctx.preferences.view.use_translate_interface = True
            ctx.preferences.view.show_developer_ui = False
            win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
            yield .5
            nodes = ui._menu_nodes(ctx, 'menubar.help')
            assert [n.get('operator') for n in nodes if n['kind'] == 'help_operator'] == [
                'wm.search_operator', 'wm.axismeld_feedback']
            with override():
                result = bpy.ops.wm.call_menu(name=ui._MENU_NAMES['menubar.help'])
                assert result in ({'INTERFACE'}, {'FINISHED'})
            yield .4
            screenshot('help-' + lang)
            event('ESC')
            yield .35
            for accept in (False, True):
                editor.reset_mock()
                with override():
                    assert bpy.ops.wm.axismeld_feedback('INVOKE_DEFAULT') in ({'RUNNING_MODAL'}, {'INTERFACE'})
                yield .45
                editor.assert_not_called()
                screenshot(('accept-' if accept else 'cancel-') + lang)
                event('RET' if accept else 'ESC')
                yield .5
                if accept:
                    editor.assert_called_once_with(lang == 'zh_HANS')
                else:
                    editor.assert_not_called()
            print('HELP_FEEDBACK', lang, 'cancel and accept verified without network', flush=True)


def run():
    import bpy
    steps = suite()

    def tick():
        try:
            return next(steps)
        except StopIteration:
            print('HELP_FEEDBACK_PASS', flush=True)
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
