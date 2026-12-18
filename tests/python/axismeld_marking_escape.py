# SPDX-License-Identifier: GPL-2.0-or-later
"""An Esc release from a cancelled RMB gesture must not cancel a new gesture."""
import argparse
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--blender', type=Path, required=True)
    p.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--other-gestures', action='store_true')
    args = p.parse_args()
    if sys.platform != 'win32' or not __debug__:
        p.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    cmd = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec',
           '--enable-event-simulate', '--window-geometry', '40', '40', '1680', '960',
           '--python-exit-code', '1', '--python', str(Path(__file__).resolve()), '--', str(fixtures)]
    log = root / 'events.log'
    env = isolated_environment(root)
    env['AXISMELD_ESC_OTHER'] = '1' if args.other_gestures else ''
    stages = ('main-cancel', 'modeling-cancel') if args.other_gestures else (
        'cancel', 'control', 'restart', 'second', 'tool')
    result = run_private(cmd, env, log, timeout=90)
    data = log.read_bytes()
    passed = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
              and b'MARKING_ESCAPE_OK' in data and data.rstrip().endswith(b'Blender quit')
              and not any(k in data for k in (b'Traceback', b'BLI_assert failed', b'Not freed memory blocks'))
              and all((root / (stage + '.png')).is_file()
                      for stage in stages))
    (root / 'result.json').write_text(json.dumps(dict(result, passed=passed), indent=2), encoding='utf8')
    raise SystemExit(0 if passed else 1)


def settle():
    for _ in range(6):
        yield


def middle(rect):
    x, y, x1, y1 = rect
    return round((x + x1) / 2), round((y + y1) / 2)


def scenario(root):
    import bpy
    import bmesh
    import numpy as np
    from axismeld import hotbox_runtime, adapter
    from axismeld_hotbox_image_fixture import observed_radial_rectangles

    ctx = bpy.context
    win = ctx.window
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')

    def override():
        return ctx.temp_override(window=win, area=area, region=region)

    ctx.preferences.view.language = 'en_US'
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    bpy.utils.keyconfig_set(str(preset))
    ui = ctx.preferences.themes[0].user_interface
    for colors in (ui.wcol_menu, ui.wcol_menu_back, ui.wcol_menu_item):
        colors.inner = colors.inner_sel = (.8, .04, .65, 1)
    with override():
        hotbox_runtime.reload_settings(ctx, session={'schema_version': 1, 'settings': {
            'transparency': 0, 'appearance': {'theme_background': True, 'brightness': 0}}})
        cube = ctx.active_object
        assert cube.type == 'MESH' and cube.select_get()
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert bpy.ops.mesh.select_mode(type='FACE') == {'FINISHED'}
    yield from settle()
    scale = ctx.preferences.system.ui_scale
    origin = region.x + region.width // 2, region.y + region.height // 2
    commands = []

    def geometry():
        bm = bmesh.from_edit_mesh(cube.data)
        return ([tuple(v.co) for v in bm.verts], [tuple(v.index for v in e.verts) for e in bm.edges],
                [tuple(v.index for v in f.verts) for f in bm.faces])

    def selection():
        bm = bmesh.from_edit_mesh(cube.data)
        return dict(mask=tuple(ctx.tool_settings.mesh_select_mode),
                    selected=[[item.index for item in seq if item.select]
                              for seq in (bm.verts, bm.edges, bm.faces)])

    def record(stage, **fields):
        with (root / 'events.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(dict(stage=stage, mode=ctx.mode, commands=commands,
                                  selection=selection(), expected=expected,
                                  modals=[op.bl_idname for op in win.modal_operators], **fields)), file=stream)

    def event(kind, value, pos, **mods):
        record('event', kind=kind, value=value, pos=pos, **mods)
        win.event_simulate(type=kind, value=value, x=pos[0], y=pos[1], **mods)

    def capture(label):
        path = root / (label + '.png')
        record(label)
        assert [op.bl_idname for op in win.modal_operators] == ['VIEW3D_OT_axismeld_hotbox']
        with override():
            bpy.ops.screen.screenshot(filepath=str(path))
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            width, height = image.size
            pixels = np.asarray(image.pixels[:], dtype=np.float32).reshape(height, width, 4)
            directions = ('N', 'NE', 'E', 'SE', 'S', 'SW', 'W')
            return observed_radial_rectangles(pixels, scale, directions)['rects']
        finally:
            bpy.data.images.remove(image)

    original = adapter.run

    def trace(context, command, **kwargs):
        result = original(context, command, **kwargs)
        commands.append((command, sorted(result)))
        record('dispatch')
        return result

    initial = geometry()

    def drag(stage, direction):
        event('MOUSEMOVE', 'NOTHING', origin)
        yield from settle()
        event('RIGHTMOUSE', 'PRESS', origin)
        yield from settle()
        point = middle(capture(stage)[direction])
        event('MOUSEMOVE', 'NOTHING', point)
        yield from settle()
        return point

    def cancel(stage, early):
        before = selection()
        count = len(commands)
        point = yield from drag(stage, 'N')
        event('ESC', 'PRESS', point)
        yield from settle()
        record(stage + '-guard')
        assert [op.bl_idname for op in win.modal_operators] == ['VIEW3D_OT_axismeld_hotbox_release_guard']
        if early:
            event('ESC', 'RELEASE', point)
        event('RIGHTMOUSE', 'RELEASE', point)
        yield from settle()
        record(stage + '-clean')
        assert not win.modal_operators and before == selection() and count == len(commands)

    expected = []
    if os.environ.get('AXISMELD_ESC_OTHER') == '1':
        keep, guard = ['VIEW3D_OT_axismeld_hotbox'], ['VIEW3D_OT_axismeld_hotbox_release_guard']
        invalid = []
        for label, key, shift in (('main', 'SPACE', False), ('modeling', 'RIGHTMOUSE', True)):
            before = selection()
            layout = tuple((a.type, a.width, a.height) for a in win.screen.areas)
            yield from cancel(label + '-cancel', False)
            event('MOUSEMOVE', 'NOTHING', origin)
            yield from settle()
            if shift:
                event('LEFT_SHIFT', 'PRESS', origin, shift=True)
            event(key, 'PRESS', origin, shift=shift)
            yield from settle()
            record(label + '-armed')
            assert [op.bl_idname for op in win.modal_operators] == keep
            event('ESC', 'RELEASE', origin, shift=shift)
            yield from settle()
            record(label + '-old-release')
            if [op.bl_idname for op in win.modal_operators] != keep:
                invalid.append(label)
            event('ESC', 'PRESS', origin, shift=shift)
            yield from settle()
            record(label + '-fresh-cancel')
            assert [op.bl_idname for op in win.modal_operators] == guard
            event('ESC', 'RELEASE', origin, shift=shift)
            event(key, 'RELEASE', origin, shift=shift)
            if shift:
                event('LEFT_SHIFT', 'RELEASE', origin)
            yield from settle()
            record(label + '-clean')
            assert not win.modal_operators and ctx.mode == 'EDIT_MESH' and ctx.edit_object == cube
            assert selection() == before and geometry() == initial
            assert layout == tuple((a.type, a.width, a.height) for a in win.screen.areas)
        assert not invalid, invalid
        return
    adapter.run = trace
    try:
        for early, stage, direction, command, mask in (
                (True, 'control', 'W', 'selection.vertex_mode', (True, False, False)),
                (False, 'second', 'S', 'selection.face_mode', (False, False, True))):
            yield from cancel('cancel' if early else 'restart', early)
            expected.append((command, ['FINISHED']))
            point = yield from drag(stage, direction)
            before = selection()
            if not early:
                event('ESC', 'RELEASE', point)
                yield from settle()
                record('second-after-old-release')
                retained = [op.bl_idname for op in win.modal_operators]
                assert before == selection() and commands == expected[:-1]
            event('RIGHTMOUSE', 'RELEASE', point)
            yield from settle()
            record(stage + '-released')
            assert not win.modal_operators and geometry() == initial
            if not early:
                assert retained == ['VIEW3D_OT_axismeld_hotbox'], retained
            assert commands == expected and selection()['mask'] == mask, commands
            assert ctx.mode == 'EDIT_MESH' and ctx.edit_object == cube
    finally:
        adapter.run = original

    before = selection()
    yield from cancel('tool', False)
    event('MOUSEMOVE', 'NOTHING', origin)
    yield from settle()
    event('W', 'PRESS', origin)
    yield from settle()
    record('move-armed')
    assert [op.bl_idname for op in win.modal_operators] == ['VIEW3D_OT_axismeld_hotbox']
    event('ESC', 'RELEASE', origin)
    yield from settle()
    record('move-after-old-release')
    retained = [op.bl_idname for op in win.modal_operators]
    event('W', 'RELEASE', origin)
    yield from settle()
    tool = ctx.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname
    record('finished', tool=tool)
    assert retained == ['VIEW3D_OT_axismeld_hotbox'] and not win.modal_operators
    assert tool == 'builtin.move' and selection() == before and geometry() == initial


def start():
    import bpy
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
    assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(root)
    bpy.context.preferences.use_preferences_save = False
    bpy.context.preferences.view.show_splash = False
    sys.path.insert(0, sys.argv[-1])
    steps = scenario(root)

    def tick():
        try:
            next(steps)
            return .025
        except StopIteration:
            print('MARKING_ESCAPE_OK', flush=True)
            bpy.ops.wm.quit_blender()
        except BaseException:
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)
    bpy.app.timers.register(tick, first_interval=1)


if __name__ == '__main__':
    start() if '--' in sys.argv else launch()
