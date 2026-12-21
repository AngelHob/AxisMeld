# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the actual sidebar handle and compact menu with clicks on a private desktop."""
import os
from pathlib import Path
import sys
import traceback

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_menu_palette_events import find, gesture, glyph, prefs, shot, wait, escape


def suite():
    win = bpy.context.window
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(10)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.axismeld.maya_layout() == {'FINISHED'}
        yield from wait(20)
    view, = [a for a in win.screen.areas if a.type == 'VIEW_3D']
    props, = [a for a in win.screen.areas if a.type == 'PROPERTIES']
    tree, = [a for a in win.screen.areas if a.type == 'OUTLINER']
    sidebar = next(r for r in view.regions if r.type == 'UI')
    nav = next(r for r in props.regions if r.type == 'NAVIGATION_BAR')
    assert nav.alignment == 'RIGHT' and nav.x > props.x
    initial = props.spaces.active.as_pointer()
    assert not view.spaces.active.show_region_ui
    assert not any(item.type == 'N' and item.active and not (item.ctrl or item.shift or item.alt or item.oskey)
                   for config in (bpy.context.window_manager.keyconfigs.active,
                                  bpy.context.window_manager.keyconfigs.user)
                   for keymap in config.keymaps if keymap.name in {'3D View Generic', '3D View'}
                   for item in keymap.keymap_items)

    def click_handle():
        window = view.axismeld_active_view_region
        scale = prefs.system.ui_scale
        point = (window.x + window.width - 1 - round(9 * scale),
                 window.y + window.height - 1 - round(20 * scale))
        print('ARROW', scale, point, flush=True)
        yield from gesture(win, point)
        yield from wait(7)
        assert view.spaces.active.show_region_ui and sidebar.width > 80, (sidebar.width, point)
        assert props.spaces.active.as_pointer() == initial

    def outliner_labels(screen, labels):
        head = next(r for r in tree.regions if r.type == 'HEADER')
        bottom = head.y
        group = screen[bottom:bottom + head.height // 2, head.x:head.x + head.width]
        points = [find(group, label, head.x, bottom) for label in labels]
        left = [p[0] - glyph(k).shape[1] // 2 - head.x for p, k in zip(points, labels)]
        gaps = [left[i+1] - left[i] - glyph(labels[i]).shape[1] for i in range(2)]
        print('OUTLINER', labels, left, gaps, head.x, head.width, flush=True)
        scale = prefs.system.ui_scale
        assert 0 <= left[0] <= 20 * scale and all(1 <= gap <= 29 * scale for gap in gaps)
        return points

    screen = shot(win, 'layout-en')
    points = outliner_labels(screen, ('Display', 'Show', 'Panels'))
    for label, point in zip(('display', 'show', 'panels'), points):
        yield from gesture(win, point)
        popup = shot(win, 'outliner-' + label)
        below = slice(max(0, point[1] - 140), point[1] - 15)
        assert (abs(screen[below, :tree.x + tree.width] -
                    popup[below, :tree.x + tree.width]) > .05).sum() > 900, label
        yield from escape(win)
    yield from click_handle()
    assert sidebar.active_panel_category == 'Modeling Toolkit', sidebar.active_panel_category
    screen = shot(win, 'sidebar-toolkit')
    top = view.y + view.height
    # The native mode selector now precedes View. Keep the glyph search above the scene.
    head = screen[top-58:top, view.x:view.x+295]
    title = find(head, 'View', view.x, top-58)
    yield from gesture(win, title)
    popup = shot(win, 'view-menu')
    target = find(popup[:title[1]-8, view.x:view.x+360], 'Sidebar', view.x)
    yield from gesture(win, target)
    yield from wait(7)
    assert not view.spaces.active.show_region_ui
    assert props.spaces.active.as_pointer() == initial

    # The button must remain separate from the orientation gizmo at a second UI scale.
    prefs.view.ui_scale = 1.25
    yield from wait(14)
    shot(win, 'layout-125')
    yield from click_handle()
    view.spaces.active.show_region_ui = False
    prefs.view.ui_scale = 1.0
    prefs.view.language = 'zh_HANS'
    prefs.view.use_translate_interface = True
    yield from wait(16)
    screen = shot(win, 'layout-zh')
    outliner_labels(screen, ('显示', '显示对象', '面板'))
    print('AXISMELD_NATIVE_SIDEBAR_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .022
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
