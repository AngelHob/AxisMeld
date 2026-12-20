# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Repeat only a native mesh primitive at the Maya viewport pointer."""

from math import isfinite

KEY = 'create.repeat_under_mouse'
HINT = 'Repeat the last native mesh primitive at the pointer on a live mesh or the grid'
_NO_SOURCE = 'The last undoable action must be a supported mesh primitive creation'
_UNAVAILABLE = 'Placement requires visible selectable meshes and an editable visible collection'
_MISS = 'Point at the live mesh or at the grid in the viewport'
# Never dispatch a name or an operator property supplied by arbitrary history.
_PRIMITIVES = {'MESH_OT_primitive_' + shape + '_add': 'primitive_' + shape + '_add'
               for shape in ('cube', 'plane', 'circle', 'cylinder', 'cone', 'grid', 'monkey',
                             'uv_sphere', 'ico_sphere', 'quad_sphere')}
_TORUS = 'MESH_OT_primitive_torus_add'
_PRIMITIVES[_TORUS] = 'primitive_torus_add'
_TORUS_SCALARS = ('mode', 'major_segments', 'minor_segments', 'major_radius', 'minor_radius',
                  'abso_major_rad', 'abso_minor_rad', 'generate_uvs')
_TORUS_MODE = 'Turn off Enter Edit Mode on Add to repeat a torus at the pointer'
_SCALARS = ('size', 'radius', 'radius1', 'radius2', 'depth', 'vertices', 'segments', 'ring_count',
            'x_subdivisions', 'y_subdivisions', 'subdivisions', 'method', 'fill_type', 'end_fill_type',
            'calc_uvs', 'axismeld_placement')
_ERRORS = (ReferenceError, AttributeError, TypeError, ValueError, RuntimeError, OverflowError)


def _command(context):
    import bpy
    from .set_management import writable

    view = context.space_data
    col = context.collection
    if (context.mode != 'OBJECT' or not context.region_data or not context.region or
            context.region.type != 'WINDOW' or not view or view.type != 'VIEW_3D' or
            view.local_view is not None or view.use_local_collections or
            not view.show_object_viewport_mesh or not view.show_object_select_mesh or
            not writable(context.scene) or not col or not writable(col) or
            col.hide_select or col.hide_viewport or
            (col != context.scene.collection and not context.layer_collection.is_visible) or
            context.window_manager.is_interface_locked or context.screen.is_animation_playing or
            bpy.app.is_job_running('RENDER')):
        return None, _UNAVAILABLE

    last = context.active_operator
    props = last.properties if last else None
    identifier = props.bl_rna.identifier if props else ''
    method = _PRIMITIVES.get(identifier)
    if not method or not props.is_property_set('location'):
        return None, _NO_SOURCE
    operator = getattr(bpy.ops.mesh, method)
    if not operator.poll() or operator.get_rna_type().identifier != identifier:
        return None, _NO_SOURCE
    args = {'align': 'WORLD'}
    if identifier == _TORUS:
        # Blender's bundled Python primitive uses AddObjectHelper, with no enter_editmode option.
        from bl_operators.add_mesh_torus import AddTorus
        if type(last) is not AddTorus:
            return None, _NO_SOURCE
        if context.preferences.edit.use_enter_edit_mode:
            return None, _TORUS_MODE
        scalars = _TORUS_SCALARS
        if not all(map(isfinite, props.rotation)):
            return None, _NO_SOURCE
        args['rotation'] = tuple(props.rotation)
    else:
        if last.bl_idname != identifier:
            return None, _NO_SOURCE
        args['enter_editmode'] = False
        scalars = _SCALARS
    for prop in scalars:
        if prop in props.bl_rna.properties:
            value = getattr(props, prop)
            if isinstance(value, float) and not isfinite(value):
                return None, _NO_SOURCE
            args[prop] = value
    for prop in ('rotation', 'scale'):
        if prop in props.bl_rna.properties and props.is_property_set(prop):
            values = tuple(getattr(props, prop))
            if not all(map(isfinite, values)):
                return None, _NO_SOURCE
            args[prop] = values
    return (operator, args), ''


def available(context, key):
    if key == KEY:
        try:
            command, reason = _command(context)
            return command is not None, reason
        except _ERRORS:
            pass
    return False, _NO_SOURCE


def _location(context, event):
    from bpy_extras import view3d_utils as project
    from mathutils import Vector
    from . import context_view

    region, rv, view = context.region, context.region_data, context.space_data
    xy = event.mouse_region_x, event.mouse_region_y
    if not (0 <= xy[0] < region.width and 0 <= xy[1] < region.height) or rv.use_clip_planes:
        return None
    ray = project.region_2d_to_vector_3d(region, rv, xy)
    origin = project.region_2d_to_origin_3d(region, rv, xy)
    live = view.axismeld_live_reference()
    if live:
        if (live.type != 'MESH' or live.mode != 'OBJECT' or live.modifiers or live.animation_data or
                live.data.animation_data or live.data.shape_keys or
                context_view.camera_hidden(context, live) or
                not live.visible_get(view_layer=context.view_layer, viewport=view)):
            return None
        depsgraph = context.evaluated_depsgraph_get()
        evaluated = live.evaluated_get(depsgraph)
        if getattr(view, 'axismeld_mesh_bounds', False):
            # A live target drawn as a box has no visible surface to place on.
            if not evaluated.is_evaluated or view.axismeld_bounds_candidate(evaluated):
                return None
        matrix = evaluated.matrix_world.copy()
        local = matrix.inverted()
        success, hit, _, _ = evaluated.ray_cast(local @ origin, local.to_3x3() @ ray)
        if not success:
            return None
        point = matrix @ hit
    else:
        # The same world plane as the grid. Front, back and side orthographic views
        # show a vertical grid through the origin.
        axis = 2
        if not rv.is_perspective and abs(ray.z) < 1e-5:
            axis = 0 if abs(ray.x) >= abs(ray.y) else 1
        if abs(ray[axis]) <= 1e-6:
            return None
        point = origin - ray * (origin[axis] / ray[axis])
    if not all(map(isfinite, point)) or (rv.is_perspective and ray.dot(point - origin) <= 0):
        return None
    projected = rv.perspective_matrix @ Vector((*point, 1.0))
    if not all(map(isfinite, projected)) or projected.w <= 0 or abs(projected.z) > projected.w:
        return None
    return tuple(point)


def invoke(context, event):
    """Pass copied parameters to the original primitive, which owns its single undo step."""
    from .translations import tip

    try:
        command, reason = _command(context)
        location = _location(context, event) if command else None
    except _ERRORS:
        command, location, reason = None, None, _MISS
    if not command or location is None:
        raise ValueError(tip(reason or _MISS))
    operator, args = command
    return operator('EXEC_DEFAULT', True, location=location, **args)
