# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Resolve the live Channel Box owner separately from the viewport it operates on."""

from contextlib import contextmanager

COMMON = 'AXISMELD_CHANNEL'


def is_common(area):
    return bool(area and area.type == 'PROPERTIES' and area.spaces.active.context == COMMON and
                not area.spaces.active.use_pin_id)


def is_host(context):
    area = context.area
    return bool(area and (area.type == 'VIEW_3D' or is_common(area)))


def host_region(area):
    if not area or area.type not in {'VIEW_3D', 'PROPERTIES'}:
        return None
    kind = 'WINDOW' if area.type == 'PROPERTIES' else 'UI'
    return next((region for region in area.regions if region.type == kind), None)


def right_properties(area):
    return bool(area and area.type == 'PROPERTIES' and
                any(r.type == 'NAVIGATION_BAR' and r.alignment == 'RIGHT' and
                    r.width > 1 and r.height > 1 for r in area.regions))


def properties_view(context, props):
    """Resolve the unique adjacent view or the original source of a floating editor."""
    if not context.window or not right_properties(props):
        return None
    # Use the same native source as numeric edits, including detached Properties.
    return props.axismeld_tool_source()


def properties_for(context, view):
    if not view or view.type != 'VIEW_3D' or not context.screen:
        return None
    targets = [a for a in context.screen.areas if a.type == 'PROPERTIES' and
               properties_view(context, a) == view]
    return targets[0] if len(targets) == 1 else None


def source_area(context):
    area = context.area
    if area and area.type == 'VIEW_3D':
        return area
    if is_common(area):
        return properties_view(context, area)
    return None


def channel_area(context):
    """Return the Common host for a viewport gesture, preserving legacy and detached views."""
    area = context.area
    if is_common(area):
        return area
    if area and area.type == 'VIEW_3D':
        if not area.axismeld_channel_detached:
            props = properties_for(context, area)
            if is_common(props):
                return props
        return area
    return None


def view_space(context):
    view = source_area(context)
    return view.spaces.active if view else None


@contextmanager
def source_view(context):
    """Use a region only during this call, never retain it across a layout change."""
    area = source_area(context)
    if not area or context.area == area:
        yield area
        return
    region = area.axismeld_active_view_region
    if not region or region.width <= 1 or region.height <= 1:
        yield None
        return
    window = context.window.parent or context.window
    if area.id_data != window.screen:
        yield None
        return
    with context.temp_override(window=window, area=area, region=region):
        yield area
