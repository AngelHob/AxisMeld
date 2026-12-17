# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Replay tool handoff and held menus in armature edit and pose modes."""
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    import argparse
    import tempfile
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('This replay needs a private Windows desktop')
    binary = args.blender.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    log = output / 'window.log'
    with tempfile.TemporaryDirectory(dir=output) as temp:
        env = isolated_environment(temp)
        env['AXISMELD_BONE_BASELINE'] = str(int(args.baseline))
        cmd = [str(binary), '--factory-startup', '--disable-autoexec', '--offline-mode', '--enable-event-simulate',
               '--window-geometry', '80', '80', '1440', '896', '--python-exit-code', '1', '--python', str(Path(__file__))]
        result = run_private(cmd, env, log, timeout=150)
    text = log.read_text(encoding='utf8', errors='replace')
    with binary.open('rb') as stream:
        result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    cases = [line for line in text.splitlines() if line.startswith('CASE_PASS ')]
    completed = (not result['returncode'] and not result['foreground'] and
                 'BONE_TOOLS_COMPLETE' in text and 'Traceback' not in text)
    if not args.baseline:
        completed = (completed and len(cases) >= 39 and 'CASE_DIFF ' not in text and
                     'Not freed memory blocks' not in text)
    result.update(baseline=args.baseline, differences=text.count('CASE_DIFF '), cases=len(cases), completed=completed)
    result['passed'] = None if args.baseline else result['completed']
    (output / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['completed']:
        print(text[-1200:])
        raise SystemExit(1)
    print('AXISMELD_BONE_TOOLS_COMPLETE', result)


def suite(bpy):
    ctx = bpy.context
    assert not bpy.app.background and os.environ['AXISMELD_TEST_DESKTOP']
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(Path(os.environ['AXISMELD_TEST_ROOT']))
    preset = bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig')
    assert bpy.utils.keyconfig_set(preset)
    win = ctx.window
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    x = region.x + region.width // 2 - 200
    y = region.y + region.height // 2 - 100
    tools = dict(Q='select_box', W='move', E='rotate', R='scale')
    hotbox = 'VIEW3D_OT_axismeld_hotbox'

    def event(key, value='PRESS', dx=0, **kwargs):
        if value == 'PRESS' and key in tools:
            kwargs['unicode'] = key.lower()
        win.event_simulate(type=key, value=value, x=x + dx, y=y, **kwargs)

    def modal():
        return [op.bl_idname for op in win.modal_operators]

    def current():
        return win.workspace.tools.from_space_view3d_mode(ctx.mode).idname

    baseline = os.environ['AXISMELD_BONE_BASELINE'] == '1'

    def wait():
        for _ in range(4):
            yield .025

    def override():
        return ctx.temp_override(window=win, area=area, region=region)

    def report(label, ok, *detail):
        print('CASE_PASS' if ok else 'CASE_DIFF', mode, label, current(), modal(), *detail, flush=True)
        assert ok or baseline, (mode, label, current(), modal(), detail)

    def tap(key, dx=0):
        event(key, dx=dx)
        event(key, 'RELEASE', dx)
        yield from wait()

    def state():
        rig = ctx.active_object
        assert ctx.mode == mode and rig.name == 'BoneTest'
        if mode == 'POSE':
            bones = [(tuple(b.location), tuple(b.rotation_quaternion), tuple(b.scale), b.select)
                     for b in rig.pose.bones]
        else:
            bones = [(tuple(b.head), tuple(b.tail), b.roll, b.select, b.select_head, b.select_tail)
                     for b in rig.data.edit_bones]
        return (*bones, tuple(rig.location), tuple(rig.scale), tuple(rig.rotation_euler))

    def animation():
        from bpy_extras.anim_utils import action_get_channelbag_for_slot
        data = ctx.active_object.animation_data
        if not data or not data.action:
            return {}
        bag = action_get_channelbag_for_slot(data.action, data.action_slot)
        return {(fc.data_path, fc.array_index): [tuple(k.co) for k in fc.keyframe_points] for fc in bag.fcurves}

    def undo():
        event('Z', ctrl=True)
        event('Z', 'RELEASE', ctrl=True)
        yield from wait()

    def preview():
        event('MOUSEMOVE', 'NOTHING')
        yield from wait()
        yield from tap('F13')
        event('MOUSEMOVE', 'NOTHING', 80)
        yield from wait()
        assert modal() == ['TRANSFORM_OT_translate'], modal()

    yield .3
    event('MOUSEMOVE', 'NOTHING')
    yield .15
    assert ctx.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    keys = ctx.window_manager.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
    keys.keymap_items.new('transform.translate', 'F13', 'PRESS')
    ctx.window_manager.keyconfigs.update()
    with override():
        bpy.ops.object.armature_add(enter_editmode=True)
        rig = ctx.active_object
        rig.name = 'BoneTest'
        bones = rig.data.edit_bones
        b = bones.new('Untouched')
        b.head, b.tail = (2, 0, 0), (2, 0, 1)
        bones.active = bones[0]
        for i, bone in enumerate(bones):
            bone.select = bone.select_head = bone.select_tail = i == 0
    ctx.scene.tool_settings.use_keyframe_insert_auto = False
    for mode in ('EDIT_ARMATURE', 'POSE'):
        if mode == 'POSE':
            with override():
                bpy.ops.object.mode_set(mode='POSE')
                rig = ctx.active_object
                rig.data.bones.active = rig.data.bones[0]
                for i, bone in enumerate(rig.pose.bones):
                    bone.select = i == 0
                ctx.preferences.edit.use_keyframe_insert_available = False
                ctx.scene.tool_settings.use_keyframe_insert_auto = True
                ctx.scene.frame_set(12)
        yield .25
        before = state()
        for key in tools:
            for n in range(2):
                yield from tap(key)
                report('tap-' + key, current() == 'builtin.' + tools[key] and not modal(), n)
        for reverse in (False, True):
            event('W')
            event('E', key_modifier='W')
            yield from wait()
            held = modal()
            if reverse:
                event('E', 'RELEASE', key_modifier='W')
                event('W', 'RELEASE')
            else:
                event('W', 'RELEASE')
                event('E', 'RELEASE')
            yield from wait()
            report('overlap', hotbox in held and current() == 'builtin.rotate' and not modal(), reverse, held)
        from axismeld import hotbox_runtime
        for key in 'WERQ':
            generation = hotbox_runtime._generation
            event(key)
            yield from wait()
            held = modal()
            dx = 120 if key == 'Q' else 0
            if hotbox in held:
                event('LEFTMOUSE', key_modifier=key)
                yield from wait()
                if dx:
                    event('MOUSEMOVE', 'NOTHING', dx, key_modifier=key)
                event('LEFTMOUSE', 'RELEASE', dx, key_modifier=key)
            event(key, 'RELEASE', dx)
            yield .15
            target = 'select_lasso' if dx else tools[key]
            report('menu-' + key, hotbox in held and hotbox_runtime._generation > generation and
                   current() == 'builtin.' + target and not modal(), held)
        assert state() == before, state()
        yield from tap('W')
        with override():
            assert bpy.ops.ed.undo_push(message='Bone tool fixture') == {'FINISHED'}
        yield from preview()
        pending = state()
        assert pending[0] != before[0] and pending[1:] == before[1:]
        yield from tap('RET', 80)
        confirmed = state()
        assert confirmed == pending and not modal(), (pending, confirmed, modal())
        reference = animation()
        if mode == 'POSE':
            prefix = ctx.active_object.pose.bones[0].path_from_id() + '.'
            assert reference and all(path.startswith(prefix) and len(points) == 1 and points[0][0] == 12
                                     for (path, _), points in reference.items()), reference
            report('enter-autokey', True, reference)
        yield from undo()
        assert state() == before and not animation(), (before, state(), animation())
        report('enter-undo', True, confirmed[0])
        yield from preview()
        assert state() == pending
        event('E', dx=80)
        event('R', dx=80, key_modifier='E')
        yield from wait()
        held = modal()
        event('E', 'RELEASE', 80)
        event('R', 'RELEASE', 80)
        yield .2
        report('handoff', hotbox in held and not modal() and current() == 'builtin.scale' and
               state() == confirmed, held, state()[0])
        if modal() and baseline:
            yield from tap('ESC', 80)
            continue
        report('compare-keys', animation() == reference, animation())
        yield from undo()
        report('single-undo', state() == before and not animation(), state()[0])
        with override():
            assert bpy.ops.ed.redo() == {'FINISHED'}
        yield .2
        report('single-redo', state() == confirmed and not modal() and animation() == reference, state()[0])
    print('BONE_TOOLS_COMPLETE', flush=True)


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
