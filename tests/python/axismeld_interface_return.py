# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check that leaving the Blender compatibility interface restores the same live workspace."""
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
    command = [str(args.blender.resolve(strict=True)), '--offline-mode', '--disable-autoexec',
               '--window-geometry', '80', '80', '1680', '980', '--python-exit-code', '1',
               '--python', str(Path(__file__).resolve())]
    log = target / 'interface.log'
    status = run_private(command, isolated_environment(target), log)
    output = log.read_bytes()
    sys.stdout.buffer.write(output)
    print(status)
    if status['returncode'] or b'Traceback' in output or b'INTERFACE_RETURN_PASS' not in output:
        raise SystemExit(1)


def suite():
    import bpy
    from bl_ui import space_axismeld_layout as layout
    from bl_ui import space_axismeld_workspaces as workspaces
    from axismeld.commands import PRESET_NAME

    ctx = bpy.context
    root = Path(os.environ['AXISMELD_TEST_ROOT'])
    assert os.environ['AXISMELD_TEST_DESKTOP'] and not bpy.app.background and not bpy.app.factory_startup
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
    assert not bpy.app.online_access and not bpy.data.filepath
    ctx.preferences.use_preferences_save = False
    ctx.preferences.view.show_splash = False
    yield .5
    manager = ctx.window_manager
    main, = (w for w in manager.windows if not w.parent)
    with ctx.temp_override(window=main):
        assert bpy.ops.screen.userpref_show(section='INTERFACE') == {'FINISHED'}
    yield .5
    pref, area = next((w, a) for w in manager.windows for a in w.screen.areas if a.type == 'PREFERENCES')

    def request(native):
        with ctx.temp_override(window=pref, area=area):
            assert bpy.ops.wm.axismeld_interface_mode(native=native) == {'FINISHED'}

    def interface(native):
        request(native)
        from axismeld import interface_switch
        for _ in range(160):
            yield .06
            if not interface_switch._request:
                break
        assert not interface_switch.last_error, interface_switch.last_error
        assert ctx.preferences.view.use_axismeld_blender_ui == native
        assert manager.keyconfigs.active.name == ('Blender' if native else PRESET_NAME)
        assert layout._tagged(main.workspace) != native
        assert bpy.data.workspaces.get('Layout')

    def state():
        return (main.workspace.session_uid, main.screen.session_uid,
                tuple(a.ui_type for a in main.screen.areas), main.scene.session_uid,
                manager.axismeld_viewport_menus, manager.axismeld_shelf,
                len(bpy.data.workspaces), len(bpy.data.screens))

    for key in ('GENERAL', 'RENDERING', 'MODELING', 'UV', 'RIGGING', 'ANIMATION', 'FX'):
        with ctx.temp_override(window=main):
            assert bpy.ops.workspace.axismeld_workspace_profile(
                'EXEC_DEFAULT', False, action='PRESET', target=key) == {'FINISHED'}
        yield .6
        assert not workspaces._pending and workspaces._builtin(main.workspace) == key
        if key == 'UV':
            # A manually chosen menu and shelf need not match the preset defaults.
            manager.axismeld_viewport_menus = 'ANIMATION'
            manager.axismeld_shelf = 'Animation'
        previous = main.workspace
        before = state()
        yield from interface(True)
        if key == 'ANIMATION':
            previous.name = '改名后的动画工作区'
        yield from interface(False)
        assert state() == before, (key, before, state())
        print('RETURN_PASS', key, main.workspace.name, flush=True)

    # Two top-level windows need independent return targets, even when the
    # temporary native workspace is shared between them.
    with ctx.temp_override(window=main):
        assert bpy.ops.wm.window_new_main('EXEC_DEFAULT', False) == {'FINISHED'}
    yield .5
    other, = (w for w in manager.windows if w != main and not w.parent)
    with ctx.temp_override(window=other):
        assert bpy.ops.workspace.axismeld_workspace_profile(
            'EXEC_DEFAULT', False, action='PRESET', target='UV') == {'FINISHED'}
    yield .6
    assert other.workspace != main.workspace
    original = [(w.workspace.session_uid, w.screen.session_uid) for w in (main, other)]
    yield from interface(True)
    assert not layout._tagged(other.workspace)
    yield from interface(False)
    assert original == [(w.workspace.session_uid, w.screen.session_uid) for w in (main, other)]
    print('RETURN_PASS independent windows', flush=True)

    # Issue the second request in the same event loop, before notifications.
    request(True)
    yield from interface(False)
    assert original == [(w.workspace.session_uid, w.screen.session_uid) for w in (main, other)]
    yield from interface(True)
    request(False)
    yield from interface(True)
    assert not layout._tagged(other.workspace)
    request(False)
    yield from interface(False)
    assert original == [(w.workspace.session_uid, w.screen.session_uid) for w in (main, other)]
    print('RETURN_PASS rapid preferences', flush=True)

    request(True)
    with ctx.temp_override(window=other):
        assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
    yield .4
    assert len([w for w in manager.windows if not w.parent]) == 1
    yield from interface(False)
    assert original[0] == (main.workspace.session_uid, main.screen.session_uid)
    print('RETURN_PASS closed window', flush=True)

    with ctx.temp_override(window=main):
        assert bpy.ops.wm.window_new('EXEC_DEFAULT', False) == {'FINISHED'}
    yield .5
    child, = (w for w in manager.windows if w.parent == main and not w.screen.is_temporary)
    screens = (main.screen.session_uid, child.screen.session_uid)
    yield from interface(True)
    assert child.workspace == main.workspace
    yield from interface(False)
    assert child.workspace == main.workspace and child.parent == main
    assert screens == (main.screen.session_uid, child.screen.session_uid)
    with ctx.temp_override(window=child):
        assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
    yield .4
    print('RETURN_PASS child screen', flush=True)

    # A workspace that has lost its marker is no longer a valid return target.
    previous = main.workspace
    yield from interface(True)
    del previous['axismeld_maya_layout']
    yield from interface(False)
    assert main.workspace != previous
    print('RETURN_PASS missing target', flush=True)
    yield from interface(True)
    with ctx.temp_override(window=pref, area=area):
        assert bpy.ops.wm.window_close() == {'FINISHED'}
    yield .4
    with ctx.temp_override(window=main):
        assert bpy.ops.wm.window_new_main('EXEC_DEFAULT', False) == {'FINISHED'}
    yield .5
    project = root / 'two-main-windows.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(project), check_existing=False) == {'FINISHED'}
    yield .4
    assert bpy.ops.wm.open_mainfile(filepath=str(project), use_scripts=False) == {'FINISHED'}
    yield .7
    manager = ctx.window_manager
    main, other = (w for w in manager.windows if not w.parent)
    assert not layout._tagged(main.workspace) and not layout._tagged(other.workspace)
    with ctx.temp_override(window=main):
        assert bpy.ops.screen.userpref_show(section='INTERFACE') == {'FINISHED'}
    yield .5
    pref, area = next((w, a) for w in manager.windows for a in w.screen.areas if a.type == 'PREFERENCES')
    yield from interface(False)
    assert layout._tagged(other.workspace), (main.workspace.name, other.workspace.name)
    assert main.screen != other.screen
    print('RETURN_PASS native project', flush=True)


def run():
    import bpy
    steps = suite()

    def tick():
        try:
            return next(steps)
        except StopIteration:
            print('INTERFACE_RETURN_PASS', flush=True)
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
