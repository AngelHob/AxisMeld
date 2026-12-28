# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed single-domain Edit Mesh menus and a strictly read-only root selector."""
from . import context_face_mapping
from .mesh_parameter_entries import ENTRIES as MESH_PARAMETERS
from .modeling_tool_entries import ENTRIES as TOOL_ENTRIES

_OPTION_BODIES = frozenset({
    *MESH_PARAMETERS, *TOOL_ENTRIES, 'mesh.transform_components', 'mesh.mirror_faces', 'mesh.remesh_faces', 'mesh.extrude_vertex_faces', 'mesh.subdiv_hole_copy',
    'normals.average_custom', 'normals.set_from_faces', 'normals.harden_by_angle', 'normals.reverse',
    'mesh.wedge_face', 'mesh.bevel_region_boundary', 'mesh.bridge_faces',
    'mesh.interactive_crease_vertices', 'mesh.interactive_crease_edges',
    'mesh.connect_path', 'mesh.duplicate_faces', 'mesh.extract_faces', 'mesh.extrude_region',
    'color.set_value', 'normals.rotate',
})


def requires_explicit_selection(command):
    return command.endswith('.options') or command.startswith('mapping.face.') or command in {
        'mesh.wedge_face', 'mesh.subdiv_hole_copy', 'mesh.reorder_vertices', 'mesh.remesh_faces',
        'mesh.arrange_vertices', 'mesh.match_vertex_pairs', 'mesh.transform_components'}


def _option_command(body):
    if body == 'mesh.connect_components':
        body = 'mesh.connect_path'
    elif body == 'mesh.extrude_edges':
        body = 'mesh.extrude_region'
    return body + '.options' if body in _OPTION_BODIES else ''


def _option_cell(node, identifier, body):
    command = _option_command(body)
    if command:
        return (node(identifier + '.options', 'command', 'Options', command=command),)
    return (node(identifier + '.options', 'disabled', 'Options', enabled=False,
                 reason='M2d-P06.Options: Maya parameter adapter not implemented; main action is not invoked'),)


MODEL_HOTBOX = 'context.modeling_hotbox'
MODEL_ROOTS = ('context.modeling_vertex', 'context.modeling_edge', 'context.modeling_face')


def modeling_root(context, *, allow_empty=False):
    """Resolve the explicit selection domain, never pick or change the editing set."""
    if not (context.area and context.area.type == 'VIEW_3D' and context.region and
            context.region.type == 'WINDOW' and context.mode == 'EDIT_MESH' and
            context.scene and context.scene.is_editable):
        return None
    flags = tuple(context.tool_settings.mesh_select_mode)
    if len(flags) != 3 or sum(bool(flag) for flag in flags) != 1:
        return None
    active = context.active_object
    if not (active and active.type == 'MESH' and active.is_editable and active.data.is_editable and
            active.visible_get(view_layer=context.view_layer)):
        return None
    domain = flags.index(True)
    if allow_empty:
        # The native press distinguishes a real selection from a pointer pick.
        return MODEL_ROOTS[domain]
    import bmesh
    for obj in context.objects_in_mode_unique_data:
        if not (obj.type == 'MESH' and obj.is_editable and obj.data.is_editable and
                obj.visible_get(view_layer=context.view_layer)):
            continue
        bm = bmesh.from_edit_mesh(obj.data)
        read = getattr(bm, '_axm_selection_v1', None)
        counts = read() if read is not None else None
        if counts is not None:
            if counts[domain]:
                return MODEL_ROOTS[domain]
        elif any(item.select and not item.hide for item in getattr(bm, ('verts', 'edges', 'faces')[domain])):
            return MODEL_ROOTS[domain]
    return None


def modeling_menus(node):
    """Retain Maya directions; expose only existing semantic commands, with honest gaps."""
    def has_options(parent, suffix):
        root = next(root for root in MODEL_ROOTS if parent.startswith(root))
        relative = (parent + '.' + suffix)[len(root):]
        common = {'.extrude', '.bevel', '.knife', '.merge.target_weld'}
        extra = ({'.average', '.normals.average', '.normals.from_faces', '.merge.distance'} if root == MODEL_ROOTS[0]
                 else {'.normals.angle', '.merge.border'} if root == MODEL_ROOTS[1]
                 else {'.wedge', '.poke', '.normals.reverse'})
        return relative in common | extra

    def command(parent, suffix, direction, label, identifier):
        row_id = parent + '.' + suffix
        return node(row_id, 'command', label, command=identifier, direction=direction,
                    children=_option_cell(node, row_id, identifier) if has_options(parent, suffix) else ())

    def ring(identifier, label, children, direction=None):
        return node(identifier, 'menu', label, children=children, presentation='radial', direction=direction)

    roots = []
    for index, root in enumerate(MODEL_ROOTS):
        children = []
        if index < 2:
            merge = root + '.merge'
            children.append(ring(merge, 'Merge Vertices' if index == 0 else 'Merge/Collapse Edges', (
                command(merge, 'center', 'N', ('Merge Vertices To Center' if index == 0 else 'Merge Edges To Center'), 'mesh.merge_center'),
                command(merge, 'distance' if index == 0 else 'collapse', 'NE' if index == 0 else 'E',
                        'Merge Vertices' if index == 0 else 'Collapse Edge',
                        'mesh.merge_distance' if index == 0 else 'mesh.collapse'),
                command(merge, 'target_weld', 'S', 'Target Weld Tool', 'tool.mesh_target_weld'),
            ), 'N'))
            if index == 1:
                children[-1]['children'] = list(children[-1]['children']) + [
                    command(merge, 'border', 'NE', 'Merge Border Edges', 'mesh.merge_border_edges')]
        else:
            children.append(command(root, 'merge', 'N', 'Merge Faces To Center', 'mesh.merge_center'))
        if index == 0:
            children.extend((command(root, 'average', 'NE', 'Average Vertices', 'mesh.average_vertices'),
                             command(root, 'bevel', 'E', 'Chamfer Vertex', 'mesh.bevel_vertices'),
                             command(root, 'extrude', 'S', 'Extrude Vertex', 'mesh.extrude_vertex_faces'),
                             command(root, 'delete', 'SW', 'Delete Vertex', 'mesh.delete_edge_vertex')))
        elif index == 1:
            spin = root + '.spin'
            children.extend((ring(spin, 'Flip/Spin Edge', (
                command(spin, 'flip', 'N', 'Flip Triangle Edge', 'mesh.flip_triangle_edge'),
                command(spin, 'cw', 'E', 'Spin Forward', 'mesh.edge_rotate_cw'),
                command(spin, 'ccw', 'W', 'Spin Backward', 'mesh.edge_rotate_ccw'),
            ), 'NE'), command(root, 'bevel', 'E', 'Bevel Edge', 'mesh.bevel_edges'),
                command(root, 'extrude', 'S', 'Extrude Edge', 'mesh.extrude_edges'),
                command(root, 'dissolve', 'SW', 'Delete Edge', 'mesh.dissolve_edges')))
        else:
            children.extend((command(root, 'poke', 'NE', 'Poke Face', 'mesh.poke_faces'),
                             command(root, 'bevel', 'E', 'Bevel Face', 'mesh.bevel_region_boundary'),
                             command(root, 'extrude', 'S', 'Extrude Face', 'mesh.extrude_region'),
                             command(root, 'wedge', 'SW', 'Wedge Face', 'mesh.wedge_face')))
        normals = root + '.normals'
        specs = (
            (('display', 'S', 'Toggle Vertex Normal Display', 'display.vertex_normals'),
             ('average', 'NE', 'Average Normals', 'normals.average_custom'),
             ('rotate', 'E', 'Vertex Normal Edit Tool', 'normals.rotate'),
             ('from_faces', 'SE', 'Set Normals to Face', 'normals.set_from_faces')),
            (('soften', 'NE', 'Soften Edge', 'normals.soften_edges'),
             ('angle', 'E', 'Soften/Harden', 'normals.harden_by_angle'),
             ('harden', 'SE', 'Harden Edge', 'normals.harden_edges'),
             ('display', 'S', 'Toggle Soft Edge Display', 'display.soft_hard_edges')),
            (('display', 'S', 'Toggle Face Normal Display', 'display.face_normals'),
             ('reverse', 'E', 'Reverse Normals', 'normals.reverse'),
             ('conform', 'SE', 'Conform Normals', 'normals.conform_outside')),
        )[index]
        normal_children = [command(normals, *spec) for spec in specs]
        if index == 2:
            normal_children.append(command(normals, 'propagate', 'NE', 'Reverse Propagate', 'normals.reverse_propagate'))
        children.extend((ring(normals, ('Vertex Normals', 'Soften/Harden Edges', 'Face Normals')[index],
                              normal_children, 'SE'),
                         command(root, 'knife', 'W', 'Multi-Cut', 'tool.mesh_knife'),
                         command(root, 'paint', 'NW', ('Paint Select Vertices', 'Paint Select Edges', 'Paint Select Faces')[index], 'selection.paint')))
        roots.append(ring(root, ('Vertex Modeling', 'Edge Modeling', 'Face Modeling')[index], children))
    return tuple(roots)

# Fixed Maya2026 core inventory. Reorder Vertices is retained even without Maya's
# optional meshReorder plugin. Rows are content; selection-domain dispatch stays
# in the existing runtime/native owner.
MODEL_COMPANION_ROOTS = tuple(root + '_menu' for root in MODEL_ROOTS)
MODEL_COMPANION_MAP = dict(zip(MODEL_ROOTS, MODEL_COMPANION_ROOTS))
# suffix, actual MayaStrings label, Options, existing bounded command.
_COMPANION_ROWS = {
    'vertex': (
        ('crease', 'Crease Tool', True, 'mesh.interactive_crease_vertices'),
        ('connect_components', 'Connect Components', True, 'mesh.connect_path'),
        ('detach', 'Detach Components', False, 'mesh.detach_selection'),
        ('transform', 'Transform Component', True, 'mesh.transform_components'),
        ('connect_tool', 'Connect Tool', True, 'tool.mesh_connect'),
        ('sep_tools', '|', False, ''),
        ('circularize', 'Circularize Vertices', True, 'mesh.circularize'),
        ('arrange', 'Arrange Vertices by Pick Order', False, 'mesh.arrange_vertices'),
        ('match_pairs', 'Match Vertex Pairs', False, 'mesh.match_vertex_pairs'),
        ('reorder', 'Reorder Vertices on Copy', False, 'mesh.reorder_vertices'),
        ('sep_reorder', '|', False, ''),
        ('apply_color', 'Apply Color', True, 'color.set_value'),
        ('sep_color', '|', False, ''),
        ('polygon_display', 'Polygon Display', False, ''),
    ),
    'edge': (
        ('smart_bevel', 'Smart Bevel', False, 'mesh.smart_bevel'),
        ('crease', 'Crease Tool', True, 'mesh.interactive_crease_edges'),
        ('offset_loop', 'Offset Edge Loop Tool', True, 'tool.mesh_offset_loop'),
        ('insert_loop', 'Insert Edge Loop Tool', True, 'tool.mesh_loopcut'),
        ('slide', 'Slide Edge Tool', True, 'tool.mesh_edge_slide'),
        ('circularize', 'Circularize Components', True, 'mesh.circularize'),
        ('edge_flow', 'Edit Edge Flow', True, 'mesh.edge_flow'),
        ('sep_flow', '|', False, ''),
        ('subdivide', 'Add Divisions To Edge', True, 'mesh.subdivide'),
        ('bridge', 'Bridge', True, 'mesh.bridge'),
        ('fill_hole', 'Fill Hole', False, 'mesh.fill_holes'),
        ('sep_fill', '|', False, ''),
        ('connect_components', 'Connect Components', True, 'mesh.connect_components'),
        ('detach', 'Detach Components', False, 'mesh.edge_split'),
        ('transform', 'Transform Component', True, 'mesh.transform_components'),
        ('connect_tool', 'Connect Tool', True, 'tool.mesh_connect'),
        ('sep_tools', '|', False, ''),
        ('polygon_display', 'Polygon Display', False, ''),
    ),
    'face': (
        ('sep_radial', '|', False, ''),
        ('smart_extrude', 'Smart Extrude', False, 'mesh.smart_extrude'),
        ('smooth', 'Smooth Faces', True, 'mesh.smooth_subdivide'),
        ('invisible', 'Subdivision Hole Copy', True, 'mesh.subdiv_hole_copy'),
        ('subdivide', 'Add Divisions To Faces', True, 'mesh.subdivide'),
        ('circularize', 'Circularize Components', True, 'mesh.circularize'),
        ('connect_components', 'Connect Components', True, 'mesh.connect_components'),
        ('detach', 'Detach Components', False, 'mesh.detach_selection'),
        ('triangulate', 'Triangulate Faces', False, 'mesh.triangulate'),
        ('quadrangulate', 'Quadrangulate Faces', True, 'mesh.quadrangulate'),
        ('reduce', 'Reduce Faces', True, 'mesh.reduce'),
        ('remesh', 'Remesh Selected Faces as Wire Copy...', True, 'mesh.remesh_faces'),
        ('bridge', 'Bridge Faces', True, 'mesh.bridge_faces'),
        ('sep_bridge', '|', False, ''),
        ('mirror', 'Mirror Faces', True, 'mesh.mirror_faces'),
        ('extract', 'Extract Faces', True, 'mesh.extract_faces'),
        ('duplicate', 'Duplicate Face', True, 'mesh.duplicate_faces'),
        ('transform', 'Transform Component', True, 'mesh.transform_components'),
        ('connect_tool', 'Connect Tool', True, 'tool.mesh_connect'),
        ('target_weld', 'Target Weld Tool', True, 'tool.mesh_target_weld'),
        ('sep_tools', '|', False, ''),
        ('mapping', 'Mapping', False, ''),
        ('sep_mapping', '|', False, ''),
        ('polygon_display', 'Polygon Display', False, ''),
    ),
}
_DISPLAY_ROWS = {
    'vertex': (
        ('backface_culling', 'Toggle Backface Culling', False, 'display.backface_culling'),
        ('sep_culling', '|', False, ''),
        ('vertices', 'Toggle Vertices', False, 'display.vertex_dots'),
        ('normals', 'Toggle Vertex Normals', False, 'display.vertex_normals'),
        ('numbers', 'Toggle Vertex Numbers', False, 'display.component_indices'),
        ('sep_numbers', '|', False, ''),
        ('reset', 'Reset Polygon Display', False, 'display.reset_polygon_display'),
    ),
    'edge': (
        ('backface_culling', 'Toggle Backface Culling', False, 'display.backface_culling'),
        ('sep_culling', '|', False, ''),
        ('border', 'Toggle Border Edges', False, 'display.border_edges'),
        ('texture_border', 'Toggle Texture Border Edges', False, context_face_mapping.EDGE_BORDER),
        ('sep_borders', '|', False, ''),
        ('hidden_triangles', 'Toggle Hidden Triangle Edges', False, 'display.face_triangles'),
        ('soft_edges', 'Toggle Soft Edge Display', False, 'display.soft_hard_edges'),
        ('sep_edges', '|', False, ''),
        ('reset', 'Reset Polygon Display', False, 'display.reset_polygon_display'),
    ),
    'face': (
        ('backface_culling', 'Toggle Backface Culling', False, 'display.backface_culling'),
        ('sep_culling', '|', False, ''),
        ('centers', 'Toggle Face Centers', False, 'display.face_centers'),
        ('normals', 'Toggle Face Normals', False, 'display.face_normals'),
        ('numbers', 'Toggle Face Numbers', False, 'display.component_indices'),
        ('hidden_triangles', 'Toggle Hidden Triangles', False, 'display.face_triangles'),
        ('sep_triangles', '|', False, ''),
        ('reset', 'Reset Polygon Display', False, 'display.reset_polygon_display'),
    ),
}
MODEL_MENU_COMMANDS = dict(context_face_mapping.ROWS)
MODEL_MENU_DOMAINS = dict.fromkeys(context_face_mapping.ROWS, 'face')
for _domain, _root in zip(('vertex', 'edge', 'face'), MODEL_COMPANION_ROOTS):
    for _suffix, _label, _options, _command in _COMPANION_ROWS[_domain]:
        if _command:
            MODEL_MENU_COMMANDS[_root + '.' + _suffix] = _command
            MODEL_MENU_DOMAINS[_root + '.' + _suffix] = _domain
            if _options and (_option := _option_command(_command)):
                MODEL_MENU_COMMANDS[_root + '.' + _suffix + '.options'] = _option
                MODEL_MENU_DOMAINS[_root + '.' + _suffix + '.options'] = _domain
    for _suffix, _label, _options, _command in _DISPLAY_ROWS[_domain]:
        if _command:
            MODEL_MENU_COMMANDS[_root + '.polygon_display.' + _suffix] = _command
            MODEL_MENU_DOMAINS[_root + '.polygon_display.' + _suffix] = _domain


def modeling_companions(node):
    """Offer parameter cells independently from the command in the main row."""
    def row(parent, spec):
        suffix, label, options, command = spec
        identifier = parent + '.' + suffix
        if label == '|':
            return node(identifier, 'separator', '', enabled=False)
        children = _option_cell(node, identifier, command) if options else ()
        reason = ('Select three consecutive vertices of one face in order' if suffix == 'reorder' else
                  'Maya component semantics not safely adapted; retained placeholder' if not command else
                  'Existing Blender Edit Mesh adaptation; native requirements and component-domain scope apply')
        if command.startswith('display.'):
            reason = ('Current Blender viewport overlay; not Maya per-object display. '
                      'Component indices share one Edit Mesh switch; sharp-edge colors differ from Maya soft-edge display')
        return node(identifier, 'command' if command else 'disabled', label, command=command,
                    enabled=bool(command), children=children, reason=reason)

    def mapping(parent):
        # Reuse the pure Object declaration without changing its module or nodes.
        from .object_modeling_hotbox import OBJECT_MENU, object_modeling_companion
        source = next(child for child in object_modeling_companion(node)['children']
                      if child['id'] == OBJECT_MENU + '.mapping')
        def reidentify(item):
            result = dict(item)
            result['id'] = item['id'].replace(OBJECT_MENU, parent, 1)
            result['children'] = [reidentify(child) for child in item['children']]
            if command := context_face_mapping.ROWS.get(result['id']):
                hint = ('Change projection settings without applying' if command.endswith('.options') else
                        'Project selected faces onto the active UV map')
                result.update(kind='command', command=command, enabled=True, reason=hint)
            return result
        return reidentify(source)

    menus = []
    for domain, root in zip(('vertex', 'edge', 'face'), MODEL_COMPANION_ROOTS):
        children = []
        for spec in _COMPANION_ROWS[domain]:
            if spec[0] == 'polygon_display':
                children.append(node(root + '.polygon_display', 'menu', 'Polygon Display', presentation='list',
                                     children=tuple(row(root + '.polygon_display', child) for child in _DISPLAY_ROWS[domain])))
            elif spec[0] == 'mapping':
                children.append(mapping(root))
            else:
                children.append(row(root, spec))
        menus.append(node(root, 'menu', domain.title() + ' Modeling', presentation='list', children=children))
    return tuple(menus)
