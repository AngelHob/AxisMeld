# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Upgrade real Blender keymap differences across two isolated application launches."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def launch():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous', required=True, type=Path)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--cross-editor', action='store_true', help='Probe first mouse press outside the 3D area')
    args = parser.parse_args()
    if os.name != 'nt':
        parser.error('Requires a private Windows desktop')
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    prefs = root / 'user/config/userpref.blend'
    report = {'passed': False, 'crossEditor': args.cross_editor}
    env['AXISMELD_BONE_CROSS_EDITOR'] = str(int(args.cross_editor))
    try:
        for stage, binary in (('seed', args.previous), ('upgrade', args.blender)):
            binary = binary.resolve(strict=True)
            env['AXISMELD_UPGRADE_STAGE'] = stage
            log = root / (stage + '.log')
            cmd = [str(binary), '--disable-autoexec', '--offline-mode', '--enable-event-simulate',
                   '--window-geometry', '80', '80', '1440', '896',
                   '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
            result = report[stage] = run_private(cmd, env, log, timeout=120)
            text = log.read_text('utf8', errors='replace')
            result.update(binary=str(binary), binarySha256=digest(binary),
                          prefsSha256=digest(prefs) if prefs.exists() else None,
                          checks=[line for line in text.splitlines() if line.startswith('CHECK ')])
            result['crossChecks'] = [line for line in text.splitlines() if line.startswith('CROSS_')]
            if (result['returncode'] or result['foreground'] or not result['samples'] or
                    'Traceback' in text or 'BONE_UPGRADE_PASS ' + stage not in text or not prefs.is_file()):
                print(text[-2400:])
                raise SystemExit('Failed ' + stage)
        if args.cross_editor:
            cases = report['upgrade']['crossChecks']
            assert len(cases) == 16 and all(case.startswith('CROSS_PASS') for case in cases)
        assert report['seed']['prefsSha256'] == report['upgrade']['prefsSha256'], 'Preferences rewritten'
        report['passed'] = True
    finally:
        (root / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    print('AXISMELD_BONE_UPGRADE_PASS', flush=True)


def suite(bpy):
    ctx = bpy.context
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
    assert not bpy.app.background and os.environ['AXISMELD_TEST_DESKTOP']
    assert Path(bpy.utils.user_resource('CONFIG')).resolve() == root / 'user/config'
    stage = os.environ['AXISMELD_UPGRADE_STAGE']
    keys = ctx.window_manager.keyconfigs
    preset = 'AxisMeld_Maya_2026'
    if stage == 'seed':
        assert not (root / 'user/config/userpref.blend').exists()
        assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    yield .4
    assert keys.active.name == preset, keys.active.name

    def lookup(name, tool):
        matches = [item for item in keys.user.keymaps[name].keymap_items
                   if item.idname == 'wm.tool_set_by_id' and item.properties.name == 'builtin.' + tool
                   and item.properties.cycle and not item.properties.as_fallback and item.value == 'PRESS'
                   and not (item.ctrl or item.shift or item.alt or item.oskey or item.hyper or item.any)]
        print('CHECK', stage, name, tool, [(i.type, i.active, i.is_user_modified) for i in matches], flush=True)
        assert len(matches) == 1
        return matches[0]

    if stage == 'seed':
        move = lookup('Pose', 'move')
        assert move.type == 'W' and move.active
        move.active = False
        keys.update()
        select = lookup('Armature', 'select_box')
        assert select.type == 'Q' and select.active
        select.type = 'F14'
        keys.update()
    move = lookup('Pose', 'move')
    select = lookup('Armature', 'select_box')
    assert move.type == 'W' and not move.active and move.is_user_modified
    assert select.type == 'F14' and select.active and select.is_user_modified
    if stage == 'seed':
        assert bpy.ops.wm.save_userpref() == {'FINISHED'}
    else:
        assert stage == 'upgrade'
        from axismeld import hotbox_runtime
        win = ctx.window
        area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in area.regions if r.type == 'WINDOW')

        def event(key, value='PRESS', **kwargs):
            win.event_simulate(type=key, value=value, x=region.x + region.width // 2 - 200,
                               y=region.y + region.height // 2 - 100, **kwargs)

        def tool():
            return win.workspace.tools.from_space_view3d_mode(ctx.mode).idname

        def override():
            return ctx.temp_override(window=win, area=area, region=region)

        event('MOUSEMOVE', 'NOTHING')
        yield .15
        for mode, old_key in (('EDIT_ARMATURE', 'Q'), ('POSE', 'W')):
            with override():
                if mode == 'EDIT_ARMATURE':
                    assert bpy.ops.object.armature_add(enter_editmode=True) == {'FINISHED'}
                else:
                    assert bpy.ops.object.mode_set(mode='POSE') == {'FINISHED'}
                assert bpy.ops.wm.tool_set_by_id(name='builtin.scale', cycle=False) == {'FINISHED'}
            yield .2
            assert ctx.mode == mode and tool() == 'builtin.scale'
            event(old_key)
            yield .15
            assert tool() == 'builtin.scale' and not win.modal_operators, (mode, tool(), list(win.modal_operators))
            event(old_key, 'RELEASE')
            yield .15
            assert tool() == 'builtin.scale' and not win.modal_operators
            print('CHECK', mode, 'original inactive', old_key, flush=True)
            if mode == 'EDIT_ARMATURE':
                # cycle=True follows the native group's last tool, not necessarily its named member.
                with override():
                    assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box', cycle=True) == {'FINISHED'}
                    reference = tool()
                    assert reference.startswith('builtin.select')
                    assert bpy.ops.wm.tool_set_by_id(name='builtin.scale', cycle=False) == {'FINISHED'}
                event('F14')
                yield .15
                assert tool() == reference and not win.modal_operators, (
                    reference, tool(), [op.bl_idname for op in win.modal_operators])
                event('F14', 'RELEASE')
                yield .15
                print('CHECK F14 native selection', reference, flush=True)
            before = hotbox_runtime._generation
            event('E')
            yield .15
            assert tool() == 'builtin.rotate'
            assert 'VIEW3D_OT_axismeld_hotbox' in [op.bl_idname for op in win.modal_operators]
            event('LEFTMOUSE', key_modifier='E')
            yield .15
            assert hotbox_runtime._generation > before
            event('LEFTMOUSE', 'RELEASE', key_modifier='E')
            event('E', 'RELEASE')
            yield .2
            assert ctx.mode == mode and tool() == 'builtin.rotate' and not win.modal_operators
            print('CHECK', mode, 'held E menu', flush=True)
            ui = next(r for r in area.regions if r.type == 'UI')
            assert ui.active_panel_category == 'Channel Box' and ui.width > 120

            def sidebar(key, value='PRESS'):
                win.event_simulate(type=key, value=value, x=ui.x + 55, y=ui.y + 60)

            sidebar('MOUSEMOVE', 'NOTHING')
            yield .15
            for key, expected in ((old_key, 'builtin.rotate'), ('F14', reference)) if mode == 'EDIT_ARMATURE' else (
                    (old_key, 'builtin.rotate'), ('Q', 'builtin.select_box'), ('Q', 'builtin.select_box')):
                sidebar(key)
                yield .15
                assert tool() == expected and not win.modal_operators, (
                    mode, key, expected, tool(), [op.bl_idname for op in win.modal_operators])
                sidebar(key, 'RELEASE')
                yield .15
            print('CHECK', mode, 'sidebar', tool(), flush=True)
            event('MOUSEMOVE', 'NOTHING')
            yield .15
        if os.environ.get('AXISMELD_BONE_CROSS_EDITOR') == '1':
            other = next(a for a in win.screen.areas if a.type == 'OUTLINER')
            other.type = 'GRAPH_EDITOR'
            yield .4
            graph = next(r for r in other.regions if r.type == 'WINDOW')
            assert graph.width > 40 and graph.height > 40, (graph.width, graph.height)
            rig = ctx.active_object
            failures = []
            hotbox = 'VIEW3D_OT_axismeld_hotbox'

            def at(point, key, value):
                args = {} if key == 'E' else {'key_modifier': 'E'}
                win.event_simulate(type=key, value=value, x=point[0], y=point[1], **args)

            for mode in ('POSE', 'EDIT_ARMATURE', 'OBJECT', 'EDIT_MESH'):
                with override():
                    if mode == 'EDIT_ARMATURE':
                        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
                    elif mode == 'OBJECT':
                        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
                    elif mode == 'EDIT_MESH':
                        assert bpy.ops.mesh.primitive_cube_add(enter_editmode=True) == {'FINISHED'}
                yield .35
                assert ctx.mode == mode
                ui = next(r for r in area.regions if r.type == 'UI')
                assert ui.active_panel_category == 'Channel Box' and ui.width > 120
                source = (region.x + region.width // 2 - 200, region.y + region.height // 2 - 100)
                targets = {'graph': (graph.x + graph.width // 2, graph.y + graph.height // 2),
                           'sidebar': (ui.x + 55, ui.y + 60)}
                for label, external in targets.items():
                    for returning in (False, True):
                        event('MOUSEMOVE', 'NOTHING')
                        yield .1
                        event('E')
                        yield .1
                        assert hotbox in [op.bl_idname for op in win.modal_operators], (mode, label)
                        generation = hotbox_runtime._generation
                        at(external, 'MOUSEMOVE', 'NOTHING')
                        yield .1
                        click = source if returning else external
                        if returning:
                            at(source, 'MOUSEMOVE', 'NOTHING')
                            yield .1
                        at(click, 'LEFTMOUSE', 'PRESS')
                        yield .1
                        after_press = hotbox_runtime._generation
                        at(click, 'LEFTMOUSE', 'RELEASE')
                        yield .1
                        at(click, 'E', 'RELEASE')
                        yield .2
                        remaining = [op.bl_idname for op in win.modal_operators]
                        passed = ((after_press > generation) == returning and not remaining and
                                  tool() == 'builtin.rotate' and ctx.mode == mode)
                        case = (mode, label, 'return' if returning else 'outside', generation, after_press,
                                remaining, tool(), click)
                        print('CROSS_PASS' if passed else 'CROSS_FAIL', *case, flush=True)
                        if not passed:
                            failures.append(case)
                event('MOUSEMOVE', 'NOTHING')
                yield .15
            assert not failures, failures
            with override():
                assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
                bpy.ops.object.select_all(action='DESELECT')
                ctx.view_layer.objects.active = rig
                rig.select_set(True)
                assert bpy.ops.object.mode_set(mode='POSE') == {'FINISHED'}
            yield .25
        # The addon is merged ahead of the preset and has the same operator, key and options.
        # It must still get the native invoke path. Do this after all upgrade checks.
        addon = keys.addon.keymaps.new(name='Pose')
        item = addon.keymap_items.new('wm.tool_set_by_id', 'E', 'PRESS')
        item.properties.name = 'builtin.rotate'
        item.properties.cycle = True
        keys.update()
        winners = [i for i in keys.user.keymaps['Pose'].keymap_items if i.active and i.type == 'E'
                   and i.value == 'PRESS' and i.idname == 'wm.tool_set_by_id' and not
                   (i.shift or i.alt or i.ctrl or i.oskey or i.hyper)]
        print('CHECK addon E ids', [(i.id, i.is_user_defined, i.is_user_modified) for i in winners], flush=True)
        assert len(winners) >= 2

        def native_rotate(label):
            with override():
                assert bpy.ops.wm.tool_set_by_id(name='builtin.scale', cycle=False) == {'FINISHED'}
            yield .15
            event('E')
            yield .15
            assert tool() == 'builtin.rotate' and not win.modal_operators, (
                label, tool(), [op.bl_idname for op in win.modal_operators])
            event('E', 'RELEASE')
            yield .15
            print('CHECK', label, 'native rotate', flush=True)

        yield from native_rotate('addon')
        addon.keymap_items.remove(item)
        keys.update()
        assert bpy.utils.keyconfig_set(bpy.utils.preset_find('industry_compatible', 'keyconfig'))
        yield .35
        assert keys.active.name != preset and ctx.mode == 'POSE'
        yield from native_rotate('industry')
    print('BONE_UPGRADE_PASS', stage, flush=True)


def main():
    import bpy
    bpy.context.preferences.use_preferences_save = False
    bpy.context.preferences.view.show_splash = False
    steps = suite(bpy)

    def tick():
        try:
            return next(steps)
        except StopIteration:
            bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        except Exception:
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)

    bpy.app.timers.register(tick, first_interval=1)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    if 'bpy' in sys.modules:
        main()
    else:
        launch()
