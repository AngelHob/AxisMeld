# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Rebuild the three Sequencer views in real windows, optionally using a Tide07 edit copy."""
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
    parser.add_argument('--project', type=Path)
    args = parser.parse_args()
    target = args.output.resolve()
    target.mkdir(parents=True, exist_ok=False)
    command = [str(args.blender.resolve(strict=True)), '--offline-mode', '--disable-autoexec',
               '--window-geometry', '80', '80', '1680', '980', '--python-exit-code', '1',
               '--python', str(Path(__file__).resolve())]
    if args.project:
        import shutil
        for folder in ('edit', 'render'):
            shutil.copytree(args.project / folder, target / 'project' / folder)
        command += ['--', str(target / 'project' / 'edit' / 'Tide07_Edit.blend')]
    log = target / 'sequencer.log'
    status = run_private(command, isolated_environment(target), log)
    output = log.read_bytes()
    sys.stdout.buffer.write(output)
    print(status)
    if status['returncode'] or b'Traceback' in output or b'SEQUENCER_EVENTS_PASS' not in output:
        raise SystemExit(1)


def suite():
    import bpy
    from bl_ui import space_axismeld_workspaces as ws

    ctx = bpy.context
    root = Path(os.environ['AXISMELD_TEST_ROOT'])
    assert os.environ['AXISMELD_TEST_DESKTOP'] and not bpy.app.background and not bpy.app.factory_startup
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
    assert not bpy.app.online_access and not bpy.data.filepath
    ctx.preferences.use_preferences_save = False
    ctx.preferences.view.show_splash = False
    yield .5
    project = '--' in sys.argv
    if project:
        path = Path(sys.argv[sys.argv.index('--') + 1]).resolve(strict=True)
        assert bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False, load_ui=False) == {'FINISHED'}
        yield .7
    main, = (w for w in ctx.window_manager.windows if not w.parent)
    scene = main.scene

    def contents():
        return tuple(sorted((s.name, s.type, s.channel, s.left_handle, s.right_handle)
                            for s in scene.sequence_editor.strips)) if project else ()

    before = contents()
    if project:
        assert sorted(s[1] for s in before) == ['IMAGE', 'IMAGE', 'IMAGE', 'SOUND'], before
        scene.frame_set(122)

    def child_area():
        child, = ws._children(ctx, main)
        area, = child.screen.areas
        return area

    def verify(area, mode):
        assert area.type == 'SEQUENCE_EDITOR' and area.spaces.active.view_type == mode
        sizes = {r.type: r.height for r in area.regions if r.type in {'PREVIEW', 'WINDOW'}}
        print('SEQUENCE_REGIONS', mode, area.width, area.height, sizes, flush=True)
        assert (sizes['PREVIEW'] > 2) == (mode != 'SEQUENCER')
        assert (sizes['WINDOW'] > 2) == (mode != 'PREVIEW')
        assert not ws._pending and main.scene == scene and contents() == before
        assert not project or scene.frame_current == 122

    def child_page(data):
        return next(p for p in data['windows'][0]['screen']['areas'][0]['spaces']
                    if p['type'] == 'SEQUENCE_EDITOR')

    def restore(data):
        with ctx.temp_override(window=main):
            new_workspace = ws._restore(ctx, data)
        yield .9
        assert main.workspace == new_workspace and not ws._pending

    with ctx.temp_override(window=main):
        assert bpy.ops.screen.axismeld_open_editor('EXEC_DEFAULT', False, editor='SEQUENCE_EDITOR') == {'FINISHED'}
    yield .7
    verify(child_area(), 'SEQUENCER_PREVIEW')
    data = ws._capture(ctx, main)
    page = child_page(data)
    assert page['sequencer_view'] == 'SEQUENCER_PREVIEW' and page['preview_height'] >= 10
    page['preview_height'] = 238
    yield from restore(data)
    verify(child_area(), 'SEQUENCER_PREVIEW')
    result = child_page(ws._capture(ctx, main))
    assert abs(result['preview_height'] - 238) <= 2, result

    for mode in ('PREVIEW', 'SEQUENCER', 'SEQUENCER_PREVIEW'):
        child_area().spaces.active.view_type = mode
        yield .4
        data = ws._capture(ctx, main)
        assert child_page(data)['sequencer_view'] == mode
        yield from restore(data)
        verify(child_area(), mode)

    child_area().type = 'TEXT_EDITOR'
    yield .4
    data = ws._capture(ctx, main)
    hidden = child_page(data)
    assert hidden['sequencer_view'] == 'SEQUENCER_PREVIEW'
    yield from restore(data)
    assert child_area().type == 'TEXT_EDITOR'
    child_area().type = 'SEQUENCE_EDITOR'
    yield .4
    verify(child_area(), 'SEQUENCER_PREVIEW')
    assert abs(child_page(ws._capture(ctx, main))['preview_height'] - hidden['preview_height']) <= 2

    data = ws._capture(ctx, main)
    page = child_page(data)
    del page['sequencer_view'], page['preview_height']
    yield from restore(data)
    verify(child_area(), 'SEQUENCER')

    area = max(main.screen.areas, key=lambda a: a.width * a.height)
    area.type = 'SEQUENCE_EDITOR'
    area.spaces.active.view_type = 'PREVIEW'
    yield .4
    with ctx.temp_override(window=main):
        op = bpy.ops.workspace.axismeld_workspace_profile
        assert op('EXEC_DEFAULT', False, action='SAVE', name='剪辑双窗') == {'FINISHED'}
        area.spaces.active.view_type = 'SEQUENCER'
        assert op('EXEC_DEFAULT', False, action='RESET', target='剪辑双窗') == {'FINISHED'}
    yield 1
    verify(max(main.screen.areas, key=lambda a: a.width * a.height), 'PREVIEW')
    verify(child_area(), 'SEQUENCER')


def run():
    import bpy
    steps = suite()

    def tick():
        try:
            return next(steps)
        except StopIteration:
            print('SEQUENCER_EVENTS_PASS', flush=True)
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
