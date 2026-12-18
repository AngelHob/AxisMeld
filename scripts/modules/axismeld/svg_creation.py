# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Create menu and empty-context SVG imports use Blender's registered file selectors."""

CURVES = 'Import SVG as Curves…'
PENCIL = 'Import SVG as Grease Pencil…'
GENERIC = 'Import SVG…'
_UNAVAILABLE = 'No SVG curve or Grease Pencil importer is registered'
_ERRORS = (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)


def _importer():
    import bpy

    # bpy.ops creates lazy wrappers even for missing operators. Probe the RNA
    # definition before choosing a route. Never fall back after invoking one.
    try:
        op = bpy.ops.import_curve.svg
        op.get_rna_type()
        return op, CURVES
    except _ERRORS:
        pass
    if getattr(bpy.app.build_options, 'io_gpencil', False):
        try:
            op = bpy.ops.wm.grease_pencil_import_svg
            op.get_rna_type()
            return op, PENCIL
        except _ERRORS:
            pass
    return None, GENERIC


def label(context):
    return _importer()[1]


def _resolve(context):
    if (context.mode != 'OBJECT' or not context.window or
            getattr(context.area, 'type', '') != 'VIEW_3D' or
            getattr(context.region, 'type', '') != 'WINDOW' or not context.region_data):
        return None, 'Use Object Mode in a 3D Viewport'
    view = context.space_data
    if view.local_view or view.use_local_collections:
        return None, 'Leave Local View and Local Collections to import SVG'
    scene = context.scene
    if not scene or not scene.is_editable or scene.library or scene.override_library:
        return None, 'Use an editable local scene'

    op, kind = _importer()
    if op is None:
        return None, _UNAVAILABLE
    if kind == CURVES:
        if not view.show_object_viewport_curve:
            return None, 'Show curves in this viewport before importing SVG'
    else:
        if not view.show_object_viewport_grease_pencil:
            return None, 'Show Grease Pencil in this viewport before importing SVG'
        collection = context.collection
        if (not collection or not collection.is_editable or collection.library or
                collection.override_library or collection.hide_viewport):
            return None, 'Choose a visible editable collection'
    if not op.poll('INVOKE_DEFAULT'):
        return None, 'Native operation is unavailable'
    return op, ''


def available(context):
    try:
        op, reason = _resolve(context)
        return op is not None, reason
    except _ERRORS:
        return False, 'Native operation is unavailable'


def run(context):
    op, reason = _resolve(context)
    if op is None:
        raise ValueError(reason)
    return op('INVOKE_DEFAULT', True)
