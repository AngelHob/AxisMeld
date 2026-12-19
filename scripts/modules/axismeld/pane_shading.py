# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Apply a subset of Maya's Shading menu to other active model panels."""

_MODES = {'SOLID', 'WIREFRAME'}


def _supported(view):
    return (view and view.type == 'VIEW_3D' and view.shading.type in _MODES and
            not getattr(view, 'mirror_xr_session', False) and
            not (view.local_view is not None and view.axismeld_isolate_counts()))


def _targets(context):
    source, scene = context.space_data, context.scene
    if context.area.spaces.active != source or not _supported(source):
        return
    seen = {source.as_pointer()}
    for window in context.window_manager.windows:
        if window.scene != scene or not window.screen:
            continue
        for area in window.screen.areas:
            if area.type != 'VIEW_3D' or area.width < 2 or area.height < 2:
                continue
            view = area.spaces.active
            if view.as_pointer() in seen or not _supported(view):
                continue
            region = next((r for r in area.regions if r.type == 'WINDOW' and r.width > 1 and r.height > 1), None)
            if region:
                seen.add(view.as_pointer())
                yield window, area, region


def _changes(source, view, *, maya_target=False):
    src, dst = source.shading, view.shading
    yield dst, 'type', src.type
    wire = src.type == 'WIREFRAME'
    xray = 'show_xray_wireframe' if wire else 'show_xray'
    opacity = 'xray_alpha_wireframe' if wire else 'xray_alpha'
    yield dst, xray, getattr(src, xray)
    if getattr(src, xray):
        yield dst, opacity, getattr(src, opacity)
    if not wire:
        yield dst, 'show_backface_culling', src.show_backface_culling
        yield view.overlay, 'show_wireframes', source.overlay.show_wireframes
        # Maya copies the switch, keeping the destination's own fog parameters.
        if maya_target and hasattr(source, 'axismeld_fog_enabled') and hasattr(view, 'axismeld_fog_enabled'):
            yield view, 'axismeld_fog_enabled', source.axismeld_fog_enabled
        # Default Material is not part of Maya's Apply Current to All.
        if ('SINGLE' not in {src.color_type, dst.color_type} and
                (src.color_type == 'TEXTURE') != (dst.color_type == 'TEXTURE')):
            yield dst, 'color_type', 'TEXTURE' if src.color_type == 'TEXTURE' else 'RESTORE'


def _apply(context, targets):
    import bpy
    from bl_ui.space_axismeld_layout import is_maya
    source = context.space_data
    maya_source = is_maya(context)
    changed = []
    try:
        for window, area, region in targets:
            view = area.spaces.active
            with context.temp_override(window=window, area=area, region=region):
                for owner, key, value in _changes(source, view, maya_target=maya_source and is_maya(bpy.context)):
                    previous = getattr(owner, key)
                    if value == previous:
                        continue
                    if owner.is_property_readonly(key):
                        raise RuntimeError('Read-only viewport setting')
                    changed.append((window, area, region, owner, key, previous))
                    if key == 'color_type':
                        if bpy.ops.view3d.axismeld_solid_color('EXEC_DEFAULT', False, texture=True) != {'FINISHED'}:
                            raise RuntimeError('Unavailable texture override')
                    else:
                        setattr(owner, key, value)
                    if value != 'RESTORE' and getattr(owner, key) != value:
                        raise RuntimeError('Viewport setting was rejected')
                area.tag_redraw()
    except (ReferenceError, AttributeError, RuntimeError, TypeError, ValueError):
        failed = False
        for window, area, region, owner, key, previous in reversed(changed):
            try:
                with context.temp_override(window=window, area=area, region=region):
                    if getattr(owner, key) != previous:
                        setattr(owner, key, previous)
                    area.tag_redraw()
            except (ReferenceError, AttributeError, RuntimeError, TypeError, ValueError):
                failed = True
        if failed:
            raise RuntimeError('Could not restore all viewport settings')
        return {'CANCELLED'}
    return {'FINISHED'}


def apply_current(context, *, execute):
    try:
        targets = tuple(_targets(context))
    except (ReferenceError, AttributeError, RuntimeError, TypeError):
        targets = ()
    if not execute:
        return bool(targets)
    return _apply(context, targets) if targets else {'CANCELLED'}
