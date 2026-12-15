# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Regression cases using the native events and isolated fixture from the docking suite."""

import bpy


def exercise(root, settle, area_of, center, strip, event, pointer, dock, layout):
    # Reload the saved single-viewport fixture, keeping the persistence checks independent.
    path = root / 'docking-categories.blend'
    assert path.is_file()
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=True, use_scripts=False) == {'FINISHED'}
    yield from settle(14)
    win = bpy.context.window
    page, = (a for a in win.screen.areas if a.type == 'VIEW_3D' and len(a.spaces) == 2)
    yield from dock(win, page, 'CLOSE')
    view = area_of(win, 'VIEW_3D')
    out = area_of(win, 'OUTLINER')
    view.spaces.active.lens = 35
    windows = bpy.context.window_manager.windows

    # External changes to the remembered width must not invert the area boundary.
    yield from dock(win, out, 'ALIGN_LEFT')
    for bad in (0, 2**31 - 1):
        yield from dock(win, out, 'TOGGLE')
        folded = out.width
        key, = (name for name in win.screen.keys() if name.startswith('axismeld_dock_extent_'))
        win.screen[key] = bad
        yield from dock(win, out, 'TOGGLE')
        assert folded < out.width < view.width and out.x + out.width <= view.x, layout(win)
    yield from dock(win, out, 'ALIGN_TOP')

    # Reject the operation at either end of a pending edit. Esc still belongs to Translate.
    region = next(r for r in view.regions if r.type == 'WINDOW')
    original = layout(win)
    with bpy.context.temp_override(window=win, area=view, region=region):
        assert bpy.ops.transform.translate('INVOKE_DEFAULT') == {'RUNNING_MODAL'}
    yield from settle()
    yield from dock(win, view, 'DUPLICATE', allowed=False)
    yield from dock(win, out, 'MERGE', xy=center(view), allowed=False)
    assert layout(win) == original and any(op.bl_idname == 'TRANSFORM_OT_translate' for op in win.modal_operators)
    yield from event(win, center(view), 'ESC', 'PRESS')
    yield from event(win, center(view), 'ESC', 'RELEASE')
    assert not any(op.bl_idname == 'TRANSFORM_OT_translate' for op in win.modal_operators)

    # During a drag, an unrelated duplicate must not switch the pressed tab's identity.
    yield from dock(win, view, 'DUPLICATE')
    view.spaces.active.lens = 77
    yield from dock(win, view, 'SELECT', 1)
    start = strip(view, 140)
    yield from event(win, start)
    yield from event(win, start, 'LEFTMOUSE', 'PRESS')
    assert any(op.bl_idname == 'SCREEN_OT_axismeld_dock' for op in win.modal_operators)
    yield from dock(win, view, 'DUPLICATE', 1, allowed=False)
    yield from event(win, center(out))
    yield from event(win, center(out), 'LEFTMOUSE', 'RELEASE')
    yield from settle()
    assert out.spaces.active.lens == 77 and view.spaces.active.lens == 35
    yield from dock(win, out, 'CLOSE')
    assert out.type == 'OUTLINER'

    # The grip floats a single editor and a group in their own center. Target
    # the triangle below the opposite strip, where an edge split would otherwise win.
    for group in (False, True):
        if group:
            yield from dock(win, view, 'DUPLICATE')
            view.spaces.active.lens = 77
        yield from pointer(win, strip(view, 10), center(view))
        assert len(windows) == 2
        child = next(w for w in windows if w != win)
        floating = area_of(child, 'VIEW_3D')
        lenses = [s.lens for s in floating.spaces]
        assert lenses == ([77, 35] if group else [35]), lenses
        scale = bpy.context.preferences.system.ui_scale
        triangle = (out.x + round(8 * scale) + win.x - child.x,
                    out.y + out.height - round(24 * scale) + win.y - child.y)
        yield from pointer(child, strip(floating, 10), triangle)
        assert len(windows) == 1 and out.type == 'VIEW_3D'
        assert len(out.spaces) == (3 if group else 2), layout(win)
        if group:
            yield from dock(win, out, 'CLOSE', 3)
        yield from dock(win, out, 'RIGHT', 2, center(out))
        view = area_of(win, 'VIEW_3D')
        assert view.spaces.active.lens == 35

    # A native selector change bypasses the dock operator. A stale grip must
    # cancel even if the same area survived and still has one visible tab.
    start = strip(view, 10)
    yield from event(win, start)
    yield from event(win, start, 'LEFTMOUSE', 'PRESS')
    assert any(op.bl_idname == 'SCREEN_OT_axismeld_dock' for op in win.modal_operators)
    view.type = 'PROPERTIES'
    yield from settle()
    changed = layout(win)
    yield from event(win, center(out))
    yield from event(win, center(out), 'LEFTMOUSE', 'RELEASE')
    yield from settle()
    assert changed == layout(win) and out.type == 'OUTLINER'
    assert not any(op.bl_idname == 'SCREEN_OT_axismeld_dock' for op in win.modal_operators)

    # Native history travels with the last page, but is never an extra tab.
    yield from dock(win, view, 'MERGE', xy=center(out))
    assert out.type == 'PROPERTIES' and len(out.spaces) == 3
    yield from dock(win, out, 'SELECT', 3, allowed=False)
    out.type = 'VIEW_3D'
    yield from settle()
    assert out.spaces.active.lens == 35
    print('AXISMELD_DOCK_SAFETY_PASS', flush=True)
