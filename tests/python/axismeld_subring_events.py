# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated first-launch GUI smoke, no factory reset, preset or theme override."""
import os
from pathlib import Path
import sys
import traceback

import bpy

root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
output = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert output.is_relative_to(root)
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False


def suite():
    ctx = bpy.context
    assert not bpy.app.factory_startup, 'Test the shipped Maya layout without factory reset'
    win = ctx.window_manager.windows[0]
    areas = [a for a in win.screen.areas if a.type == 'VIEW_3D']
    area = max(areas, key=lambda a: a.width * a.height)
    view = next(r for r in area.regions if r.type == 'WINDOW')
    scale = ctx.preferences.system.ui_scale
    print('startup', win.workspace.name, ctx.window_manager.keyconfigs.active.name,
          [(a.x, a.y, a.width, a.height, a == area) for a in areas], scale, flush=True)

    # Center the entire menu including its long list. The native layout otherwise shifts
    # the ring upward in a 950px window, so a horizontal gesture misses the E button.
    cx = view.x + view.width // 2
    cy = view.y + view.height // 2 + round(100 * scale)

    def event(key, value='PRESS', dx=0, dy=0, **mods):
        win.event_simulate(type=key, value=value, x=cx + round(dx * scale),
                           y=cy + round(dy * scale), **mods)

    def modals():
        return [op.bl_idname for op in win.modal_operators]

    def capture(name):
        with ctx.temp_override(window=win, area=area, region=view):
            assert bpy.ops.screen.screenshot(filepath=str(output / (name + '.png'))) == {'FINISHED'}

    def verify_shell(name):
        import numpy as np
        image = bpy.data.images.load(str(output / (name + '.png')), check_existing=False)
        try:
            w, h = image.size
            rgb = np.empty(w * h * 4, dtype=np.float32)
            image.pixels.foreach_get(rgb)
            r, g, b = rgb.reshape(h, w, 4)[:, :, :3].transpose(2, 0, 1)
            blue = (b > .22) & (b - g > .08) & (g - r > .035)

            def count(x, y):
                left, right = round(cx + (x - 36) * scale), round(cx + (x + 36) * scale)
                low, high = round(cy + (y - 8) * scale), round(cy + (y + 8) * scale)
                return int(blue[low:high, left:right].sum())
            shell, point = count(104, -56), count(208, 0)
            print(name, 'blue pixels', shell, point, flush=True)
            assert shell > 300 * scale ** 2 and point < 40 * scale ** 2, (shell, point)
        finally:
            bpy.data.images.remove(image)

    with ctx.temp_override(window=win, area=area, region=view):
        if not ctx.active_object or ctx.active_object.type != 'MESH':
            bpy.ops.mesh.primitive_cube_add()
    event('MOUSEMOVE', 'NOTHING')
    yield .35
    event('RIGHTMOUSE')
    yield .35
    capture('startup-rmb')
    expected = ['VIEW3D_OT_axismeld_hotbox']
    assert modals() == expected, modals()
    event('MOUSEMOVE', 'NOTHING', 104)
    yield .4
    event('MOUSEMOVE', 'NOTHING', 104, -56)
    yield .3
    capture('startup-shell')
    assert modals() == expected, modals()
    if sys.platform == 'win32':
        # Blender's event simulator does not send anything to the OS.
        event('OSKEY', 'PRESS', 104, -56, oskey=True)
        event('LEFT_SHIFT', 'PRESS', 104, -56, oskey=True, shift=True)
        event('S', 'PRESS', 104, -56, oskey=True, shift=True)
        event('S', 'RELEASE', 104, -56, oskey=True, shift=True)
        event('LEFT_SHIFT', 'RELEASE', 104, -56, oskey=True)
        event('OSKEY', 'RELEASE', 104, -56)
        event('MOUSEMOVE', 'NOTHING', -104)
        yield .3
        capture('startup-frozen')
        verify_shell('startup-frozen')
        assert modals() == expected, modals()
    else:
        event('ESC')
        event('ESC', 'RELEASE')
    verify_shell('startup-shell')
    event('RIGHTMOUSE', 'RELEASE', -104)
    yield .3
    assert not modals() and ctx.mode == 'OBJECT', (modals(), ctx.mode)
    event('MOUSEMOVE', 'NOTHING')
    yield .2
    event('RIGHTMOUSE')
    yield .3
    assert modals() == expected, modals()
    event('RIGHTMOUSE', 'RELEASE')
    yield .3
    assert not modals() and ctx.mode == 'OBJECT', (modals(), ctx.mode)
    print('AXISMELD_SUBRING_EVENTS_PASS', flush=True)


steps = suite()


def tick():
    try:
        return next(steps)
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1.5)
