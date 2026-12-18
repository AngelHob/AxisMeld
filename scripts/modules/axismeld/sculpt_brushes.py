# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later

"""Select built-in sculpt brushes in the caller's existing 3D view."""

ASSET_PATH = 'brushes/essentials_brushes-mesh_sculpt.blend/Brush/'
BRUSHES = {
    'sculpt.sculpt': ('Sculpt', 'Draw', 'DRAW'),
    'sculpt.smooth': ('Smooth', 'Smooth', 'SMOOTH'),
    'sculpt.grab': ('Grab', 'Grab', 'GRAB'),
    'sculpt.pinch': ('Pinch', 'Pinch/Magnify', 'PINCH'),
    'sculpt.flatten': ('Flatten', 'Flatten/Contrast', 'PLANE'),
    'sculpt.scrape': ('Scrape', 'Scrape/Fill', 'PLANE'),
    'sculpt.bulge': ('Bulge', 'Inflate/Deflate', 'INFLATE'),
    'sculpt.freeze': ('Freeze', 'Mask', 'MASK'),
    'sculpt.fill': ('Fill', 'Fill/Deepen', 'PLANE'),
}


def available(context, key):
    if key not in BRUSHES or context.mode != "SCULPT":
        return False
    obj = context.sculpt_object
    return bool(
        context.area and context.area.type == "VIEW_3D" and
        context.region and context.region.type == "WINDOW" and
        obj and obj == context.active_object and obj.type == "MESH" and
        obj.is_editable and obj.data.is_editable and
        obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)
    )


def active(context, key):
    if not available(context, key):
        return False
    _, name, kind = BRUSHES[key]
    tool = context.workspace.tools.from_space_view3d_mode("SCULPT", create=False)
    paint = context.tool_settings.sculpt
    ref = paint.brush_asset_reference
    return bool(
        tool and tool.use_brushes and paint.brush and paint.brush.sculpt_brush_type == kind and
        ref and ref.asset_library_type == "ESSENTIALS" and
        ref.relative_asset_identifier.replace("\\", "/") == ASSET_PATH + name
    )
