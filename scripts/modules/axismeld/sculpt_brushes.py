# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later

"""Select built-in sculpt brushes in the caller's existing 3D view."""

ASSET_PATH = 'brushes/essentials_brushes-mesh_sculpt.blend/Brush/'
BRUSHES = {
    'sculpt.sculpt': ('Sculpt', 'Draw', 'DRAW'),
    'sculpt.smooth': ('Smooth', 'Smooth', 'SMOOTH'),
    'sculpt.relax': ('Relax', 'Relax Slide', 'TOPOLOGY'),
    'sculpt.grab': ('Grab', 'Grab', 'GRAB'),
    'sculpt.pinch': ('Pinch', 'Pinch/Magnify', 'PINCH'),
    'sculpt.flatten': ('Flatten', 'Flatten/Contrast', 'PLANE'),
    'sculpt.foamy': ('Foamy', 'Clay', 'CLAY'),
    'sculpt.scrape': ('Scrape', 'Scrape/Fill', 'PLANE'),
    'sculpt.wax': ('Wax', 'Clay Strips', 'CLAY_STRIPS'),
    'sculpt.knife': ('Knife', 'Draw Sharp', 'DRAW_SHARP'),
    'sculpt.smear': ('Smear', 'Nudge', 'NUDGE'),
    'sculpt.bulge': ('Bulge', 'Inflate/Deflate', 'INFLATE'),
    'sculpt.freeze': ('Freeze', 'Mask', 'MASK'),
    'sculpt.fill': ('Fill', 'Fill/Deepen', 'PLANE'),
}
OPTIONS = {body + '.options': body for body in BRUSHES}

# These edit stroke parameters only. Do not add them to the asset activation map.
STROKES = {
    'sculpt.spray': ('Spray', 'Draw: Spaced Dabs with Jitter…',
                     'Confirm spaced Draw dabs scattered along the stroke. Keeps your existing tip.'),
    'sculpt.repeat': ('Repeat', 'Draw: Repeated Spaced Dabs…',
                      'Confirm repeated Draw dabs with no position jitter. Keeps your existing tip.'),
    'sculpt.imprint': ('Imprint', 'Draw: Anchored Stamp…',
                       'Confirm a single Draw dab scaled by dragging. Keeps your existing tip.'),
}
STROKE_OPTIONS = frozenset(body + '.options' for body in STROKES)
STROKE_COMMANDS = STROKE_OPTIONS.union(STROKES)

# Keep the RTC stem in BRUSHES independent of the visible Blender adaptation.
BRUSH_LABELS = {
    'sculpt.relax': 'Relax Slide (Shift to Relax)',
    'sculpt.foamy': 'Foamy (Clay)',
    'sculpt.wax': 'Wax (Clay Strips)',
    'sculpt.knife': 'Knife (Draw Sharp)',
    'sculpt.smear': 'Smear (Nudge)',
}
BRUSH_HINTS = {
    'sculpt.relax': 'Sculpt Mode: drag to slide. Use the Smooth gesture (Shift-drag by default) to relax.',
    'sculpt.foamy': 'Sculpt Mode: build soft forms with Clay, which also flattens the surface slightly.',
    'sculpt.wax': 'Sculpt Mode: add or remove material with the square falloff of Clay Strips.',
    'sculpt.knife': 'Sculpt Mode: carve fine strokes with Draw Sharp, without a stamp or topology cuts.',
    'sculpt.smear': 'Sculpt Mode: Nudge moves vertices along the brush area plane in the stroke direction.',
}


def resolve(reference, command):
    """Accept only the paired Maya option belonging to this mapped brush."""
    entry = BRUSHES.get(command)
    if not entry:
        return None
    stem = entry[0]
    row = 'maya.modeling.mesh_tools.sculpting_tools.' + stem.lower() + '_tool'
    option = reference.get('options') or {}
    if (reference.get('id') == row and reference.get('maya_command') == 'SetMesh' + stem + 'Tool' and
            option.get('id') == row + '.options' and option.get('maya_command') == 'ShowMesh' + stem + 'ToolOptions'):
        return command + '.options'
    return None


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
