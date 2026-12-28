# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Resolve fixed modeling calls, preserving native modal handlers and undo ownership."""
import bpy
from .maya_options import DIALOGS
from .polygon_display_keys import POLYGON_COMMANDS
from .modeling_registry import SPECS
from .modeling_mesh import VERTEX_BAKE, VERTEX_PRELIGHT
from .modeling_common import CAMERA_CLEAR, CAMERA_VISIBILITY, WORKSPACE_BARS, WINDOW_UI_COMMANDS, UI_GROUPS
from .modeling_schema import NativeCall
from . import muscle_entries, shelf_mesh_entry
from . import asset_control_entries
from . import cad_catalog, color_preview, select_bones_entries

MODES = frozenset({'OBJECT', 'EDIT_MESH', 'EDIT_CURVE', 'EDIT_SURFACE', 'EDIT_LATTICE'})


def menu_context(context):
    return bool(context.area and context.area.type == 'VIEW_3D' and
                context.region and context.region.type == 'WINDOW' and context.mode in MODES)


_OBJECT_CONVERSIONS = {
    'normals.soften_edges': 'object.modeling_soften_edges',
    'normals.harden_edges': 'object.modeling_harden_edges',
    'normals.harden_by_angle': 'object.modeling_edge_angle',
    'normals.harden_by_angle.options': 'object.modeling_edge_angle_options',
    'mesh.fill_holes': 'object.modeling_fill_holes',
    'mesh.extrude_region': 'object.modeling_extrude',
    'mesh.triangulate': 'object.modeling_triangulate',
    'mesh.quadrangulate': 'object.modeling_quadrangulate',
    'mesh.quadrangulate.options': 'object.modeling_quadrangulate_options',
}

# Shelf redraws resolve these actions repeatedly. Only the immutable declarations
# are shared. The current targets and poll results still belong to each request.
_OBJECT_CONVERSION_CALLS = {
    command: NativeCall(
        'object.axismeld_object_modeling_action', ('OBJECT',),
        (('command', target), ('target_uid', '')),
        invoke=command.endswith('.options') or command == 'mesh.extrude_region',
    )
    for command, target in _OBJECT_CONVERSIONS.items()
}


def _mode_command(context, command):
    if context.mode == 'EDIT_MESH' and command in {'mesh.object_unsmooth', 'mesh.object_unsmooth.options'}:
        return command.replace('object_unsmooth', 'unsubdivide')
    if context.mode == 'EDIT_MESH' and command == 'mesh.connect_path':
        if tuple(context.tool_settings.mesh_select_mode) in {(False, True, False), (False, False, True)}:
            return 'mesh.connect_components'
        from .connect_options import vertex_command
        return vertex_command(context)
    if context.mode == 'EDIT_MESH' and command == 'mesh.split_projected_copy':
        return 'mesh.project_cut'
    if context.mode == 'EDIT_MESH' and command in {'mesh.remesh_surface', 'mesh.remesh_surface.options'}:
        return command.replace('remesh_surface', 'remesh_faces')
    return command


_CAD_PREVIOUS = cad_catalog.REPLACEMENTS.keys() | cad_catalog.RETIRED


_OBJECT_ENTRY_TOOLS = frozenset(('tool.mesh_poly_build', 'tool.mesh_append',
                                 'tool.mesh_loopcut', 'tool.mesh_offset_loop'))


def resolve(context, command):
    command = _mode_command(context, command)
    if context.mode == 'EDIT_MESH':
        # The component menu has separate edge actions. Its options belong to the
        # same command as the main menu, with values scoped to the current domain.
        if command == 'mesh.merge_distance':
            from .merge_options import saved_call
            if (call := saved_call()) is not None:
                return call
        if command == 'mesh.connect_components':
            from .connect_options import saved_call
            if (call := saved_call(context)) is not None:
                return call
        if command == 'mesh.extrude_region' or (command == 'mesh.extrude_edges' and
                                                tuple(context.tool_settings.mesh_select_mode) == (False, True, False)):
            from .extrude_options import saved_call
            if (call := saved_call(context)) is not None:
                return call
    if context.mode == 'EDIT_MESH' and command in {'mesh.duplicate_faces', 'mesh.extract_faces'}:
        from .face_output_options import saved_call
        if (call := saved_call(command)) is not None:
            return call
    if command in cad_catalog.REPLACEMENTS:
        return NativeCall('curve.axismeld_cad_replacement', tuple(sorted(MODES)), (('command', command),),
                          invoke=True, undo=False)
    if command.removesuffix('.options') in _CAD_PREVIOUS:
        return None
    if context.mode == 'OBJECT' and command == 'mesh.cleanup_selection':
        return NativeCall('object.axismeld_object_cleanup', ('OBJECT',), (('show_options', False),), invoke=True)
    if context.mode == 'OBJECT' and command in _OBJECT_CONVERSION_CALLS:
        return _OBJECT_CONVERSION_CALLS[command]
    if command == 'transform.show_manipulator':
        from .default_manipulator import show_call
        return show_call(context, SPECS[command].calls)
    # Window controls do not act on the current object or require an editable scene.
    if command in WINDOW_UI_COMMANDS:
        return SPECS[command].calls[0]
    if command in POLYGON_COMMANDS:
        from . import polygon_display
        if polygon_display.applies(context, command) and polygon_display.in_maya(context):
            return NativeCall('view3d.axismeld_polygon_guides', (context.mode,), (('command', command),), undo=False)
    if context.mode == 'EDIT_MESH' and command == 'tool.mesh_append':
        from .modeling_tool_entries import append_tool
        return NativeCall('wm.tool_set_by_id', ('EDIT_MESH',), (('name', append_tool(context)),), undo=False)
    # Keep the declared shortcut scopes unchanged. Only adapt explicit dispatch.
    if context.mode == 'OBJECT' and command in shelf_mesh_entry.MENU_TOOLS:
        key = shelf_mesh_entry.MENU_TOOLS[command]
        return NativeCall('object.axismeld_object_modeling_tool', ('OBJECT',),
                          (('command', 'shelf.mesh.' + key), ('target_uid', '')))
    if context.mode == 'OBJECT' and command in _OBJECT_ENTRY_TOOLS:
        from .modeling_tool_entries import ENTRIES
        return NativeCall('object.axismeld_object_modeling_tool', ('OBJECT',),
                          (('command', ENTRIES[command].object_command), ('target_uid', '')))
    if command in {'tool.mesh_knife', 'tool.mesh_target_weld', 'tool.mesh_connect', 'tool.mesh_crease'}:
        if context.mode == 'OBJECT':
            return NativeCall('object.axismeld_object_modeling_tool', ('OBJECT',),
                              (('command', command), ('target_uid', '')))
        if (command == 'tool.mesh_target_weld' and context.mode == 'EDIT_MESH'
                and tuple(context.tool_settings.mesh_select_mode) == (False, False, True)):
            return NativeCall('mesh.axismeld_edit_target_weld', ('EDIT_MESH',))
    spec = SPECS.get(command)
    return next((call for call in spec.calls if context.mode in call.modes), None) if spec else None


def operation(call):
    namespace, name = call.operator.split('.')
    return getattr(getattr(bpy.ops, namespace), name)


def _eligible(context):
    return [obj for obj in context.selected_objects if obj.is_editable and
            (obj.data is None or obj.data.is_editable) and
            obj.visible_get(view_layer=context.view_layer)]


def _cached(cache, key, factory):
    if cache is None:
        return factory()
    if key not in cache:
        cache[key] = factory()
    return cache[key]


def _mesh_selection(context, cache=None):
    import bmesh
    per_mesh = []
    for obj in context.objects_in_mode_unique_data:
        if obj.type != 'MESH' or not obj.is_editable or not obj.data.is_editable:
            continue
        bm = bmesh.from_edit_mesh(obj.data)
        read = getattr(bm, '_axm_selection_v1', None)
        snapshot = read() if read is not None else None
        if snapshot is not None:
            per_mesh.append(snapshot[:3])
            if cache is not None and obj.data == context.active_object.data:
                cache['active_vertex_merge'] = snapshot[0] >= 2 and snapshot[3]
        else:
            per_mesh.append(tuple(sum(item.select and not item.hide for item in getattr(bm, domain))
                                  for domain in ('verts', 'edges', 'faces')))
    return per_mesh


def _requirement(context, requirement, cache=None):
    if not requirement:
        return True
    active = context.active_object
    selected = _cached(cache, 'eligible', lambda: _eligible(context))
    if requirement == 'object':
        return active in selected
    if requirement == 'mesh':
        return active in selected and active.type == 'MESH'
    if requirement == 'two_objects':
        return active in selected and len(selected) >= 2
    if requirement == 'two_mesh':
        return active in selected and active.type == 'MESH' and sum(o.type == 'MESH' for o in selected) >= 2
    if context.mode == 'EDIT_MESH':
        import bmesh
        if cache is None:
            cache = {}
        per_mesh = _cached(cache, 'mesh_selection', lambda: _mesh_selection(context, cache))
        counts = tuple(sum(values[index] for values in per_mesh) for index in range(3))
        if requirement == 'selection':
            return any(counts)
        if requirement in {'vertices', 'edges', 'faces', 'two_vertices', 'two_edges', 'two_faces'}:
            domain = {'vertices': 0, 'edges': 1, 'faces': 2, 'two_vertices': 0, 'two_edges': 1,
                      'two_faces': 2}[requirement]
            minimum = 2 if requirement.startswith('two_') else 1
            return any(values[domain] >= minimum for values in per_mesh)
        if requirement == 'merge_history':
            if 'active_vertex_merge' in cache:
                return cache['active_vertex_merge']
            bm = bmesh.from_edit_mesh(active.data)
            vertex = bm.select_history.active
            return (sum(v.select and not v.hide for v in bm.verts) >= 2 and
                    isinstance(vertex, bmesh.types.BMVert) and vertex.select and not vertex.hide)
        if requirement == 'face_projection':
            return counts[2] > 0 and any(obj.mode != 'EDIT' and obj.type in {'MESH', 'CURVE', 'SURFACE', 'FONT'}
                                        for obj in selected)
    if requirement == 'selection':
        return bool(selected)
    raise ValueError('Unknown modeling requirement: ' + requirement)


_MESH_REQUIREMENTS = {
    'selection': 'Select editable mesh components',
    'vertices': 'Select one or more visible vertices',
    'edges': 'Select one or more visible edges',
    'faces': 'Select one or more visible faces',
    'two_vertices': 'Select at least two visible vertices on the same mesh',
    'two_edges': 'Select at least two visible edges on the same mesh',
    'two_faces': 'Select at least two visible faces on the same mesh',
    'merge_history': 'Select at least two vertices in order, with one active vertex',
    'two_mesh': 'Select at least two editable mesh objects and make one active',
}


_SELECTION_HINTS = {
    'mesh.bridge': 'Select two disconnected edge loops on the same mesh',
    'mesh.split_by_edges': 'Select a visible face and a loose edge on the same mesh',
    'mesh.arrange_vertices': 'Pick at least three vertices in order on one local single-user mesh without shape keys',
    'mesh.match_vertex_pairs': 'Pick an even number of vertices in order on one local single-user mesh without shape keys',
    'mesh.connect_path': 'Select nonadjacent vertices on a connected mesh or an ordered vertex path',
    'mesh.connect_pairs': 'Select nonadjacent vertices on the same visible face',
    'mesh.connect_components': 'Select opposite edges or adjacent faces in a visible quad strip',
    'mesh.edge_rotate_cw': 'Select an interior edge shared by two visible faces',
    'mesh.edge_rotate_ccw': 'Select an interior edge shared by two visible faces',
    'selection.loaded_brushes': 'Load at least one brush into the current file first',
    'display.viewport_plugin_shapes': 'Enable the VR Scene Inspection add-on to use VR guides',
    'display.viewport_plugins': 'Enable the VR Scene Inspection add-on to group guides with annotations',
    'object.fluid_to_polygons': 'Select one baked liquid domain with a visible surface at this frame',
    **dict.fromkeys(('object.create_ambient_light', 'object.create_ambient_light.options'),
                    'Use Object Mode with a local editable World and EEVEE or Cycles'),
    **dict.fromkeys(('object.create_volume_light', 'object.create_volume_light.options'),
                    'Use Object Mode with a visible local mesh collection and EEVEE or Cycles'),
    'object.create_illustrator': 'Use Object Mode and an independent editable collection in a 3D Viewport',
    'object.create_illustrator.options': 'Use Object Mode and an independent editable collection in a 3D Viewport',
    'object.texture_to_geometry': 'Use Object Mode, a visible writable collection and native image tracing',
    'object.texture_to_geometry.options': 'Use Object Mode, a visible writable collection and native image tracing',
    **{key: 'Select one editable Grease Pencil with a visible open polyline on the active layer'
       for key in ('object.strokes_to_nurbs', 'object.strokes_to_nurbs.options')},
    'color.key_selected': 'Select components on a single-user mesh with active colors at a whole frame',
    'color.bake_set_new': 'Select editable local mesh objects in Object Mode',
    'color.bake_set_edit': 'Select a local mesh with an assigned vertex bake set',
    'color.bake_set_assign': 'Select local mesh objects and create a vertex bake set first',
    **{key: 'Select a single-user local mesh in Object Mode for vertex baking' for key in VERTEX_PRELIGHT},
    **{key: 'Use a Maya viewport in Object Mode with Solid or Wireframe shading' for key in CAMERA_VISIBILITY},
    **{key: color_preview.MATERIAL_REQUIRED if color_preview.needs_material(key) else color_preview.COLOR_REQUIRED
       for key in color_preview.CHOICES},
    'deform.pose_interpolator': 'Choose one local mesh with relative shape keys and one simple armature binding',
    'deform.pose_interpolator.options': 'Choose one local mesh with relative shape keys and one simple armature binding',
    'display.object_color_preview': 'Select solid meshes in a Solid viewport using Material color',
    'display.restore_material_color': 'Use the Solid viewport with Material color where mesh previews are active',
    'deform.pose_correction': 'Select one visible mesh with an enabled Armature modifier and relative shape keys',
    **{'display.viewport_' + suffix: 'Use Object Mode in a main Maya viewport with Solid or Wireframe shading'
       for suffix in ('ik_handles', 'controllers', 'texture_placements')},
    'display.ik_joint_size': 'Use Object Mode or Pose Mode in an updated Maya viewport',
    'display.ik_handle_size': 'Use Object Mode or Pose Mode in an updated Maya viewport',
    'display.joint_size': 'Use Object Mode, Pose Mode or armature Edit Mode in an updated Maya viewport',
    select_bones_entries.BONES: 'Use Pose Mode or edit one armature with bones visible and selectable',
    select_bones_entries.TARGETS: 'Use Object Mode to select IK target objects',
    select_bones_entries.NAMES: 'Select one local single-user armature with bone and text overlays in Object or Pose Mode',
    'mesh.conform': 'Select a static mesh and set another mesh Live in this view',
    'mesh.conform.options': 'Select a static mesh and set another mesh Live in this view',
    'mesh.flip': 'Select components on a mesh with topology mirror and one local symmetry axis',
    **{'transform.match_' + kind + '.options': 'Select at least two independent, unlocked static meshes'
       for kind in ('all', 'location', 'rotation', 'scale')},
    'edit.group.options': 'Select editable local static objects to group',
    'edit.ungroup.options': 'Select local plain Empty groups without external users',
    'edit.parent.options': 'Select unlocked static leaves and an active root parent',
    'edit.unparent.options': 'Select unlocked static leaves with root parents',
    'object.transfer_scalar_properties.options': 'Select static local objects with compatible public custom properties',
    'mesh.paint_reduce_weights': 'Select a mesh with one Collapse decimator and an unlocked vertex group',
    'mesh.paint_reduce_weights.options': 'Select a mesh with one Collapse decimator and an unlocked vertex group',
    **{key: 'Select one static local single-user mesh without modifiers, vertex groups or tracked components'
       for key in ('object.generate_lods', 'object.generate_lods.options')},
    'selection.surface_hull': 'Edit one visible NURBS patch with at most 16384 control points',
    'display.show_surface_cvs': 'Edit one unshared NURBS patch with surface control point display on',
    'display.hide_unselected_surface_cvs': 'Edit one unshared NURBS patch with surface control point display on',
    'selection.surface_border': 'Edit a single NURBS patch with visible control points and at least one open direction',
    'selection.surface_border.options': 'Edit a single NURBS patch with visible control points and at least one open direction',
    'surface.primitive_exit': 'Enable Interactive Creation first.',
    'mesh.primitive_exit': 'Enable Interactive Creation first.',
    'curve.fit_bspline': 'Select one static open Poly or uniform linear NURBS curve',
    'deform.point_on_curve': 'Select one static open 3D NURBS curve with Endpoint U and enable Empty selection',
    'deform.point_on_curve.options': 'Select one static open 3D NURBS curve with Endpoint U and enable Empty selection',
    'curve.project_mesh': 'Select one unmodified 3D curve with one spline and one static mesh with faces',
    'curve.project_mesh.options': 'Select one unmodified 3D curve with one spline and one static mesh with faces',
    **{key: 'Use one visible base mesh with uniform positive scale and no modifiers or shape keys'
       for key in ('mesh.retopologize_copy', 'mesh.retopologize_copy.options')},
    'mesh.reorder_vertices': 'Select three consecutive vertices of one face in order',
    'mesh.remesh_surface': 'Use one local mesh with uniform positive scale and no shape keys or modifiers',
    **{'mesh.boolean_' + suffix: 'Use two closed single shells with uniform positive scales'
       for suffix in ('slice', 'hole_punch', 'cut_out')},
    'mesh.boolean_split_edges': 'Use two local meshes with uniform positive scales and no shape keys or modifiers',
    'curve.align': 'Select two open Bézier or clamped NURBS curves. The active curve is the reference.',
    'curve.align.options': 'Select two open Bézier or clamped NURBS curves. The active curve is the reference.',
    'object.group_lods': 'Select 2–10 static local meshes with matching transforms and different triangle counts. Enable generated copies in the Outliner first.',
    'object.group_lods.options': 'Create a manual LOD group first.',
    'object.ungroup_lods': 'Create a manual LOD group first.',
    **{key: 'Select one open local NURBS patch with up to 64 control points per direction.'
       for key in ('surface.rebuild', 'surface.rebuild.options', 'surface.extend', 'surface.extend.options')},
    **{key: 'Select four connected sides, making the first side active'
       for key in ('surface.square', 'surface.square.options')},
    **{f'surface.birail{i}{suffix}': f'Select two rails and {n} profiles, making the first profile active'
       for i, n in ((1, '1'), (2, '2'), (3, '3+')) for suffix in ('', '.options')},
    'display.surface_edit_points': 'Requires a fully visible open NURBS surface with valid knots and weights',
    'display.surface_patch_centers': 'Requires a fully visible open NURBS surface with valid knots and weights',
    'display.surface_cage_only': 'Edit one static NURBS surface in Solid or Wireframe with CVs and hulls visible',
    'display.surface_hulls': 'Enable overlays and edit a NURBS surface with adjacent visible control points',
    'display.surface_cvs': 'Enable overlays and edit a visible surface in the Maya viewport',
    'display.lattice_points': 'Enable overlays and edit a visible lattice in the Maya viewport',
    'display.lattice_shape': 'Enable overlays and edit a visible lattice in the Maya viewport',
    'mesh.preview_base': 'Select local meshes with an active managed preview',
    'mesh.preview_smooth': 'Select local meshes without other modifiers within the preview limit',
    'mesh.preview_both': 'Enable overlays and select meshes that can display their original cages',
    'mesh.smooth_proxy': 'Select a single static local mesh with no modifiers or children.',
    'mesh.mirror_smooth_proxy': 'Select an unchanged pair with a visible wire preview within the mirror size limit.',
    'mesh.unmirror_smooth_proxy': 'Select an unchanged pair with its visible session mirror enabled.',
    'mesh.unmirror_smooth_proxy.options': 'Select an unchanged pair with its visible session mirror enabled.',
    'mesh.toggle_smooth_proxy': 'Select the original or its unchanged wire preview in the source view layer.',
    'mesh.show_smooth_proxy': 'Select the original or its unchanged wire preview in the source view layer.',
    'display.fast_interaction': 'Use Solid shading with overlays enabled and Retopology off',
    'display.highlight_affected': 'Use Object Mode in a Maya viewport with overlays enabled',
    'display.vertex_dots': 'Enable overlays and select edges or faces without vertex mode',
    'display.frame_children_all': 'Select items in a free view outside a locked camera.',
    'display.cut_slider': 'Use a Maya main window with one bottom timeline and a visible header',
    'display.time_slider': 'Use an unlocked Maya main window with one standalone bottom timeline',
    'display.toolbox': 'Use an unlocked Maya main window',
    **{key: 'Use an unlocked Maya workspace in the main window outside maximized areas'
       for key in (*WORKSPACE_BARS, *UI_GROUPS)},
    'display.restore_ui': 'Use Hide All or Show All in this unlocked workspace first',
    **{key: 'Select a single editable local root mesh in Object Mode, without modifiers, constraints, shape keys or locked transforms'
       for key in ('edit.duplicate_special', 'edit.duplicate_special.options')},
    'transform.show_manipulator': 'Use a shared default tool with gizmos enabled or a visible last mesh primitive editor',
    'object.assembly_definition': 'Choose a nonempty local collection that is not already an asset',
    'object.assembly_definition.options': 'Choose a nonempty local collection that is not already an asset',
    'object.assembly_reference': 'Load a collection asset and choose a writable destination with Empties visible',
    'object.create_annotation': 'Select one local geometry object in a view that allows text and empties',
    'modify.prefix_hierarchy_names': 'Select local editable objects in Object Mode',
    'modify.search_replace_names': 'Select editable objects to rename',
    'selection.similar': 'Select an active object or mesh components outside face isolation',
    'selection.similar.options': 'Select an active object or mesh components outside face isolation',
    'mesh.create_crease_set': 'Use one complete single-user edit mesh',
    'mesh.crease_set_weight': 'Use one complete single-user edit mesh',
    'mesh.cleanup_selection': 'Use one complete edit mesh in Vertex, Edge or Face mode',
    'curve.move_seam': 'Select one new start point on a closed Poly or Bézier spline',
    'display.modeling_toolkit': 'Use a Maya 3D view without a separate Modeling Toolkit tab',
    'display.show_modeling_toolkit': 'Use a Maya 3D view without a separate Modeling Toolkit tab',
    'curve.intersect_poly': 'Select two static open 3D Poly curves with 2 to 65 points each and enable Empty selection',
    'curve.cut_poly': 'Select two static open 3D Poly curves with 2 to 65 points each',
    'curve.fillet_segments': 'Select two open, two-point Poly curves with one shared endpoint',
    'curve.radius.options': 'Select visible control points on one static single-user curve.',
    'curve.weight.options': 'Select visible control points on one static single-user curve.',
    'curve.nurbs_weight': 'Select visible controls on one static single-user NURBS curve.',
    'surface.nurbs_weight': 'Select visible controls on one static single-user NURBS patch.',
    'curve.nurbs_to_bezier': 'Select all points of one open cubic NURBS with Bézier knots and unit weights',
    'curve.bezier_to_nurbs': 'Select every anchor and handle of one open Bézier spline',
    'mesh.transfer_attributes': 'Select two meshes with matching color attributes. The active mesh is the source',
    'tool.mesh_target_weld': 'Use a single local unshared mesh without X-Ray, Local View or shape keys',
    'display.camera_light_controls': 'Select a perspective or orthographic camera or a light in this viewport',
    'mesh.merge_border_edges.options': 'Choose two disjoint, consistently oriented boundary edges',
    'mesh.merge_border_edges': 'Choose two disjoint, consistently oriented boundary edges',
    'normals.set_vector.options': 'Select vertices of a single mesh with all adjacent faces visible',
    'normals.set_vector': 'Select vertices of a single mesh with all adjacent faces visible',
    'deform.shape_key_swap.options': 'Select one mesh with two unlocked relative leaf keys sharing a basis and mask.',
    'deform.shape_key_swap': 'Activate an unlocked relative shape key with a compatible sibling on a single mesh.',
    'normals.store_free': 'Select one static mesh with no existing custom normals in Object Mode.',
    'normals.clear_free': 'Select one static mesh with floating-point corner normals in Object Mode.',
    'mesh.separate_shells': 'Select a complete editable mesh in Object Mode',
    'transform.align_tool': 'Select independent static meshes in one scene',
    'transform.align.options': 'Select independent static meshes in one scene',
    'object.replace_data': 'Select independent editable objects of the same type without protected geometry.',
    'object.replace_data.options': 'Select independent static meshes in one scene',
    'transform.shrink_fatten.options': 'Select vertices on a local editable mesh.',
    'snap.together.options': 'Use Object Mode and a Solid view to start picking faces.',
    'snap.together': 'Click two independent static meshes in Solid view. Shift-click target to move only. Enter confirms.',
    'snap.two_points': 'Pick two vertices in order on each independent static mesh. Align anchor and direction without scaling.',
    'snap.three_points': 'Pick three vertices in order on each independent static mesh. Align the first point, axis and plane without scaling.',
    'transform.match_pivots': 'Select two independent static meshes. The active origin is the target.',
    'transform.bake_pivot': 'Use a named custom Move, Rotate or Scale orientation on one static mesh with unit scale.',
    'snap.point_to_point': 'Select one vertex on each of two independent static meshes. Confirm which whole object moves.',
    'mesh.flip_triangle_edge': 'Select one interior edge shared by two triangles',
    'mesh.delete_edge_vertex': 'Select up to 256 interior edges or separate interior vertices without shared faces',
    'mesh.detach_components': 'Select a shared vertex, interior edge chain or connected faces',
    **{'selection.' + action: 'Select edges in one regular quad strip. Use a single editable mesh without symmetry, isolation or shape keys.'
       for action in ('loop_delete', 'loop_duplicate', 'ring_split', 'ring_collapse')},
    'surface.fillet_blend': 'Select open projected paths on two surfaces (one to four paths per surface)',
    'surface.fillet_blend.options': 'Select open projected paths on two surfaces (one to four paths per surface)',
    'surface.freeform_fillet': 'Select two static clamped NURBS surfaces with matching boundaries',
    'surface.freeform_fillet.options': 'Select two static clamped NURBS surfaces with matching boundaries',
    **{key: 'Select one static open NURBS patch. Use Maya controls and enable undo.'
       for key in ('surface.sculpt_mesh_copy', 'surface.sculpt_mesh_copy.options')},
    'surface.edit_handles': 'Select one local unshared open static NURBS patch. Enable overlays and undo.',
    'surface.edit_handles.options': 'Select one local unshared open static NURBS patch. Enable overlays and undo.',
    'color.link_preview': 'Select two independent matching meshes, with the color source active',
    'transform.reset_component_axes': 'Align a component pivot to a vertex, edge or face in this viewport',
    'transform.reset_component_pivot': 'Select components with a custom pivot in this viewport',
    'transform.reset_d_pivot': 'Select one static mesh with a D pivot offset recorded in this session',
    'surface.evaluate_stitch': 'Select batch stitch copies made with Store Pre-Stitch Shape enabled',
    'deform.wire_holder': 'Select a separate protection curve and an active mesh with an unmasked Curve binding',
    'deform.wire_holder.options': 'Select a separate protection curve and an active mesh with an unmasked Curve binding',
    'selection.curve_point': 'Enable overlays and select or edit one static open NURBS curve',
    'selection.edit_point': 'Enable overlays and select or edit one static open NURBS curve',
    'selection.surface_point': 'Enable overlays and select or edit one static open NURBS surface',
    'selection.isoparm': 'Enable overlays and select or edit one static open NURBS surface',
    'selection.vertex_face_pick': 'Select a single local mesh with overlays and no shape keys or edit modifiers',
    'selection.vertex_face_convert': 'Select components of a single visible edit mesh with overlays enabled',
    'object.create_asset': 'Select editable local objects to create a collection asset',
    'object.create_asset.options': 'Select editable local objects to create a collection asset',
    'object.create_asset_with_transform': 'Select complete local static hierarchies with no parent above their roots',
    'object.create_asset_with_transform.options': 'Select complete local static hierarchies with no parent above their roots',
    'selection.object_partition': 'Create two local object quick sets or open an existing partition in Object Mode',
    'selection.object_partition.options': 'Create two local object quick sets or open an existing partition in Object Mode',
    'selection.contiguous_edges': 'Select an open edge chain on one fully visible edit mesh',
    'selection.component_boundary': 'Select one component type on one fully visible edit mesh outside isolation',
    'selection.grow_along_loop': 'Select adjacent vertices or faces, or one edge, on a fully visible quad strip',
    'selection.shrink_along_loop': 'Select adjacent vertices or faces, or one edge, on a fully visible quad strip',
    'surface.move_seam': 'Select a complete nonzero column or row along a uniform periodic direction',
    'surface.choose_open_close': 'Select control points on visible two-dimensional NURBS patches',
    'surface.boundary_linear': 'Choose two matching open profiles and two straight sides with shared endpoints. Make a profile active.',
    'surface.loft_linear': 'Select two compatible open NURBS profiles on separate parallel planes',
}


def available(context, command, *, cache=None, panel_preview=False, invoke=True):
    """Per-draw cache and cheap topology preview must never be used for dispatch."""
    command = _mode_command(context, command)
    if command.removesuffix('.options') in _CAD_PREVIOUS:
        from . import cad_commands
        if command not in cad_catalog.REPLACEMENTS:
            return False, 'Use the NURBS tools in Curves or Surfaces for this operation'
        if not invoke or not menu_context(context):
            return False, 'Use an interactive 3D viewport for NURBS modeling'
        from bl_ui import space_axismeld_cad
        if not space_axismeld_cad._key(context):
            return False, 'Requires an available Maya viewport'
        problem = cad_commands.reason(context, cad_catalog.REPLACEMENTS[command], cache)
        return not problem, problem
    if command == 'color.attribute_editor':
        from . import context_colors
        return context_colors.available(context, context_colors.EDITOR)
    if (command in {select_bones_entries.BONES, select_bones_entries.NAMES, 'display.joint_size',
                    'display.ik_handle_size', 'display.ik_joint_size'} and
            context.mode in {'POSE', 'EDIT_ARMATURE'}):
        from .adapter import bone_tool_context
        if not bone_tool_context(context):
            return False, _SELECTION_HINTS[command]
    elif command not in WINDOW_UI_COMMANDS and not menu_context(context):
        return False, 'Requires a supported modeling mode in a 3D View window'
    call = resolve(context, command)
    if call is None:
        reason = 'Unavailable in the current object or component mode'
        if context.mode == 'OBJECT' and command.startswith(('mesh.', 'normals.')):
            spec = SPECS.get(command)
            if spec and any('EDIT_MESH' in item.modes for item in spec.calls):
                reason = 'Enter Mesh Edit Mode and select the required components'
        return False, _SELECTION_HINTS.get(command, reason)
    if command not in WINDOW_UI_COMMANDS and (not context.scene or not context.scene.is_editable):
        return False, 'Requires an editable scene'
    if command.startswith('mesh.history_'):
        from . import construction_history
        if not invoke or not construction_history.action_state(context, command.removeprefix('mesh.history_')):
            return False, 'Check the current history step and select the required components on one static mesh'
    if command == 'snap.quad_references' and (
            not invoke or not hasattr(context.space_data, 'axismeld_quad_reference_count')):
        return False, 'Requires an available Maya viewport'
    if command.startswith('mesh.create_'):
        from . import primitive_workflow
        if primitive_workflow.uses_placement(command, context, invoke=invoke):
            return primitive_workflow.available(context, command)
    if command in {'display.object_color_preview', 'display.restore_material_color'}:
        selected = context.selected_objects
        if selected or command == 'display.object_color_preview':
            if not any(obj.type == 'MESH' and obj.display_type not in {'BOUNDS', 'WIRE'} for obj in selected):
                if command == 'display.object_color_preview' or not any(obj.type == 'MESH' for obj in selected):
                    return False, _SELECTION_HINTS[command]
    if command in VERTEX_PRELIGHT:
        if context.scene.render.engine != 'CYCLES':
            return False, 'Vertex prelight requires Cycles. The render engine will not switch automatically.'
        if (context.window_manager.is_interface_locked or context.screen.is_animation_playing or
                bpy.app.is_job_running('RENDER') or bpy.app.is_job_running('OBJECT_BAKE')):
            return False, 'Stop playback and wait for the current render or bake to finish'
    if command.startswith(('surface.create_', 'curve.create_nurbs_')):
        from . import nurbs_primitives
        shape = nurbs_primitives.placement(context, command)
        if shape and not nurbs_primitives.can_place(context, shape):
            return False, 'Native primitive creation is unavailable in this context'
    if call.operator in {'view3d.axismeld_polygon_guides', 'view3d.axismeld_polygon_display_preferences'}:
        from . import polygon_display, polygon_preferences
        if call.operator == 'view3d.axismeld_polygon_guides':
            ok = polygon_display.allowed(context, command)
        else:
            ok = polygon_preferences.available(context, command)
        if ok:
            return True, ''
        return False, polygon_display.unavailable_reason(context, command)
    if call.operator == 'curve.axismeld_curve_length_lock':
        from . import curve_length_lock
        return _cached(cache, ('curve_length_lock', command),
                       lambda: curve_length_lock.available(context, dict(call.kwargs)['action']))
    if call.operator == 'object.axismeld_object_cleanup':
        from .object_cleanup import can_start
        if _cached(cache, ('predicate', can_start), lambda: can_start(context, cache=cache)):
            return True, ''
        return False, 'Use a single complete local mesh without hidden components'
    if call.operator == 'object.axismeld_object_modeling_action' and command in _OBJECT_CONVERSIONS:
        from .object_modeling_hotbox import snapshot_targets
        from .object_modeling_ops import surface_available
        if command == 'mesh.extrude_region' and not invoke:
            return False, 'Use the interactive Extrude dialog on one open mesh'
        return surface_available(context, _OBJECT_CONVERSIONS[command], snapshot_targets(context, cache))
    if call.operator == 'mesh.axismeld_paint_color_attribute':
        from . import context_paint
        ok, reason = _cached(cache, 'paint_color_attribute',
                             lambda: context_paint.available(context, cache=cache))
        if ok and command.endswith('.options'):
            from . import property_navigation
            return property_navigation.menu_panel(context, 'TOOL', hotbox=True)
        return ok, reason
    if call.operator == 'object.axismeld_paint_membership':
        from . import paint_membership
        return _cached(cache, ('paint_membership', command),
                       lambda: paint_membership.available(context, command.endswith('.options')))
    if call.operator in {'object.axismeld_jiggle_cache', 'object.axismeld_jiggle_cache_range'}:
        from . import jiggle_cache
        return _cached(cache, ('jiggle_cache', command), lambda: jiggle_cache.available(context, command))
    if command in muscle_entries.BACKENDS:
        from . import muscle_keepout
        from . import muscle_bind
        from . import muscle_selection
        from . import muscle_stretch
        from . import muscle_history
        from . import muscle_displace
        from . import muscle_direction
        from . import muscle_cache
        from . import muscle_collision
        from . import muscle_shader
        from . import muscle_smooth_attach
        from . import muscle_master
        from . import muscle_rest
        from . import muscle_shapes
        from . import muscle_multi
        from . import muscle_skin
        from . import muscle_relative
        from . import muscle_fat
        from . import muscle_unlink
        from . import muscle_repair
        from . import muscle_creator
        from . import muscle_attach, muscle_capsule, muscle_spline, muscle_weight
        module = {
            'muscle_keepout': muscle_keepout,
            'muscle_bind': muscle_bind,
            'muscle_selection': muscle_selection,
            'muscle_stretch': muscle_stretch,
            'muscle_history': muscle_history,
            'muscle_displace': muscle_displace,
            'muscle_direction': muscle_direction,
            'muscle_cache': muscle_cache,
            'muscle_collision': muscle_collision,
            'muscle_shader': muscle_shader,
            'muscle_smooth_attach': muscle_smooth_attach,
            'muscle_master': muscle_master,
            'muscle_rest': muscle_rest,
            'muscle_shapes': muscle_shapes,
            'muscle_multi': muscle_multi,
            'muscle_skin': muscle_skin,
            'muscle_relative': muscle_relative,
            'muscle_fat': muscle_fat,
            'muscle_unlink': muscle_unlink,
            'muscle_repair': muscle_repair,
            'muscle_creator': muscle_creator,
            'muscle_attach': muscle_attach,
            'muscle_capsule': muscle_capsule,
            'muscle_spline': muscle_spline,
            'muscle_weight': muscle_weight,
        }[muscle_entries.BACKENDS[command]]
        return _cached(cache, ('muscle', command), lambda: module.available(context, command))
    if command in asset_control_entries.BACKENDS:
        from . import asset_controls, asset_fields, asset_locks, asset_nodes, asset_templates
        backends = {'asset_controls': asset_controls, 'asset_fields': asset_fields, 'asset_locks': asset_locks,
                    'asset_nodes': asset_nodes, 'asset_templates': asset_templates}
        module = backends[asset_control_entries.BACKENDS[command]]
        return _cached(cache, ('asset_controls', command), lambda: module.available(context, command))
    if call.operator == 'object.axismeld_wrinkle':
        from . import wrinkle
        return _cached(cache, ('wrinkle', command), lambda: wrinkle.available(context, command))
    if call.operator == 'object.axismeld_simulation_view':
        from . import simulation_view
        return _cached(cache, ('simulation_view', command), lambda: simulation_view.available(context, command))
    if call.operator == 'anim.axismeld_expression_view':
        from . import expression_view
        return _cached(cache, ('expression_view', command), lambda: expression_view.available(context, command))
    if call.operator == 'grease_pencil.axismeld_stroke_path':
        from . import stroke_path
        return _cached(cache, ('stroke_path', command), lambda: stroke_path.available(context, command))
    if call.operator == 'object.axismeld_rigid_view':
        from . import rigid_view
        return _cached(cache, ('rigid_view', command), lambda: rigid_view.available(context, command))
    if call.operator == 'grease_pencil.axismeld_stroke_preview':
        from . import stroke_preview
        return _cached(cache, ('stroke_preview', command), lambda: stroke_preview.available(context, command))
    if call.operator == 'grease_pencil.axismeld_ink_tubes':
        from . import ink_tubes
        return _cached(cache, ('ink_tubes', command), lambda: ink_tubes.available(context, command))
    if call.operator == 'paint.axismeld_paint_spheres':
        from . import script_paint
        return _cached(cache, ('paint_spheres', command), lambda: script_paint.available(context, command))
    if call.operator == 'object.axismeld_ml_deformer':
        from . import ml_samples
        return _cached(cache, 'ml_deformer', lambda: ml_samples.available(context))
    if call.operator == 'anim.axismeld_animation_snapshots':
        from . import animation_snapshots
        return _cached(cache, ('animation_snapshots', command), lambda: animation_snapshots.available(context, command))
    if call.operator == 'object.axismeld_sculpt_cast':
        from . import sculpt_cast
        return _cached(cache, ('sculpt_cast', command), lambda: sculpt_cast.available(context, command))
    if call.operator == 'object.axismeld_constraint_mute':
        from . import constraint_mute
        return _cached(cache, ('constraint_mute', command), lambda: constraint_mute.available(context, command))
    if call.operator == 'object.axismeld_prune_bound_weights':
        from . import prune_groups
        return _cached(cache, ('prune_groups', command), lambda: prune_groups.available(context, command))
    if call.operator == 'object.axismeld_hair_mesh':
        from . import hair_mesh
        return _cached(cache, ('hair_mesh', command), lambda: hair_mesh.available(context, command))
    if call.operator == 'object.axismeld_point_mesh':
        from . import point_mesh
        return _cached(cache, ('point_mesh', command), lambda: point_mesh.available(context, command))
    if call.operator == 'object.axismeld_jiggle':
        from . import jiggle
        return _cached(cache, ('jiggle', command), lambda: jiggle.available(context, command))
    if call.operator == 'object.axismeld_deformer_paint':
        from . import deformer_paint
        return _cached(cache, ('deformer_paint', command), lambda: deformer_paint.available(context, command))
    if call.operator == 'object.axismeld_paint_transfer_attributes':
        from . import transfer_weight_paint
        return transfer_weight_paint.available(context, options=command.endswith('.options'))
    if context.mode == 'EDIT_MESH' and command in {'tool.mesh_crease', 'tool.mesh_connect', 'tool.mesh_target_weld'}:
        from .modeling_tool_entries import LAYOUT_HINT, maya_tools_visible
        if context.preferences.view.use_axismeld_blender_ui or (command == 'tool.mesh_crease' and
                                                               not maya_tools_visible(context)):
            return False, LAYOUT_HINT
    if call.operator == 'mesh.axismeld_mesh_tool_settings':
        from . import modeling_tool_settings
        return modeling_tool_settings.available(context, command, cache=cache)
    if context.mode == 'OBJECT' and command in shelf_mesh_entry.MENU_TOOLS:
        return shelf_mesh_entry.menu_available(context, command, cache)
    if command in _OBJECT_ENTRY_TOOLS:
        if context.mode == 'OBJECT':
            from .object_modeling_hotbox import snapshot_targets, tool_available
            return tool_available(dict(call.kwargs)['command'], snapshot_targets(context, cache), context=context)
        if command == 'tool.mesh_poly_build':
            from .modeling_tool_entries import QUAD_HINT, quad_target
            from .object_modeling_hotbox import quad_edit_reason
            editing = tuple(context.objects_in_mode)
            if not quad_target(editing):
                return False, QUAD_HINT
            reason = quad_edit_reason(context, editing)
            if reason:
                return False, reason
    if call.operator in {'object.axismeld_object_modeling_tool', 'mesh.axismeld_edit_target_weld'}:
        from . import object_modeling_ops
        if (object_modeling_ops.entry_available(context, command, preview=panel_preview)
                and operation(call).poll()):
            return True, ''
        return False, (_SELECTION_HINTS[command] if command == 'tool.mesh_target_weld'
                       else 'Select a single local mesh outside Local View')
    spec = SPECS[command]
    if panel_preview and context.mode == 'EDIT_MESH' and cache is not None and 'mesh_selection' not in cache:
        # A persistent sidebar redraw should not scan every element on every mouse move.
        cache['mesh_selection'] = [(ob.data.total_vert_sel, ob.data.total_edge_sel, ob.data.total_face_sel)
                                   for ob in context.objects_in_mode_unique_data
                                   if ob.type == 'MESH' and ob.is_editable and ob.data.is_editable]
    if not _requirement(context, spec.requires, cache):
        reason = 'Select eligible editable targets or components for this operation'
        if command.startswith(('mesh.', 'normals.')):
            reason = _MESH_REQUIREMENTS.get(spec.requires, reason)
        return False, _SELECTION_HINTS.get(command, reason)
    for module in _modules():
        if panel_preview and command in {'mesh.bridge', 'mesh.connect_path', 'mesh.connect_pairs'}:
            break  # Count here. Check connectivity and hidden geometry when clicked.
        predicate = getattr(module, 'COMMAND_POLLS', {}).get(command)
        if predicate is None:
            continue

        def check():
            if predicate in getattr(module, 'SNAPSHOT_POLLS', ()):
                return predicate(context, cache=cache)
            return predicate(context)

        if not _cached(cache, ('predicate', predicate), check):
            return False, _SELECTION_HINTS.get(command, 'Select the required editable source and target objects')
    try:
        if not operation(call).poll():
            return False, _SELECTION_HINTS.get(command, 'Native operation requires a valid target or selection')
    except (AttributeError, RuntimeError):
        return False, 'Native operation is unavailable'
    return True, ''


def _modules():
    from . import modeling_common_ops, modeling_mesh_ops, modeling_shapes_ops
    return modeling_common_ops, modeling_mesh_ops, modeling_shapes_ops


def command_state(context, command):
    if command.removesuffix('.options') in _CAD_PREVIOUS:
        return None
    for module in _modules():
        reader = getattr(module, 'command_state', None)
        if reader is not None:
            state = reader(context, command)
            if state is not None:
                return state
    return None


def run(context, command, *, invoke=True):
    command = _mode_command(context, command)
    if command.removesuffix('.options') in _CAD_PREVIOUS:
        if not available(context, command, invoke=invoke)[0]:
            return {'CANCELLED'}
        result = bpy.ops.curve.axismeld_cad_replacement('INVOKE_REGION_WIN', command=command)
        return {'FINISHED'} if 'INTERFACE' in result else result
    if not invoke and (command in VERTEX_BAKE or command in {
            'color.key_selected', 'modify.paint_color_attribute', 'modify.paint_color_attribute.options'}):
        return {'CANCELLED'}
    if command == 'color.attribute_editor':
        from . import context_colors
        return context_colors.run(context, context_colors.EDITOR) if invoke else {'CANCELLED'}
    valid, reason = available(context, command, invoke=invoke)
    if not valid:
        raise ValueError(reason)
    if command.startswith('mesh.create_'):
        from . import primitive_workflow
        if primitive_workflow.uses_placement(command, context, invoke=invoke):
            return primitive_workflow.start(context, command)
    if not invoke and command in CAMERA_CLEAR:
        return {'CANCELLED'}
    if not invoke and (command in asset_control_entries.BACKENDS or command in muscle_entries.BACKENDS):
        return {'CANCELLED'}
    if not invoke and command in {'asset.choose_current', 'asset.select_contents',
                                  'asset.add_members', 'asset.add_members.options',
                                  'asset.remove_members', 'asset.remove_members.options',
                                  'object.create_asset', 'object.create_asset.options',
                                  'object.create_asset_with_transform', 'object.create_asset_with_transform.options',
                                  'object.assembly_definition', 'object.assembly_reference', 'display.joint_size',
                                  'display.ik_handle_size', 'display.ik_joint_size',
                                  'object.create_annotation', 'transform.reset_d_pivot', 'color.link_preview'}:
        return {'CANCELLED'}
    if not invoke and (command.startswith('deform.paint_') or command in {
            'modify.paint_spheres', 'modify.paint_spheres.options',
            'deform.ml_deformer', 'deform.ml_deformer.options',
            'deform.wrinkle', 'deform.wrinkle.options',
            'modify.nucleuses', 'modify.nrigids', 'modify.nparticles', 'modify.fluids', 'modify.ncloths', 'modify.particles',
            'modify.expressions',
            'display.hide_stroke_control_curves',
            'display.hide_stroke_path_curves',
            'display.show_stroke_control_curves',
            'display.show_stroke_path_curves',
            'modify.rigid_bodies',
            'modify.dynamic_constraints',
            'display.stroke_display_quality.0',
            'display.stroke_display_quality.25',
            'display.stroke_display_quality.50',
            'display.stroke_display_quality.75',
            'display.stroke_display_quality.100',
            'display.stroke_display_quality.custom',
            'display.paint_effects_mesh_display',
            'modify.snapshots',
            'modify.constraints', 'modify.ik_solvers', 'deform.sculpt', 'deform.sculpt.options',
            'deform.prune_cluster', 'deform.prune_lattice', 'deform.prune_sculpt', 'deform.prune_wire',
            'deform.pose_correction', 'deform.pose_interpolator', 'deform.pose_interpolator.options',
            'deform.jiggle_cache', 'deform.jiggle_cache.options', 'deform.jiggle_cache_attributes',
            'deform.jiggle', 'deform.jiggle.options'}):
        return {'CANCELLED'}
    if not invoke and (command == 'snap.quad_references' or command.startswith('mesh.history_')):
        return {'CANCELLED'}
    if not invoke and command in {'mesh.smart_extrude', 'mesh.smart_bevel',
                                  'mesh.smart_bevel_sharp', 'mesh.smart_bevel_angle',
                                  'mesh.create_crease_set', 'mesh.crease_set_weight', 'mesh.paint_reduce_weights',
                                  'mesh.paint_transfer_attributes',
                                  'mesh.mirror_smooth_proxy', 'mesh.unmirror_smooth_proxy',
                                  'mesh.unmirror_smooth_proxy.options'}:
        return {'CANCELLED'}
    if not invoke and (command in DIALOGS or command in {'display.custom_polygon', 'curve.project_mesh',
                                                         'mesh.wedge_face', 'mesh.subdiv_hole_copy',
                                                         'mesh.cleanup_selection', 'mesh.transform_components',
                                                         'mesh.object_unsmooth', 'mesh.split_projected_copy'}):
        return {'CANCELLED'}
    if command.startswith(('surface.create_', 'curve.create_nurbs_')):
        from . import nurbs_primitives
        shape = nurbs_primitives.placement(context, command)
        if shape:
            from .primitive_workflow import modal_state, placement_args
            if not invoke or modal_state(context) != 'READY':
                return {'CANCELLED'}
            repeat = not nurbs_primitives.SETTINGS[nurbs_primitives.EXIT_AFTER]
            placement = placement_args(shape)
            if not placement:
                if shape in nurbs_primitives.PLANAR | {'TORUS'}:
                    return {'CANCELLED'}
                placement = {'primitive_type': shape}
            return bpy.ops.view3d.interactive_add('INVOKE_DEFAULT', True, wait_for_input=True,
                                                   axismeld_nurbs='REPEAT' if repeat else 'ONCE',
                                                   **placement)
    if not invoke and command in {'display.nurbs_custom_smoothness', 'selection.object_partition', 'selection.vertex_face_pick', 'selection.vertex_face_convert',
                                  'surface.edit_handles', 'surface.break_tangent', 'surface.smooth_tangent',
                                  'surface.project_curve', 'surface.circular_fillet', 'surface.freeform_fillet',
                                  'surface.round_seam', 'surface.fillet_blend', 'surface.sculpt_mesh_copy',
                                  'surface.trim', 'surface.untrim', 'curve.offset_on_surface', 'curve.extend_on_surface',
                                  'deform.import_weights', 'deform.export_weights',
                                  'modify.pause_modifiers', 'modify.resume_modifiers',
                                  'surface.from_subdiv', 'surface.from_subdiv.options',
                                  'deform.wrap_add_influence', 'deform.wrap_remove_influence',
                                  'deform.shrinkwrap_inner', 'deform.shrinkwrap_inner_clear',
                                  'deform.rigid_translation_copy', 'deform.wire_parent',
                                  'deform.shape_mask_groups', 'deform.bake_topology_targets',
                                  'deform.wire_falloff', 'deform.wire_falloff.options',
                                  'deform.tension_copy', 'deform.tension_copy.options', 'surface.evaluate_stitch',
                                  'deform.wire_holder', 'deform.wire_holder.options',
                                  'selection.curve_point', 'selection.edit_point', 'selection.surface_point',
                                  'selection.isoparm', 'display.hide_position_markers', 'display.show_position_markers',
                                  'deform.add_tweak', 'surface.subdiv_copy', 'surface.subdiv_copy.options',
                                  'measure.parameter', 'measure.arc_length', 'deform.point_on_curve',
                                  'deform.shape_key_swap', 'deform.wire_reference', 'deform.wire_reset',
                                  'deform.wire_detach', 'display.custom_nurbs', 'display.hide_subdiv_previews',
                                  'display.show_subdiv_previews',
                                  'normals.store_free', 'normals.clear_free',
                                  'curve.ep_curve', 'curve.two_point_arc', 'curve.three_point_arc',
                                  'surface.choose_open_close', 'selection.similar', 'mesh.remesh_surface',
                                  'mesh.retopologize_copy', 'mesh.reorder_vertices', 'mesh.transfer_vertex_order',
                                  'mesh.arrange_vertices', 'mesh.match_vertex_pairs',
                                  'mesh.remesh_faces',
                                  'object.smooth_preview_mesh', 'object.subdiv_to_polygons',
                                  'object.texture_to_geometry', 'object.create_illustrator',
                                  'object.create_ambient_light', 'object.create_ambient_light.options',
                                  'object.create_volume_light.options', 'object.fluid_to_polygons',
                                  'object.hair_to_polygons', 'object.hair_to_polygons.options',
                                  'object.nparticle_to_polygons',
                                  'object.type_to_curves', 'object.displacement_to_polygons',
                                  'object.displacement_to_polygons_with_history',
                                  'display.show_grease_pencil_objects', 'display.show_ik_targets',
                                  'display.show_kinematics', 'display.show_sphere_cast_controls',
                                  'display.show_skin_rigs', 'display.show_bone_controls',
                                  'display.show_texture_controls',
                                  'curve.nurbs_weight', 'surface.nurbs_weight',
                                  'curve.fit_bspline', 'transform.align_tool', 'snap.together',
                                  'snap.point_to_point', 'snap.two_points', 'snap.three_points',
                                  'transform.match_pivots', 'transform.bake_pivot',
                                  'display.show_hook_controls', 'display.show_nonlinear_controls',
                                  'display.show_deformer_controls',
                                  'display.show_fluid_domains', 'display.show_cloth_objects', 'display.show_hair_curves',
                                  'display.show_rigid_constraints', 'display.show_particle_emitters',
                                  'display.show_attached_hair',
                                  'display.show_collision_meshes',
                                  'modify.search_replace_names', 'modify.prefix_hierarchy_names'}:
        # These commands require a choice from a native popup.
        return {'CANCELLED'}
    call = resolve(context, command)
    kwargs = dict(call.kwargs)
    if command == 'mesh.merge_distance':
        from .merge_options import problem
        if reason := problem(context, kwargs['threshold']):
            raise ValueError(reason)
    if command in {'mesh.merge_distance', 'mesh.connect_path', 'mesh.connect_pairs', 'mesh.connect_components'}:
        from .edit_session import safe_indices
        if not safe_indices(context, merge=command == 'mesh.merge_distance'):
            return {'CANCELLED'}
    if command == 'display.restore_material_color':
        kwargs['clear_all'] = not context.selected_objects
    if command == 'modify.search_replace_names':
        # An explicit empty list clears previous global actions. Blender's own invoke()
        # adds one fresh BatchRenameAction, whose first enum item is REPLACE.
        kwargs['actions'] = []
    conversion_domains = {'selection.convert_vert': 0, 'selection.convert_edge': 1,
                          'selection.convert_face': 2}
    if command in conversion_domains:
        # Blender's Ctrl-expand contracts when moving down a component domain. Maya
        # conversion keeps the source components' constituent vertices/edges instead.
        # Match native mixed-mode precedence: its highest enabled source domain wins.
        source = max(index for index, selected in enumerate(context.tool_settings.mesh_select_mode) if selected)
        kwargs['use_expand'] = conversion_domains[command] > source
    # A running child owns its modal handler. Never turn its start into successful Recent history.
    # Delete normally executes immediately. A local viewport may need to confirm
    # affected faces beyond its isolated scope, even with zero outside selection.
    check_scope = (command == 'edit.delete' and context.mode == 'EDIT_MESH' and
                   getattr(context.space_data, 'local_view', None) is not None)
    interactive = invoke and (call.invoke or check_scope)
    vertex_paint = command == 'color.paint_mode' and context.mode == 'OBJECT'
    result = operation(call)('INVOKE_DEFAULT' if interactive else 'EXEC_DEFAULT', call.undo, **kwargs)
    if vertex_paint and 'FINISHED' in result and context.mode == 'PAINT_VERTEX':
        from . import paint_return
        paint_return.remember(context)
    return result
