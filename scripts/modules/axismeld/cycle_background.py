# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Cycle native viewport backgrounds without changing the theme or world."""

KEY = 'view.cycle_background'
_cycles = {}


def available(context, key):
    view = getattr(context, 'space_data', None)
    area = getattr(context, 'area', None)
    if (key != KEY or not area or area.type != 'VIEW_3D' or not view or
            area.spaces.active != view or not view.region_3d or not context.workspace or
            not context.screen or getattr(view, 'mirror_xr_session', False)):
        return False, "Use an active 3D Viewport"
    shading = view.shading
    if shading.type not in {'WIREFRAME', 'SOLID'}:
        return False, "Use Wireframe or Solid shading"
    if (shading.is_property_readonly('background_type') or
            shading.is_property_readonly('background_color')):
        return False, "Viewport background is read-only"
    return True, ""


def _clear(_filepath):
    # Non-persistent load_pre handlers are dropped by Blender on file load.
    _cycles.clear()


def _snapshot(shading):
    return shading.background_type, tuple(shading.background_color)


def _steps(original):
    from mathutils import Color

    palette = tuple(('VIEWPORT', tuple(Color((gray,) * 3).from_srgb_to_scene_linear()))
                    for gray in (0.0, 0.36, 0.631))
    if original[0] == 'VIEWPORT':
        for index, (_, rgb) in enumerate(palette):
            if all(abs(a - b) < 1e-6 for a, b in zip(original[1], rgb)):
                return palette[index + 1:] + palette[:index] + (original,)
    return palette + (original,)


def _apply(shading, target):
    kind, color = target
    if tuple(shading.background_color) != color:
        shading.background_color = color
    if shading.background_type != kind:
        shading.background_type = kind


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}

    import bpy

    view = context.space_data
    identity = (context.workspace.session_uid, context.screen.session_uid,
                context.area.as_pointer(), view.as_pointer(), view.region_3d.as_pointer())
    shading = view.shading
    before = _snapshot(shading)
    expected, steps = _cycles.get(identity, (None, ()))
    if before != expected:
        steps = _steps(before)
    try:
        _apply(shading, steps[0])
    except (AttributeError, TypeError, ValueError, RuntimeError):
        _apply(shading, before)
        return {'CANCELLED'}

    _cycles.pop(identity, None)
    handlers = bpy.app.handlers.load_pre
    if len(steps) > 1:
        if len(_cycles) >= 128:
            _cycles.pop(next(iter(_cycles)))
        _cycles[identity] = (_snapshot(shading), steps[1:])
        if _clear not in handlers:
            handlers.append(_clear)
    elif not _cycles and _clear in handlers:
        handlers.remove(_clear)
    return {'FINISHED'}
