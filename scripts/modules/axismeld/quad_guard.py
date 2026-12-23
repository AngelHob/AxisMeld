# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Event-local Quad Draw references and value-only stroke identity."""

from math import isfinite

import bmesh
import bpy

from . import context_view
from .commands import PRESET_NAME
from .modeling_tool_entries import quad_target
from .quad_picking import Picker
from .quad_surface import QuadSurface

TOOL = 'builtin.axismeld_quad_draw'
KEYMAP = '3D View Tool: Edit Mesh, Quad Draw'
ERRORS = (AttributeError, ArithmeticError, IndexError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)


def tool(context):
    from bl_ui.space_axismeld_layout import is_maya_panel
    try:
        window = context.window
        if (context.mode != 'EDIT_MESH' or not window or context.area.type != 'VIEW_3D' or
                context.region.type != 'WINDOW' or context.area.spaces.active != context.space_data or
                not context.region_data or not is_maya_panel(context) or window.screen != context.screen or
                window.workspace != context.workspace or window.scene != context.scene or
                window.view_layer != context.view_layer or context.window_manager.is_interface_locked or
                context.window_manager.keyconfigs.active.name != PRESET_NAME):
            return None
        current = context.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
        return current if current and current.idname == TOOL else None
    except ERRORS:
        return None


def tab_free(context):
    """A custom Tab binding must take precedence over the temporary extend gesture."""
    from .keymap import _map_modes
    config = context.window_manager.keyconfigs.user
    if not config:
        return False
    found = False
    for km in config.keymaps:
        if 'Mesh' not in _map_modes(km) or km.name.startswith('3D View Tool:'):
            continue
        for item in km.keymap_items:
            if not item.active or item.type != 'TAB' or item.key_modifier != 'NONE':
                continue
            if not item.any and 1 in (item.ctrl, item.shift, item.alt, item.oskey, item.hyper):
                continue
            if (item.is_user_modified or item.is_user_defined or item.id <= 0 or item.any or
                    item.idname != 'wm.search_menu' or item.value != 'PRESS' or km.name != '3D View'):
                return False
            found = True
    return found


def edit_object(context):
    obj = context.edit_object
    view = context.space_data
    if (not tool(context) or not obj or obj != context.view_layer.objects.active or
            obj.mode != 'EDIT' or not obj.data.is_editmode or
            not quad_target(tuple(context.objects_in_mode)) or
            context.screen.is_animation_playing or bpy.app.is_job_running('RENDER') or
            not view.show_object_viewport_mesh or context_view.camera_hidden(context, obj) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view)):
        raise ValueError('Quad Draw requires one visible editable local mesh without shape keys')
    if not view.overlay.show_overlays:
        raise ValueError('Enable overlays to see the Quad Draw preview')
    if not context.preferences.edit.undo_steps:
        raise ValueError('Enable undo steps before drawing')
    return obj


def picker_for(context, obj, *, validate=True):
    active = tool(context)
    if not active:
        raise ValueError('Quad Draw is no longer active')
    props = active.operator_properties('mesh.axismeld_quad_draw')
    surface = QuadSurface(context, obj, validate=validate, surface_offset=props.surface_offset,
                          snap_to_backfaces=props.snap_to_backfaces)
    bm = bmesh.from_edit_mesh(obj.data)
    for elements in (bm.verts, bm.edges, bm.faces):
        elements.index_update()
        elements.ensure_lookup_table()
    return Picker(context.region, context.region_data, surface.mw, bm, surface)


def identity(context, obj, picker):
    bm = picker.bm
    return (picker.surface.identity, obj.active_material_index, hash(bm), context.scene.frame_current_final,
            len(bm.verts), len(bm.edges), len(bm.faces))


def fingerprint(bm):
    """Only compare the full mesh at the endpoints, never on hover."""
    # Element addresses alone do not guard against an outside edit in place.
    result = 0
    for v in bm.verts:
        result = hash((result, hash(v), tuple(v.co), v.hide, v.select))
    for e in bm.edges:
        result = hash((result, hash(e), e.verts[0].index, e.verts[1].index, e.hide))
    for f in bm.faces:
        result = hash((result, hash(f), tuple(v.index for v in f.verts), f.hide))
    return result


def relaxing_ok(bm, positions):
    """Reject an entire brush stroke if it collapses or flips a touched face."""
    from mathutils import Vector
    from .quad_geometry import poly_normal
    coords = {}
    for index, xyz in positions.items():
        if not 0 <= index < len(bm.verts) or not all(map(isfinite, xyz)):
            return False
        vert = bm.verts[index]
        if vert.hide or not vert.link_edges:
            return False
        coords[vert] = Vector(xyz)
    for f in {f for v in coords for f in v.link_faces}:
        if f.hide or poly_normal([coords.get(v, v.co) for v in f.verts]).dot(f.normal) <= 1e-8:
            return False
    for e in {e for v in coords for e in v.link_edges}:
        a, b = e.verts
        if e.hide or (coords.get(a, a.co) - coords.get(b, b.co)).length_squared <= 1e-16:
            return False
    return bool(coords)


def refresh(obj, bm, topology=True):
    bm.normal_update()
    if topology:
        bm.select_history.validate()
        bm.select_flush_mode()
    bmesh.update_edit_mesh(obj.data, loop_triangles=True, destructive=topology)
