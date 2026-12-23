# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Shared CAD shelf and viewport actions. Importing this catalog never imports Blender."""

from . import cad_catalog, cad_edit_guard
from .cad_catalog import ITEMS, PARAMETERS

# Menus expose the full catalog. New shelves keep their deliberately shorter defaults.
def _page(name):
    result = []
    for _, _, keys in cad_catalog.SECTIONS[name]:
        if result:
            result.append('|')
        result.extend(keys)
    return tuple(result)


CURVES = _page('curves')
SURFACES = _page('surfaces')
DEFAULT_CURVES = cad_catalog.DEFAULT_CURVES
DEFAULT_SURFACES = cad_catalog.DEFAULT_SURFACES

_CURVE_SELECTION = {'cad_join_curves', 'cad_unjoin_curves', 'cad_rebuild_curve',
                    'cad_smooth_curve', 'cad_extend_curve', 'cad_offset_curve', 'cad_split_curves'}
_SURFACE_SELECTION = {'cad_join', 'cad_thicken', 'cad_rebuild_surface', 'cad_untrim',
                      'cad_unjoin', 'cad_offset', 'cad_smooth_surface', 'cad_intersect',
                      'cad_boolean_union', 'cad_boolean_difference', 'cad_boolean_intersection'}
_SURFACE_PAIR = {'cad_join', 'cad_intersect', 'cad_boolean_union', 'cad_boolean_difference',
                 'cad_boolean_intersection'}
_IN_PLACE = set(DEFAULT_CURVES) - {'cad_join_curves', 'cad_unjoin_curves', '|'}
_IN_PLACE.update({'cad_draw_ep', 'cad_split_curves'})


def _selection(context, cache):
    # A caller can share one short-lived cache for the current shelf drawing only.
    token = ('cad_selection', context.view_layer.as_pointer(), context.mode)
    if cache is not None and token in cache:
        return cache[token]
    curves = surfaces = 0
    for obj in context.selected_objects:
        if obj.type == 'CURVE':
            curves += len(obj.data.splines)
        elif obj.type == 'MESH' and 'nproto_brep' in obj:
            surfaces += 1
        if surfaces >= 2 and curves >= 2:
            break
    if cache is not None:
        cache[token] = curves, surfaces
    return curves, surfaces


def _hint(context, english, chinese):
    view = getattr(getattr(context, 'preferences', None), 'view', None)
    if getattr(view, 'use_translate_interface', False) and view.language.startswith('zh'):
        return chinese
    return english


def reason(context, key, cache=None):
    if key not in ITEMS:
        return _hint(context, 'Unknown CAD command', '未知 CAD 命令')
    if getattr(getattr(context, 'area', None), 'type', None) != 'VIEW_3D':
        return _hint(context, 'A 3D viewport is required', '需要三维视口')
    if context.mode not in {'OBJECT', 'EDIT_MESH', 'EDIT_CURVE', 'EDIT_SURFACE'}:
        return _hint(context, 'Use Object Mode or edit a mesh, curve or surface', '请进入物体模式，或编辑网格、曲线、曲面')
    obj = context.active_object
    if obj and 'nproto_cage_of' in obj:
        return _hint(context, 'Finish or cancel the active CAD control point edit first', '请先完成或取消 CAD 控制点编辑')
    guard = cad_edit_guard.reason(context, key, cache)
    if guard:
        return guard
    if key == 'cad_from_blender_surface':
        if not any(o.type == 'SURFACE' and any(sp.point_count_v > 1 and sp.use_endpoint_u and sp.use_endpoint_v
                                               for sp in o.data.splines) for o in context.selected_objects):
            return _hint(context, 'Select a Blender surface with Endpoint U and V enabled',
                         '请选择同时开启 U、V 端点的 Blender 曲面')
    if key in {'cad_edit_cvs', 'cad_iso_curve'} and (
            not obj or obj.type != 'MESH' or 'nproto_brep' not in obj):
        return _hint(context, 'Select an editable NURBS surface', '请选择可编辑的 NURBS 曲面')
    if key in _CURVE_SELECTION:
        if context.mode == 'EDIT_CURVE' and key in {'cad_rebuild_curve', 'cad_smooth_curve', 'cad_extend_curve',
                                                    'cad_split_curves'}:
            # These tools work on the current edit buffer, including when all CVs are deselected.
            if any(o.type == 'CURVE' and o.data.splines for o in context.objects_in_mode):
                return ''
        pair = key in {'cad_join_curves', 'cad_split_curves'}
        if _selection(context, cache)[0] < (2 if pair else 1):
            if pair:
                return _hint(context, 'Select at least two curve splines', '请至少选择两条样条曲线')
            return _hint(context, 'Select a curve', '请选择曲线')
    elif key in _SURFACE_SELECTION:
        _, surfaces = _selection(context, cache)
        if surfaces < (2 if key in _SURFACE_PAIR else 1):
            if key in _SURFACE_PAIR:
                return _hint(context, 'Select at least two NURBS surfaces', '请至少选择两个 NURBS 曲面')
            return _hint(context, 'Select a NURBS surface', '请选择 NURBS 曲面')
    return ''


def allowed(context, key, cache=None):
    return not reason(context, key, cache)


def join_needs_confirmation(context, key):
    # Without construction history, both joins remove source objects on success.
    settings = getattr(context.scene, 'nproto_settings', None)
    return key in {'cad_join_curves', 'cad_join'} and not (settings and settings.construction_history)


def invoke(context, key, report=None, *, confirmed_join=False):
    """Call only a declared operator in the already resolved source WINDOW."""
    import bpy
    from . import cad_runtime
    from bl_ui import space_axismeld_cad as cad

    def cancel(message):
        if report:
            report({'WARNING'}, message)
        return {'CANCELLED'}

    problem = reason(context, key)
    if problem:
        return cancel(problem)
    if getattr(context.region, 'type', None) != 'WINDOW' or not cad._key(context):
        return cancel('The CAD viewport is no longer available')
    if not cad_runtime.ensure():
        return cancel(cad_runtime.error())
    if not confirmed_join and join_needs_confirmation(context, key):
        if bpy.app.background:
            return cancel(_hint(context, 'Confirm the join in a 3D viewport', '请在三维视口确认连接操作'))
        result = bpy.ops.curve.axismeld_cad_confirm_join('INVOKE_REGION_WIN', key=key)
        # The inner operator owns the confirmation and its modal handler.
        return {'CANCELLED'} if 'CANCELLED' in result else {'FINISHED'}
    name = ITEMS[key][3].split('.')[1]
    operator = getattr(bpy.ops.nproto, name)
    if not hasattr(bpy.types, operator.idname()):
        return cancel('Unavailable CAD command: ' + name)
    try:
        # Merely entering CAD never flushes an edit. An actual construction tool needs
        # Blender objects, not the currently active mesh BMesh or spline edit buffer.
        if context.mode != 'OBJECT' and not (context.mode == 'EDIT_CURVE' and key in _IN_PLACE):
            if not bpy.ops.object.mode_set.poll() or 'FINISHED' not in bpy.ops.object.mode_set(mode='OBJECT'):
                return cancel('Finish the current edit before using this CAD tool')
        if not operator.poll():
            return cancel('Check the selection for ' + ITEMS[key][0])
        # The forwarding operators are INTERNAL. Without explicit undo, Python
        # suppresses the child's undo step for synchronous tools (e.g. Loft).
        result = operator('INVOKE_REGION_WIN', True, **PARAMETERS.get(key, {}))
        if result & {'RUNNING_MODAL', 'FINISHED', 'INTERFACE'}:
            cad.activate(context)
            return {'FINISHED'}
        return result
    except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
        return cancel(str(exc))
