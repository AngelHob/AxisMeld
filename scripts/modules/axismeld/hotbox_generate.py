# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed Grease Pencil bindings for the Generate chapter of the space hotbox."""

_ROOT = 'modeling.generate'
_ROW = 'maya.' + _ROOT + '.'
_PREFIX = 'generate.'
_ACTIONS = {
    'paint_effects_tool': (
        'PaintEffectsTool', 'Draw Grease Pencil',
        'Start drawing on the active Grease Pencil object without creating a stroke'),
    'paint_effects_tool.options': (
        'PaintEffectsToolOptions', 'Options',
        'Activate Draw and open advanced Grease Pencil brush settings'),
    'get_brush': (
        'PfxGetBrush', 'Choose Grease Pencil Brush…',
        'Open the Grease Pencil brush asset shelf'),
    'template_brush_settings': (
        'TemplateBrushSettings', 'Current Brush Settings…',
        'Edit the current Grease Pencil brush and unified settings'),
    'save_brush_preset': (
        'SaveBrushPreset', 'Save Grease Pencil Brush As…',
        'Save a copy of the active brush asset and activate it'),
    'reset_template_brush': (
        'ResetTemplateBrush', 'Revert Grease Pencil Brush…',
        'Reload the active brush from its asset library and discard unsaved brush changes'),
    'make_paintable': (
        'MakePaintable', 'Grease Pencil Surface Placement…',
        'Set scene placement, normal offset, selection filtering and snap points for new strokes. No object is marked'),
    'paint_on_paintable_objects': (
        'PaintOnPaintableObjects', 'Draw on Surfaces',
        'Use scene surface placement for new Grease Pencil strokes. Keep offset and target options'),
    'paint_on_view_plane': (
        'PaintOnViewPlane', 'Draw on View Plane',
        'Draw new strokes on the view plane through the object origin'),
    'get_settings_from_selected_stroke': (
        'GetSettingsFromSelectedStroke', 'Use Selected Stroke Material',
        'Activate the material slot of one selected stroke without changing the brush'),
    'apply_settings_to_selected_strokes': (
        'ApplySettingsToSelectedStroke', 'Assign Active Material to Selected Strokes',
        'Apply the active material slot to fully selected strokes. Keep brush, radius and opacity'),
    'flip_tube_direction': (
        'PfxFlipTubeDir', 'Reverse Selected Grease Pencil Strokes',
        'Reverse the point order in whole selected strokes. Leave brush settings unchanged'),
    'curve_utilities.simplify_stroke_path_curves': (
        'SimplifyStrokePathCurves', 'Simplify Selected Strokes',
        'Simplify selected open polylines by one step. Adjust with F9'),
    'curve_utilities.transfer_all_strokes_to_new_object': (
        'PfxBrushTransfer', 'Separate Selected Strokes',
        'Move selected strokes to a new Grease Pencil object. Moving all leaves the original empty'),
}
ROWS = {_ROW + key: _PREFIX + key for key in _ACTIONS}
COMMANDS = frozenset(ROWS.values())
_SURFACE = 'paint_on_paintable_objects'
_VIEW = 'paint_on_view_plane'
_PLACEMENTS = {_SURFACE, _VIEW}
_ERRORS = (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)


def binding(row):
    """The MEL name is provenance only. Never execute input from a menu or saved profile."""
    key = ROWS[row['id']]
    suffix = key.removeprefix(_PREFIX)
    maya, label, reason = _ACTIONS[suffix]
    indicator = 'radio' if suffix in _PLACEMENTS else ''
    if (row.get('maya_command') != maya or row.get('indicator', '') != indicator or
            row.get('kind') != 'item' or row.get('children')):
        raise ValueError('Unexpected Generate reference')
    return key, label, reason


def valid_node(identifier, key, parent_id, parent_command, children):
    if ROWS.get(identifier) != key:
        return False
    suffix = key.removeprefix(_PREFIX)
    parent = identifier.rpartition('.')[0] if '.' in suffix else _ROOT
    body = key.removesuffix('.options') if suffix.endswith('.options') else ''
    if parent_id != parent or parent_command != body:
        return False
    option = ROWS.get(identifier + '.options')
    return (len(children) == 1 and children[0].get('command') == option) if option else not children


def state(context, key):
    suffix = key.removeprefix(_PREFIX)
    if suffix not in _PLACEMENTS:
        return None
    try:
        settings = context.tool_settings
        place = settings.gpencil_stroke_placement_view3d
        on = (place == 'SURFACE' if suffix == _SURFACE else
              place == 'ORIGIN' and settings.gpencil_sculpt.lock_axis == 'VIEW')
        return 'radio', on
    except _ERRORS:
        return None


def _view(context):
    from bl_ui.space_axismeld_layout import is_maya_panel
    from .commands import PRESET_NAME

    return (context.area.type == 'VIEW_3D' and context.region.type == 'WINDOW' and
            context.area.spaces.active == context.space_data and
            context.window_manager.keyconfigs.active.name == PRESET_NAME and
            not context.window_manager.is_interface_locked and is_maya_panel(context) and
            context.window.scene == context.scene and context.window.view_layer == context.view_layer and
            context.view_layer.objects.active == context.active_object and not context.screen.is_animation_playing)


def available(context, key, *, cache=None):
    if key not in COMMANDS:
        return False, 'Unknown Generate command'
    try:
        obj = context.active_object
        if not obj or obj.type != 'GREASEPENCIL':
            return False, 'Choose an active Grease Pencil object'
        if cache is None:
            cache = {}
        if 'generate.view' not in cache:
            cache['generate.view'] = _view(context)
        if not cache['generate.view']:
            return False, 'Stop playback and use the original Maya viewport'
        suffix = key.removeprefix(_PREFIX)
        if suffix in _PLACEMENTS:
            if context.mode != 'PAINT_GREASE_PENCIL':
                return False, 'Enter Grease Pencil Draw Mode first'
            settings = context.tool_settings
            if (not context.scene.is_editable or context.scene.library or context.scene.override_library or
                    settings.is_property_readonly('gpencil_stroke_placement_view3d') or
                    (suffix == _VIEW and settings.gpencil_sculpt.is_property_readonly('lock_axis')) or
                    state(context, key) is None):
                return False, 'Stroke placement is read only'
            return True, ''
        from . import brush_presets, generate_draw, generate_strokes, stroke_style, surface_ink
        if suffix in brush_presets.SUPPORTED:
            return brush_presets.available(context, suffix, cache=cache)
        if suffix in surface_ink.SUPPORTED:
            return surface_ink.available(context, suffix, cache=cache)
        if suffix in stroke_style.SUPPORTED:
            return stroke_style.available(context, suffix, cache=cache)
        if suffix in generate_draw.SUPPORTED:
            return generate_draw.available(context, suffix)
        return generate_strokes.available(context, suffix, cache=cache)
    except _ERRORS:
        return False, 'Grease Pencil editing is unavailable here'


def _place(context, suffix):
    ts = context.tool_settings
    prior = ts.gpencil_stroke_placement_view3d
    prior_axis = ts.gpencil_sculpt.lock_axis
    try:
        if suffix == _VIEW:
            ts.gpencil_sculpt.lock_axis = 'VIEW'
        ts.gpencil_stroke_placement_view3d = 'SURFACE' if suffix == _SURFACE else 'ORIGIN'
    except _ERRORS:
        if ts.gpencil_stroke_placement_view3d != prior:
            ts.gpencil_stroke_placement_view3d = prior
        if suffix == _VIEW and ts.gpencil_sculpt.lock_axis != prior_axis:
            ts.gpencil_sculpt.lock_axis = prior_axis
        return {'CANCELLED'}
    context.area.tag_redraw()
    return {'FINISHED'}


def _target(context):
    obj = context.active_object
    layer = obj.data.layers.active
    paint = context.tool_settings.gpencil_paint
    brush = paint and paint.brush
    tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
    return (context.workspace.session_uid, context.scene.session_uid, context.view_layer.as_pointer(),
            context.mode, context.scene.frame_current, obj.session_uid, obj.data.session_uid,
            layer.as_pointer() if layer else 0, brush.session_uid if brush else 0,
            tool.idname if tool else '', obj.active_material_index)


def run(context, key):
    cache = {}
    if not available(context, key, cache=cache)[0]:
        return {'CANCELLED'}
    suffix = key.removeprefix(_PREFIX)
    if suffix in _PLACEMENTS:
        return _place(context, suffix)
    from . import brush_presets, generate_draw, generate_strokes, stroke_style, surface_ink
    if suffix in brush_presets.SUPPORTED:
        return brush_presets.run(context, suffix, cache=cache)
    if suffix in surface_ink.SUPPORTED:
        return surface_ink.run(context, suffix, cache=cache)
    if suffix in stroke_style.SUPPORTED:
        return stroke_style.run(context, suffix)
    if suffix in generate_strokes.SUPPORTED:
        # Keep the current selection and one native undo step. No tool or window changes.
        return generate_strokes.run(context, suffix, cache=cache)
    from bl_ui.space_axismeld_dock import _after_hotbox_release
    source = _target(context)

    def open_draw(ctx, _token):
        if not available(ctx, key)[0] or _target(ctx) != source:
            return {'CANCELLED'}
        return generate_draw.run(ctx, suffix)

    return _after_hotbox_release(context, open_draw, defer=True)
