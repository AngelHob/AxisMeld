# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check sidebar bounds, resizing and a disposable extension panel on the private desktop."""
import os
from pathlib import Path
import sys
import traceback

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_menu_palette_events import gesture, prefs, shot, wait

assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.online_access and __debug__


class VIEW3D_PT_sidebar_inset_probe(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_label = 'Extension probe'
    bl_category = 'Probe'

    def draw(self, context):
        self.layout.prop(context.space_data, 'show_gizmo', text='Show Gizmos', toggle=True)


def suite():
    win = bpy.context.window
    assert win.workspace.get('axismeld_maya_layout')
    assert bpy.context.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    view = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    panel = next(r for r in view.regions if r.type == 'UI')
    space = view.spaces.active

    def measure(name):
        gap = round(5 * prefs.system.ui_scale)
        right = view.x + view.width - panel.x - panel.width
        top = view.y + view.height - panel.y - panel.height
        print('SIDEBAR_INSET', name, panel.width, panel.height, right, top, gap, flush=True)
        shot(win, name)
        assert abs(right - gap) <= 1 and top >= gap - 1 and panel.width > 80
        return panel.width

    def navigation():
        # Native navigation group, fourth mini button toggles perspective.
        window = next(r for r in view.regions if r.type == 'WINDOW')
        scale = prefs.system.ui_scale
        radius = (10 + prefs.view.gizmo_size_navigate_v3d / 2) * scale
        point = panel.x - round(22.5 * scale), window.y + window.height - 1 - round(2.2 * radius + 90 * scale)
        original = space.region_3d.view_perspective
        assert original in {'PERSP', 'ORTHO'}
        for expected in (('PERSP' if original == 'ORTHO' else 'ORTHO'), original):
            yield from gesture(win, point)
            yield from wait(8)
            assert space.region_3d.view_perspective == expected, (point, expected, space.region_3d.view_perspective)
        print('SIDEBAR_NAVIGATION', panel.x, point, flush=True)

    space.show_region_ui = True
    yield from wait(16)
    panel.active_panel_category = 'Modeling Toolkit'
    yield from wait()
    width = measure('toolkit')
    yield from navigation()
    for _ in range(2):
        space.show_region_ui = False
        yield from wait(15)
        space.show_region_ui = True
        yield from wait(15)
        assert abs(panel.width - width) <= 1, (width, panel.width)
    x, y = panel.x, panel.y + panel.height // 2
    for kind, value, offset in (('MOUSEMOVE', 'NOTHING', 0), ('LEFTMOUSE', 'PRESS', 0),
                                ('MOUSEMOVE', 'NOTHING', -14), ('MOUSEMOVE', 'NOTHING', -80),
                                ('LEFTMOUSE', 'RELEASE', -80)):
        win.event_simulate(type=kind, value=value, x=x + offset, y=y)
        yield from wait(4)
    yield from wait()
    assert measure('wider') > width + 20
    yield from navigation()
    bpy.utils.register_class(VIEW3D_PT_sidebar_inset_probe)
    try:
        yield from wait()
        panel.active_panel_category = 'Probe'
        yield from wait()
        assert panel.active_panel_category == 'Probe'
        measure('extension')
        before = space.show_gizmo
        point = panel.x + panel.width // 2, panel.y + panel.height - round(43 * prefs.system.ui_scale)
        yield from gesture(win, point)
        assert space.show_gizmo != before, point
        space.show_gizmo = before
        panel.active_panel_category = 'Modeling Toolkit'
    finally:
        bpy.utils.unregister_class(VIEW3D_PT_sidebar_inset_probe)
    prefs.view.ui_scale = 1.25
    yield from wait(18)
    measure('scaled')
    yield from navigation()
    print('AXISMELD_SIDEBAR_INSET_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
