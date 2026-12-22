# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Shared Channel Box fields and native RNA controls for one modifier input tab."""

from functools import cache


@cache
def _deform_types():
    """Read the static, untranslated RNA headings once. Never retain scene data."""
    import bpy

    deform = False
    identifiers = set()
    for item in bpy.types.Modifier.bl_rna.properties['type'].enum_items_static_ui:
        if not item.identifier:
            if item.name:
                deform = item.name == 'Deform'
        elif deform:
            identifiers.add(item.identifier)
    return frozenset(identifiers)


def deformers(obj):
    # A Key is one input node, regardless of the number of blend targets.
    keys = getattr(obj.data, 'shape_keys', None)
    if keys and len(keys.key_blocks) > 1:
        yield keys
    types = _deform_types()
    yield from (modifier for modifier in obj.modifiers if modifier.type in types)


_SHORT = {
    'SUBSURF': ('levels', 'render_levels'),
    'SOLIDIFY': ('thickness', 'offset'),
    'DISPLACE': ('strength', 'mid_level'),
    'SMOOTH': ('factor', 'iterations'),
    'BOOLEAN': ('operation', 'solver'),
    'WELD': ('merge_threshold',),
    'SCREW': ('angle', 'steps'),
    'TRIANGULATE': ('quad_method', 'min_vertices'),
    'WEIGHTED_NORMAL': ('weight', 'thresh'),
    'CURVE': ('deform_axis',),
}


def fields(modifier):
    """Only scalar controls and single-value menus belong in the compact stack."""
    kind = modifier.type
    names = _SHORT.get(kind, ())
    if kind == 'BEVEL':
        names = ('width_pct' if getattr(modifier, 'offset_type', None) == 'PERCENT' else 'width',
                 'segments')
    elif kind == 'MIRROR':
        names = ('use_clip',)
        if getattr(modifier, 'use_mirror_merge', False):
            names += ('merge_threshold',)
    elif kind == 'ARRAY':
        names = {'FIXED_COUNT': ('count',), 'FIT_LENGTH': ('fit_length',)}.get(
            getattr(modifier, 'fit_type', None), ())
    elif kind == 'DECIMATE':
        names = {'COLLAPSE': ('ratio',), 'UNSUBDIV': ('iterations',), 'DISSOLVE': ('angle_limit',)}.get(
            getattr(modifier, 'decimate_type', None), ())
    elif kind == 'SIMPLE_DEFORM':
        method = getattr(modifier, 'deform_method', None)
        if method in {'TWIST', 'BEND'}:
            names = ('angle',)
        elif method in {'TAPER', 'STRETCH'}:
            names = ('factor',)
    return tuple(name for name in names if hasattr(modifier, name))


def draw(layout, context, obj, modifier, *, pinned=False):
    """Return whether any fields were drawn. The surrounding tab owns stack operations."""
    from .space_axismeld_layout import _t

    if not obj or not modifier or modifier.id_data != obj:
        return False
    kind = modifier.type
    if kind not in _SHORT and kind not in {'BEVEL', 'MIRROR', 'ARRAY', 'DECIMATE', 'SIMPLE_DEFORM'}:
        return False

    col = layout.column(align=True)
    col.use_property_decorate = False
    col.use_property_split = True
    col.enabled = (context.mode == 'OBJECT' and (pinned or context.active_object == obj) and
                   obj.is_editable and not obj.library and not obj.override_library and
                   (pinned or tuple(context.selected_objects) == (obj,)))
    drawn = False

    def get(name):
        return getattr(modifier, name, None)

    def props(*names):
        nonlocal drawn
        for name in names:
            if hasattr(modifier, name):
                col.prop(modifier, name)
                drawn = True

    def axes(name, en, zh, enabled=None):
        nonlocal drawn
        if not hasattr(modifier, name):
            return
        row = col.row(align=True)
        row.use_property_split = False
        row.label(text=_t(context, en, zh), translate=False)
        for i, axis in enumerate('XYZ'):
            cell = row.row(align=True)
            cell.enabled = enabled is None or enabled[i]
            cell.prop(modifier, name, index=i, text=axis, toggle=True, translate=False)
        drawn = True

    def group():
        nonlocal drawn
        if not hasattr(modifier, 'vertex_group') or not hasattr(obj, 'vertex_groups'):
            return
        row = col.row(align=True)
        row.prop_search(modifier, 'vertex_group', obj, 'vertex_groups')
        if hasattr(modifier, 'invert_vertex_group') and get('vertex_group'):
            row.prop(modifier, 'invert_vertex_group', text='', icon='ARROW_LEFTRIGHT', toggle=True)
        drawn = True

    def hint(en, zh):
        if drawn:
            col.label(text=_t(context, en, zh), translate=False, icon='INFO')

    if kind == 'BEVEL':
        props('affect', 'offset_type', *fields(modifier), 'limit_method')
        edges = get('affect') == 'EDGES'
        method = get('limit_method')
        if method == 'ANGLE' and edges:
            props('angle_limit')
        elif method == 'VGROUP':
            group()
        elif method == 'WEIGHT':
            props('edge_weight' if edges else 'vertex_weight')
        if get('profile_type') == 'SUPERELLIPSE':
            props('profile')
        elif get('profile_type') == 'CUSTOM':
            hint('Edit the profile in Modifiers', '在修改器面板编辑自定义截面')
        props('use_clamp_overlap', 'harden_normals')
        if edges:
            props('loop_slide', 'mark_sharp')

    elif kind == 'SUBSURF':
        props('subdivision_type', *fields(modifier), 'show_only_control_edges', 'use_limit_surface')
        if get('use_limit_surface') or get('use_adaptive_subdivision'):
            props('quality')
        props('boundary_smooth', 'use_creases')

    elif kind == 'MIRROR':
        axes('use_axis', 'Axis', '镜像轴')
        axes('use_bisect_axis', 'Bisect', '切分')
        bisect = get('use_bisect_axis')
        if bisect is not None and any(bisect):
            axes('use_bisect_flip_axis', 'Flip', '翻转', bisect)
            props('bisect_threshold')
        props('mirror_object', 'use_clip', 'use_mirror_merge')
        if get('use_mirror_merge'):
            props('merge_threshold')

    elif kind == 'ARRAY':
        props('fit_type', *fields(modifier))
        if get('fit_type') == 'FIT_CURVE':
            props('curve')
        for toggle, value in (('use_relative_offset', 'relative_offset_displace'),
                              ('use_constant_offset', 'constant_offset_displace'),
                              ('use_object_offset', 'offset_object')):
            props(toggle)
            if get(toggle):
                props(value)
        props('use_merge_vertices')
        if get('use_merge_vertices'):
            props('merge_threshold', 'use_merge_vertices_cap')

    elif kind == 'SOLIDIFY':
        complex_mode = get('solidify_mode') == 'NON_MANIFOLD'
        props('solidify_mode')
        if complex_mode:
            props('nonmanifold_thickness_mode', 'nonmanifold_boundary_mode')
        props(*fields(modifier), 'nonmanifold_merge_threshold' if complex_mode else 'use_even_offset')
        props('use_rim')
        if get('use_rim'):
            props('use_rim_only')
        props('use_flip_normals')
        group()
        if get('vertex_group'):
            props('thickness_vertex_group')
            if complex_mode:
                props('use_flat_faces')

    elif kind == 'BOOLEAN':
        props('operation', 'operand_type')
        operand = get('operand_type')
        if operand == 'COLLECTION':
            props('collection')
        elif operand == 'OBJECT':
            props('object')
        props('solver')
        solver = get('solver')
        if solver in {'EXACT', 'MANIFOLD'}:
            props('material_mode')
        if solver == 'EXACT':
            if operand == 'OBJECT':
                props('use_self')
            props('use_hole_tolerant')
        elif solver == 'FLOAT':
            props('double_threshold')

    elif kind == 'WELD':
        props('mode', 'merge_threshold')
        if get('mode') == 'CONNECTED':
            props('loose_edges')
        group()

    elif kind == 'SCREW':
        props('axis', 'object', 'angle')
        if get('object'):
            props('use_object_screw_offset')
        if not get('object') or not get('use_object_screw_offset'):
            props('screw_offset')
        props('iterations', 'steps', 'render_steps', 'use_merge_vertices')
        if get('use_merge_vertices'):
            props('merge_threshold')
        props('use_smooth_shade', 'use_normal_calculate', 'use_normal_flip')

    elif kind == 'DISPLACE':
        props('texture')
        if get('texture'):
            props('texture_coords')
            if get('texture_coords') == 'OBJECT':
                props('texture_coords_object')
        props('direction')
        if get('direction') in {'X', 'Y', 'Z', 'RGB_TO_XYZ'}:
            props('space')
        props(*fields(modifier))
        group()

    elif kind == 'DECIMATE':
        props('decimate_type', *fields(modifier))
        mode = get('decimate_type')
        if mode == 'COLLAPSE':
            props('use_symmetry')
            if get('use_symmetry'):
                props('symmetry_axis')
            props('use_collapse_triangulate')
            group()
            if get('vertex_group'):
                props('vertex_group_factor')
        elif mode == 'DISSOLVE':
            props('use_dissolve_boundaries', 'delimit')

    elif kind == 'TRIANGULATE':
        props('quad_method', 'ngon_method', 'min_vertices', 'keep_custom_normals')

    elif kind == 'WEIGHTED_NORMAL':
        props('mode', *fields(modifier), 'keep_sharp', 'use_face_influence')
        group()

    elif kind == 'SIMPLE_DEFORM':
        props('deform_method', *fields(modifier), 'origin', 'deform_axis', 'limits')
        if get('deform_method') in {'TWIST', 'TAPER', 'STRETCH'}:
            props(*('lock_' + axis.lower() for axis in 'XYZ' if axis != get('deform_axis')))
        group()

    elif kind == 'CURVE':
        props('object', 'deform_axis')
        if not get('object'):
            hint('Choose a curve object', '请选择曲线物体')
        group()

    elif kind == 'SMOOTH':
        props('use_x', 'use_y', 'use_z', *fields(modifier))
        group()

    return drawn
