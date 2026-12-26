# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed Object tool menu and read-only full view-layer selection eligibility."""
from types import MappingProxyType
from .context_face_mapping import OBJECT_BORDER, OBJECT_ROWS
from .polygon_display_keys import POLYGON_ROWS, POLYGON_HINT, RESET_HINT, RESET

from .modeling_tool_entries import (
    APPEND_HINT, BY_OBJECT, ENTRIES, LAYOUT_HINT, QUAD_HINT, maya_tools_visible, quad_target,
)

OBJECT_ROOT = 'context.modeling_object'
OBJECT_MENU = 'context.modeling_object_menu'
OBJECT_TOOLS = MappingProxyType({
    'tool.object_mesh_poly_build': ENTRIES['tool.mesh_poly_build'].tool,
    'tool.object_mesh_append': ENTRIES['tool.mesh_append'].tool,
    'tool.object_mesh_loopcut': 'builtin.loop_cut',
    'tool.object_mesh_knife': 'builtin.knife',
    'tool.object_mesh_offset_loop': 'builtin.offset_edge_loop_cut',
})
OBJECT_ACTIONS = MappingProxyType({
    'object.modeling_smooth': 'SUBSURF',
    'object.modeling_mirror': 'MIRROR',
    'object.modeling_reduce': 'DECIMATE',
    'object.modeling_remesh': 'REMESH',
})
OBJECT_SHADING = MappingProxyType({
    'object.modeling_harden_edges': 'HARD',
    'object.modeling_soften_edges': 'SOFT',
    'object.modeling_edge_angle': 'ANGLE',
})
EDGE_DISPLAY = 'object.modeling_edge_display'
OBJECT_SURFACE_ACTIONS = frozenset((*OBJECT_SHADING, EDGE_DISPLAY, 'object.modeling_edge_angle_options',
                                    'object.modeling_fill_holes', 'object.modeling_extrude',
                                    'object.modeling_triangulate', 'object.modeling_quadrangulate',
                                    'object.modeling_quadrangulate_options'))
OBJECT_ACTION_COMMANDS = frozenset((*OBJECT_SURFACE_ACTIONS, *OBJECT_ACTIONS,
                                    *(command + '_options' for command in OBJECT_ACTIONS)))
OBJECT_BOUND_COMMANDS = frozenset((*OBJECT_TOOLS, *OBJECT_ACTION_COMMANDS))
PROJECTION_COMMANDS = frozenset(('curve.project_mesh', 'curve.project_mesh.options',
                                 'mesh.split_projected_copy', 'mesh.split_projected_copy.options'))
OBJECT_MENU_COMMANDS = MappingProxyType({
    **{key: value for key, value in OBJECT_ROWS.items() if not key.endswith('.options')},
    OBJECT_MENU + '.polygon_display.texture_border_edges': OBJECT_BORDER,
    OBJECT_MENU + '.connect': 'tool.mesh_connect',
    OBJECT_MENU + '.crease': 'tool.mesh_crease',
    OBJECT_MENU + '.project_curve': 'curve.project_mesh',
    OBJECT_MENU + '.split_projected': 'mesh.split_projected_copy',
    OBJECT_MENU + '.subdiv_proxy': 'mesh.smooth_proxy',
    OBJECT_MENU + '.unsmooth': 'mesh.object_unsmooth',
    OBJECT_MENU + '.offset_loop': 'tool.object_mesh_offset_loop',
    **{OBJECT_MENU + '.' + suffix: 'object.modeling_' + suffix for suffix in ('smooth', 'mirror', 'reduce', 'remesh')},
    OBJECT_MENU + '.retopologize': 'mesh.retopologize_copy',
    OBJECT_MENU + '.triangulate': 'object.modeling_triangulate',
    OBJECT_MENU + '.quadrangulate': 'object.modeling_quadrangulate',
    OBJECT_MENU + '.cleanup': 'mesh.cleanup_selection.options',
    OBJECT_MENU + '.transfer_order': 'mesh.transfer_vertex_order',
    OBJECT_MENU + '.separate': 'mesh.separate_shells',
    OBJECT_MENU + '.combine': 'mesh.combine_objects',
    OBJECT_MENU + '.quad_draw': 'tool.object_mesh_poly_build',
    **{OBJECT_MENU + '.booleans.' + suffix: 'mesh.boolean_' + suffix
       for suffix in ('union', 'difference', 'difference_reverse', 'intersection',
                      'slice', 'hole_punch', 'cut_out', 'split_edges')},
    OBJECT_MENU + '.polygon_display.backface_culling': 'display.backface_culling',
    **{OBJECT_MENU + '.polygon_display.' + name: key for name, key in POLYGON_ROWS.items()},
})
OBJECT_OPTION_COMMANDS = MappingProxyType({
    **{key: value for key, value in OBJECT_ROWS.items() if key.endswith('.options')},
    OBJECT_MENU + '.crease.options': 'tool.mesh_crease.options',
    OBJECT_MENU + '.connect.options': 'tool.mesh_connect.options',
    OBJECT_MENU + '.subdiv_proxy.options': 'mesh.smooth_proxy.options',
    OBJECT_MENU + '.combine.options': 'mesh.combine_objects.options',
    **{OBJECT_MENU + '.booleans.' + suffix + '.options': 'mesh.boolean_' + suffix + '.options'
       for suffix in ('union', 'difference', 'difference_reverse', 'intersection',
                      'slice', 'hole_punch', 'cut_out', 'split_edges')},
    OBJECT_MENU + '.unsmooth.options': 'mesh.object_unsmooth.options',
    OBJECT_MENU + '.project_curve.options': 'curve.project_mesh.options',
    OBJECT_MENU + '.split_projected.options': 'mesh.split_projected_copy.options',
    OBJECT_MENU + '.quadrangulate.options': 'object.modeling_quadrangulate_options',
    OBJECT_MENU + '.offset_loop.options': 'tool.mesh_offset_loop.options',
    OBJECT_MENU + '.quad_draw.options': 'tool.mesh_poly_build.options',
    OBJECT_MENU + '.retopologize.options': 'mesh.retopologize_copy.options',
    **{OBJECT_MENU + '.' + suffix + '.options': 'object.modeling_' + suffix + '_options'
       for suffix in ('smooth', 'mirror', 'reduce', 'remesh')},
})


def projection_targets(context):
    if context.mode != 'OBJECT':
        return False
    selected = tuple(context.selected_objects)
    return (2 <= len(selected) <= 9 and context.active_object in selected and
            all(obj.type in {'CURVE', 'MESH'} for obj in selected) and
            sum(obj.type == 'MESH' for obj in selected) == 1)


def snapshot_targets(context, cache):
    # A menu snapshot is synchronous. Do not reuse the result at dispatch time.
    if cache is None:
        return object_modeling_targets(context)
    key = ('object_modeling_targets',)
    if key not in cache:
        cache[key] = object_modeling_targets(context)
    return cache[key]


def object_modeling_targets(context, target_uid=''):
    """Empty UID means existing selection; explicit UID requires completely empty selection."""
    if not (context.area and context.area.type == 'VIEW_3D' and context.region and
            context.region.type == 'WINDOW' and context.mode == 'OBJECT' and
            context.scene and context.scene.is_editable):
        return ()
    objects = tuple(context.view_layer.objects)
    selectable = set(context.selectable_objects)
    selected = tuple(obj for obj in objects if obj.select_get(view_layer=context.view_layer))
    if target_uid:
        if (not isinstance(target_uid, str) or not target_uid.isascii() or not target_uid.isdecimal() or
                not 0 < int(target_uid) <= 0xffffffff or selected):
            return ()
        targets = tuple(obj for obj in objects if obj.session_uid == int(target_uid))
        if len(targets) != 1:
            return ()
    else:
        if not selected or context.active_object not in selected:
            return ()
        targets = selected
    for obj in targets:
        if not (obj.type == 'MESH' and obj.mode == 'OBJECT' and obj.is_editable and
                obj.data and obj.data.is_editable and not obj.override_library and
                not obj.data.override_library and not obj.hide_select and obj in selectable and
                obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
            return ()
    return targets


def quad_reference(context, *, validate=False):
    view = context.space_data
    read = getattr(view, 'axismeld_quad_reference', None)
    if read is not None:
        if not view.axismeld_quad_reference_active():
            return None
        if validate:
            context.evaluated_depsgraph_get()
        return read(validate=validate)
    read = getattr(view, 'axismeld_live_reference', None)
    return read() if read is not None else None


def quad_edit_reason(context, editing, *, validate=False):
    if not maya_tools_visible(context):
        return LAYOUT_HINT
    reference = quad_reference(context, validate=validate)
    if reference is None:
        active = getattr(context.space_data, 'axismeld_quad_reference_active', None)
        if active is not None and active():
            return 'Restore or clear the unavailable Quad Draw reference first'
    elif any(ob == reference or ob.data == reference.data for ob in editing):
        return 'The Live surface cannot be the Quad Draw target'
    return ''


def quad_entry(context, targets, target_uid='', *, validate=False):
    """Return (source for a fresh mesh or None, refusal reason or empty string)."""
    if not maya_tools_visible(context):
        return None, LAYOUT_HINT
    reference = quad_reference(context, validate=validate)
    if reference is None:
        active = getattr(context.space_data, 'axismeld_quad_reference_active', None)
        if active is not None and active():
            return None, 'Restore or clear the unavailable Quad Draw reference first'
    elif reference in targets or reference in context.selected_objects:
        from . import empty_poly_build
        if target_uid or tuple(context.selected_objects) != (reference,):
            return None, 'Select only the Live surface for a new mesh, or one separate target mesh'
        if not empty_poly_build.allowed(context, reference=reference):
            return None, 'Quad Draw on a Live surface requires a visible writable collection and no other selection'
        return reference, ''
    return None, '' if quad_target(targets) else QUAD_HINT


def tool_available(command, targets, *, context=None):
    if command == 'tool.object_mesh_poly_build':
        if context is not None:
            _, reason = quad_entry(context, targets)
            return not reason, reason
        if not quad_target(targets):
            return False, QUAD_HINT
    return (True, '') if targets else (False, 'Requires selected editable Mesh Objects')


def object_modeling_menu(node):
    entries = (
        ('weld', 'N', 'Target Weld Tool', 'tool.mesh_target_weld',
         'Drag a vertex or boundary edge to another in the same mesh, keeping the target'),
        ('fill', 'NE', 'Fill Holes', 'object.modeling_fill_holes', 'Fill simple boundary holes on one editable mesh'),
        ('append', 'E', 'Append to Polygon Tool', 'tool.object_mesh_append', APPEND_HINT),
        ('normals', 'SE', 'Soften/Harden Edges', '', ''),
        ('extrude', 'S', 'Extrude', 'object.modeling_extrude', 'Extrude a single open patch along its average normal or a local axis'),
        ('loopcut', 'SW', 'Insert Edge Loop Tool', 'tool.object_mesh_loopcut', 'Blender persistent Loop Cut tool'),
        ('knife', 'W', 'Multi-Cut', 'tool.object_mesh_knife', 'Blender persistent Knife tool; Maya Multi-Cut behavior differs'),
    )
    children = []
    for suffix, direction, label, command, reason in entries:
        identifier = OBJECT_ROOT + '.' + suffix
        if suffix == 'normals':
            normals = []
            for action, child_direction, caption, key in (
                    ('display', 'S', 'Toggle Soft Edge Display', EDGE_DISPLAY),
                    ('harden', 'SE', 'Harden Edge', 'object.modeling_harden_edges'),
                    ('angle', 'E', 'Soften/Harden Edges', 'object.modeling_edge_angle'),
                    ('soften', 'NE', 'Soften Edge', 'object.modeling_soften_edges')):
                option = (node(identifier + '.angle.options', 'command', 'Options',
                               command=key + '_options', reason='Set the edge angle before applying'),) if action == 'angle' else ()
                normals.append(node(identifier + '.' + action, 'command', caption, command=key,
                                    direction=child_direction,
                                    children=option, reason=('Toggle guides on this mesh in the current view'
                                                             if action == 'display' else
                                                             'Replace edge sharpness on the entire mesh')))
            children.append(node(identifier, 'menu', label, direction=direction,
                                 presentation='radial', children=normals))
            continue
        options = ()
        if command in BY_OBJECT:
            options = (node(identifier + '.options', 'command', 'Options', command=BY_OBJECT[command],
                            reason='Activate the modeling tool and show its settings in the right sidebar'),)
        children.append(node(identifier, 'command' if command else 'disabled', label,
                             command=command, direction=direction, enabled=bool(command),
                             reason=reason, children=options))
    return node(OBJECT_ROOT, 'menu', 'Object Modeling', presentation='radial', children=children)


def object_modeling_companion(node):
    """Maya Object menu's 22 nonseparator rows, with independent option cells."""
    def row(suffix, label, *, options=False, reason=''):
        identifier = OBJECT_MENU + '.' + suffix
        command = OBJECT_MENU_COMMANDS.get(identifier, '')
        if identifier in OBJECT_ROWS:
            reason = 'Project the whole mesh onto the active UV map'
        elif command == OBJECT_BORDER:
            reason = 'Toggle UV borders of selected meshes'
        elif command in POLYGON_ROWS.values():
            reason = RESET_HINT if command == RESET else POLYGON_HINT
        reason = reason or ('M2d-P02.' + suffix + ': Object adaptation not implemented')
        children = ()
        if options:
            option_id = identifier + '.options'
            option_command = OBJECT_OPTION_COMMANDS.get(option_id, '')
            children = (node(option_id, 'command' if option_command else 'disabled', 'Options',
                             command=option_command, enabled=bool(option_command),
                             reason=('Change projection settings without applying' if option_id in OBJECT_ROWS else
                                     'Activate the modeling tool and show its settings in the right sidebar'
                                     if option_command in BY_OBJECT.values() else
                                     'Configure the active Mesh operation; confirmation creates one undo step' if option_command else
                                     'M2d-P02.' + suffix + '.Options: Dedicated parameters not implemented')),)
        return node(identifier, 'command' if command else 'disabled', label, command=command,
                    enabled=bool(command), reason=reason, children=children)

    def sep(suffix):
        return node(OBJECT_MENU + '.separator_' + suffix, 'separator', '', enabled=False)

    def directory(suffix, label, children):
        return node(OBJECT_MENU + '.' + suffix, 'menu', label, children=children, presentation='list')

    mapping = directory('mapping', 'Mapping', (
        *(row('mapping.planar_' + axis, 'Planar Map ' + axis.upper()) for axis in 'xyz'),
        row('mapping.planar', 'Planar Map', options=True), sep('mapping_planar'),
        row('mapping.cylindrical', 'Cylindrical Map', options=True),
        row('mapping.spherical', 'Spherical Map', options=True), sep('mapping_spherical'),
        row('mapping.automatic', 'Automatic Map', options=True),
        row('mapping.camera', 'Camera-Based Map', options=True),
        row('mapping.normal', 'Normal-Based Map', options=True),
    ))
    wire_hints = {
        'slice': 'Separate the active surface along its intersection with another closed shell on a new wire copy.',
        'hole_punch': 'Keep only the active surface outside a convex cutter on a new wire copy, without caps.',
        'cut_out': 'Keep only the active surface inside a convex cutter on a new wire copy, without caps.',
        'split_edges': 'Use two closed meshes. Add intersection edges on a separate wire copy of the active mesh.',
    }
    booleans = directory('booleans', 'Booleans', tuple(
        row('booleans.' + suffix, label, options=True,
            reason=wire_hints.get(suffix, 'Exact Boolean modifier; requires exactly two selected Meshes; originals remain'))
        for suffix, label in (('union', 'Union'), ('difference', 'Difference (A - B)'),
                              ('difference_reverse', 'Difference B - A'), ('intersection', 'Intersection'),
                              ('slice', 'Slice'), ('hole_punch', 'Hole Punch'),
                              ('cut_out', 'Cut Out'), ('split_edges', 'Split Edges'))))
    display = directory('polygon_display', 'Polygon Display', (
        row('polygon_display.backface_culling', 'Backface Culling', reason='Current viewport shading; not Maya per-object polygon display'),
        sep('display_culling'), row('polygon_display.border_edges', 'Border Edges'),
        row('polygon_display.texture_border_edges', 'Texture Border Edges'), sep('display_borders'),
        row('polygon_display.face_normals', 'Face Normals'), row('polygon_display.vertex_normals', 'Vertex Normals'),
        sep('display_normals'), row('polygon_display.face_centers', 'Face Centers'),
        row('polygon_display.hidden_triangles', 'Hidden Triangles'), row('polygon_display.vertices', 'Vertices'),
        sep('display_vertices'), row('polygon_display.reset', 'Reset Polygon Display'),
    ))
    return node(
        OBJECT_MENU, 'menu', 'Object Modeling', presentation='list', children=(
            row('offset_loop', 'Offset Edge Loop Tool', options=True, reason='Blender persistent Offset Edge Loop Cut tool'),
            row('smooth', 'Smooth', options=True, reason='Add Subdivision Surface modifier to active Mesh; other selected objects are unchanged'),
            row('unsmooth', 'Unsmooth...', options=True, reason='Lower viewport subdivision or create an inverse subdivision copy'),
            row('subdiv_proxy', 'Create Independent Smooth Wire Preview', options=True,
                reason='Use one static mesh without modifiers or children. The linked wire preview does not render.'),
            row('crease', 'Crease Tool', options=True,
                reason='Activate without changing weights. Select vertices or edges and drag with MMB.'), sep('crease'),
            row('project_curve', 'Curve Shrinkwrap Projection', options=True, reason='Project a curve copy along a local axis'),
            row('split_projected', 'Split Mesh with Projected Curve on Copy...', options=True,
                reason='Use selected curves to cut a wire mesh copy from this view'), sep('projected'),
            row('mirror', 'Mirror', options=True, reason='Add Mirror modifier to active Mesh; default X bisect and merge'), mapping, sep('mapping'),
            row('triangulate', 'Triangulate', reason='Triangulate all faces of one visible local mesh'),
            row('quadrangulate', 'Quadrangulate', options=True,
                reason='Join compatible triangles without crossing seams, sharp edges or materials'),
            row('reduce', 'Reduce', options=True, reason='Add Decimate modifier to active Mesh; default ratio 50 percent'),
            row('remesh', 'Remesh', options=True, reason='Add Voxel Remesh modifier to active Mesh; original mesh remains'),
            row('retopologize', 'Retopologize as Wire Copy', options=True,
                reason='Run QuadriFlow on an independent geometry copy and keep the original object.'),
            sep('retopologize'), row('transfer_order', 'Transfer Vertex Order to Copy',
                                     reason='Use the active mesh as the numbering reference'),
            sep('transfer'),
            row('separate', 'Separate', reason='Separate one local mesh by loose polygon shells'),
            row('combine', 'Combine', options=True, reason='Join selected editable Meshes into the active Mesh'), booleans,
            sep('booleans'), row('cleanup', 'Cleanup...', reason='Select problem components without deleting geometry'),
            row('connect', 'Connect Tool', options=True,
                reason='Select two vertices or a quad strip, then use Connect in Tool Settings'),
            row('quad_draw', 'Quad Draw Tool', options=True, reason=QUAD_HINT),
            sep('quad_draw'), display,
        ))
