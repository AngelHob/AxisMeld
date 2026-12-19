# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed Mesh menu routes into the existing Object modeling dialogs."""

# M3 key -> (label, primary Maya RTC, Object dialog command, scope).
OPTIONS = {
    'mesh.subdivision_modifier.options': (
        'Subdivision Surface Modifier Options', 'SmoothPolygonOptions', 'object.modeling_smooth_options',
        'Choose the same subdivision level for viewport and render on the active mesh. '
        'Adds a modifier without converting the object to a different surface type.'),
    'mesh.reduce_modifier.options': (
        'Decimate Modifier Options', 'ReducePolygonOptions', 'object.modeling_reduce_options',
        'Choose the fraction of triangles to keep on the active mesh. '
        'Collapse requires more than three input faces.'),
    'mesh.mirror_geometry.options': (
        'Mirror Modifier Options', 'MirrorPolygonGeometryOptions', 'object.modeling_mirror_options',
        'Choose a local mirror axis, bisect and merge for the active mesh. Merge also enables clipping.'),
}


def _available(context):
    from .object_modeling_hotbox import object_modeling_targets

    active = context.active_object
    return bool(active and active.type == 'MESH' and active.data.polygons and
                active == context.view_layer.objects.active and object_modeling_targets(context))


def _reduce_available(context):
    # Do not evaluate the modifier stack while drawing menus.
    return _available(context) and len(context.active_object.data.polygons) > 3


COMMAND_POLLS = {
    'mesh.subdivision_modifier.options': _available,
    'mesh.reduce_modifier.options': _reduce_available,
    'mesh.mirror_geometry.options': _available,
}
