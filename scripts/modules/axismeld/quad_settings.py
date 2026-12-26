# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Workspace tool options shared by the header, Modeling Toolkit and marking menu."""

from typing import NamedTuple

from .translations import iface


class Settings(NamedTuple):
    pick: float
    fill: float
    weld: float
    radius: float
    strength: float
    width: float
    extend: str
    relax: str


def read(context, tool):
    props = tool.operator_properties('mesh.axismeld_quad_draw')
    scale = context.preferences.system.ui_scale
    weld = props.weld_tolerance if props.auto_weld and not context.tool_settings.use_proportional_edit else 0
    return Settings(12.0 * scale, props.fill_radius * scale, weld * scale,
                    props.relax_radius * scale, props.relax_strength, props.strip_width * scale,
                    props.extend_mode, props.relax_mode)


def _reference_settings(context, layout, props):
    from . import menubar_runtime
    source = menubar_runtime.resolve_source(context)
    if not source or (context.area.type == 'VIEW_3D' and source.area != context.area):
        return
    view = source.area.spaces.active
    registered = False
    active = getattr(view, 'axismeld_quad_reference_active', None)
    from . import quad_reference_ui
    with menubar_runtime._override(source):
        count = getattr(view, 'axismeld_quad_reference_count', None)
        registered = bool(count and count())
        token = menubar_runtime.source_token(context)
    # The Modeling Toolkit already has a management button outside its settings.
    if context.region.type != 'UI':
        quad_reference_ui.draw_button(layout, context, token)
    if registered:
        with menubar_runtime._override(source):
            records = view.axismeld_quad_references(validate=False)
        if any(entry.status != 'OK' for entry in quad_reference_ui.entries(records)):
            layout.label(text=iface('Live surface unavailable'), translate=False, icon='ERROR')
    elif active is not None:
        with menubar_runtime._override(source):
            registered = active()
            obj = view.axismeld_quad_reference(validate=False) if registered else None
        if registered:
            text = iface('Live Surface') + ' · ' + obj.name if obj else iface('Live surface unavailable')
            layout.label(text=text, icon='MESH_DATA' if obj else 'ERROR', translate=False)
        else:
            layout.label(text=iface('Draw on World Grid'), translate=False, icon='GRID')
    if registered:
        layout.prop(props, 'surface_offset')
        layout.prop(props, 'snap_to_backfaces')
    overlay = view.overlay
    row = layout.row(align=True)
    row.use_property_split = False
    row.active = overlay.show_overlays
    row.prop(overlay, 'show_retopology', text=iface('Retopology'), toggle=True, translate=False)
    if overlay.show_retopology:
        row.prop(overlay, 'retopology_offset', text=iface('Display Offset'), translate=False)
    for field in ('wire', 'mesh'):
        row = layout.row(align=True)
        row.active = overlay.show_overlays
        row.use_property_split = False
        row.prop(props, field + '_override', toggle=True)
        sample = row.row(align=True)
        sample.ui_units_x = 2.75
        sample.enabled = getattr(props, field + '_override')
        sample.prop(props, field + '_color', text='')
    if props.mesh_override:
        layout.prop(props, 'mesh_alpha', slider=True)


def draw_settings(context, layout, tool):
    props = tool.operator_properties('mesh.axismeld_quad_draw')
    compact = context.region.type in {'TOOL_HEADER', 'HEADER'}
    if not compact:
        layout.use_property_split = True
        layout.use_property_decorate = False
        _reference_settings(context, layout, props)
        layout.label(text=iface('Click to drop dots. Shift-click to fill.'), translate=False, icon='MESH_GRID')
    controls = layout.row(align=True)
    controls.prop(props, 'auto_weld', toggle=True)
    if not compact:
        radius = controls.row(align=True)
        radius.enabled = props.auto_weld and not context.tool_settings.use_proportional_edit
        radius.prop(props, 'weld_tolerance', text='')
        if context.tool_settings.use_proportional_edit:
            layout.label(text='Soft selection disables auto-weld', icon='INFO')
    layout.prop(props, 'extend_mode', text=iface('Extend'), translate=False)
    layout.prop(props, 'relax_mode', text=iface('Relax'), translate=False)
    if not compact:
        layout.prop(props, 'relax_radius')
        layout.prop(props, 'relax_strength', slider=True)
        layout.prop(props, 'strip_width')
        layout.label(text=iface('Off mesh, Tab + middle-drag sets strip width.'), translate=False)
        layout.prop(props, 'fill_radius')
        layout.label(text=iface('Shift-drag to relax. Tab-drag to extend.'), translate=False)
        layout.label(text=iface('Ctrl-click to insert a loop. Add Shift to delete.'), translate=False)
        row = layout.row(align=True)
        row.operator_context = 'INVOKE_REGION_WIN'
        row.operator('mesh.axismeld_quad_clear_dots', icon='X')
        native = row.operator('wm.tool_set_by_id', text=iface('Poly Build'), translate=False, icon='MESH_PLANE')
        native.name = 'builtin.poly_build'
        native.space_type = 'VIEW_3D'
