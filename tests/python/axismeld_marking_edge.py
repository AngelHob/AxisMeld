# SPDX-License-Identifier: GPL-2.0-or-later
"""RMB at the usable lower-left edge, return from UV and reopen without a timer gap."""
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
    result = run_private(cmd, isolated_environment(root), log, timeout=90)
    data = log.read_bytes()
    passed = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
              and b'MARKING_EDGE_OK' in data and data.rstrip().endswith(b'Blender quit')
              and not any(k in data for k in (b'Traceback', b'BLI_assert failed', b'Not freed memory blocks'))
              and all((root / (stage + tail + '.png')).is_file()
                      for stage in ('cancel', 'object', 'vertex') for tail in ('', '-uv')))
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
    from axismeld_hotbox_image_fixture import (
        observed_radial_rectangles, observed_menu_rectangles, menu_background_mask)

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
    left = region.x
    if area.spaces.active.show_region_toolbar:
        left = max((r.x + r.width for r in area.regions
                    if r.type == 'TOOLS' and r.width > 1 and r.x <= region.x), default=left)
    origin = left + round(8 * scale), region.y + round(10 * scale)
    commands = []

    def geometry():
        bm = bmesh.from_edit_mesh(cube.data)
        return ([tuple(v.co) for v in bm.verts], [tuple(v.index for v in e.verts) for e in bm.edges],
                [tuple(v.index for v in f.verts) for f in bm.faces])

    def record(stage, **fields):
        with (root / 'events.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(dict(stage=stage, mode=ctx.mode, commands=commands,
                                  modals=[op.bl_idname for op in win.modal_operators], **fields)), file=stream)

    def event(kind, value, pos):
        record('event', kind=kind, value=value, pos=pos)
        win.event_simulate(type=kind, value=value, x=pos[0], y=pos[1])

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
            boxes = observed_menu_rectangles(menu_background_mask(pixels), 35*scale, 13*scale)
            record(label + '-boxes', boxes=boxes)
            directions = ('N', 'NE', 'E', 'SE', 'S', 'SW', 'W')
            try:
                ring = observed_radial_rectangles(pixels, scale, directions)
            except AssertionError:
                if not label.endswith('-uv'):
                    raise
                # The new column abuts E and may share its four-connected background.
                ring = observed_radial_rectangles(pixels, scale, tuple(d for d in directions if d != 'E'))
            assert ring['center'][0] - origin[0] > 12*scale and ring['center'][1] - origin[1] > 12*scale
            return ring['rects'], set(boxes)
        finally:
            bpy.data.images.remove(image)

    def enter_uv(stage, already_pressed=False):
        if not already_pressed:
            event('MOUSEMOVE', 'NOTHING', origin)
            yield from settle()
            event('RIGHTMOUSE', 'PRESS', origin)
            yield from settle()
        ring, before = capture(stage)
        event('MOUSEMOVE', 'NOTHING', middle(ring['E']))
        yield from settle()
        buttons, after = capture(stage + '-uv')
        east = buttons.get('E', ring['E'])
        rows = [r for r in after - before if 32*scale < r[3]-r[1] < 63*scale
                and abs(r[3] - east[3]) < 8*scale and r[2] > east[2] + 35*scale
                and abs(r[0] - east[2 if 'E' in buttons else 0]) < 8*scale]
        assert len(rows) == 1, (stage, 'Expected one new two-row UV column', rows)
        return buttons

    original = adapter.run

    def trace(context, command, **kwargs):
        result = original(context, command, **kwargs)
        commands.append((command, sorted(result)))
        record('dispatch')
        return result

    initial = geometry()
    face = False, False, True
    assert tuple(ctx.tool_settings.mesh_select_mode) == face
    adapter.run = trace
    try:
        yield from enter_uv('cancel')
        event('RIGHTMOUSE', 'RELEASE', origin)
        yield from settle()
        record('cancelled')
        assert not commands and not win.modal_operators and ctx.mode == 'EDIT_MESH'
        assert tuple(ctx.tool_settings.mesh_select_mode) == face
        buttons = yield from enter_uv('object')
        # Queue all three events from this single callback, without travel to NE.
        event('RIGHTMOUSE', 'RELEASE', middle(buttons['NE']))
        event('MOUSEMOVE', 'NOTHING', origin)
        event('RIGHTMOUSE', 'PRESS', origin)
        yield from settle()
        record('reopened')
        assert ctx.mode == 'OBJECT' and ctx.active_object == cube and cube.select_get()
        assert commands == [('mode.object', ['FINISHED'])], commands
        buttons = yield from enter_uv('vertex', already_pressed=True)
        event('RIGHTMOUSE', 'RELEASE', middle(buttons['W']))
        yield from settle()
        record('finished')
        assert not win.modal_operators and ctx.mode == 'EDIT_MESH' and ctx.edit_object == cube
        assert tuple(ctx.tool_settings.mesh_select_mode) == (True, False, False)
        assert commands == [('mode.object', ['FINISHED']), ('selection.vertex_mode', ['FINISHED'])], commands
        assert geometry() == initial
    finally:
        adapter.run = original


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
            print('MARKING_EDGE_OK', flush=True)
            bpy.ops.wm.quit_blender()
        except BaseException:
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)
    bpy.app.timers.register(tick, first_interval=1)


if __name__ == '__main__':
    start() if '--' in sys.argv else launch()
