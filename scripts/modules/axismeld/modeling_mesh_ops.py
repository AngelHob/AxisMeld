# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounded mesh operations. Only these fixed properties/targets can be changed."""
import math
from array import array
from hashlib import blake2b

import bpy
import bmesh
from bpy.props import BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty, StringProperty
from bpy.types import Operator
from mathutils import Color
from . import bridge_faces, empty_poly_build, object_cleanup, object_retopology, object_unsmooth
from . import split_projected_copy
from . import nurbs_control
from . import subdiv_components, subdiv_smoothness, subdiv_visibility
from . import connect_tool, create_polygon_options, transform_components, wedge_face

from . import boolean_copy_options, boolean_options, combine_options, connect_options, extrude_options
from . import color_set_options, face_output_options, mesh_display_tools, mesh_transfer_options, modifier_options
from . import merge_options, mesh_parameters, normal_options, polygon_display, polygon_preferences
from . import smooth_display, smooth_proxy, surface_display
from . import color_link, color_preview, face_material_clipboard
from . import point_motion, vertex_bake_ui, vertex_keys, vertex_prelight
from . import primitive_workflow
from .modeling_mesh import MESH_TOOL_IDS
from .pick_walk import MESH_OT_axismeld_pick_walk_loop
from .make_hole_copy import MESH_OT_axismeld_m3_make_hole_copy
from . import crease_sets, crease_tool, ordered_vertices, reorder_vertices, subdiv_hole, transfer_vertex_order
from . import mesh_conform, mesh_flip, paint_reduce_weights, paint_return, smart_bevel, smart_extrude
from . import transfer_weight_paint
from . import cleanup_selection, connect_edges, explicit_normals, polygon_filter, transfer_attributes, vertex_normal


def _editable_mesh(context, modes=('OBJECT',)):
    obj = context.object
    return bool(context.mode in modes and context.scene and context.scene.is_editable and obj and
                obj.type == 'MESH' and obj.is_editable and obj.data.is_editable and
                obj.select_get() and obj.visible_get(view_layer=context.view_layer))


def _boolean_targets(context):
    if not _editable_mesh(context):
        return None
    selected = tuple(context.selected_objects)
    if len(selected) != 2 or context.object not in selected:
        return None
    if not all(obj.type == 'MESH' and obj.is_editable and obj.data.is_editable and
               obj.visible_get(view_layer=context.view_layer) and len(obj.data.polygons) and
               abs(obj.matrix_world.determinant()) > 1e-12 for obj in selected):
        return None
    return context.object, next(obj for obj in selected if obj != context.object)


def _depends_on(obj, target, visited=None):
    visited = set() if visited is None else visited
    if obj == target:
        return True
    if obj in visited:
        return False
    visited.add(obj)
    dependencies = [obj.parent] if obj.parent else []
    for owner in (*obj.modifiers, *obj.constraints):
        for prop in owner.bl_rna.properties:
            if prop.type == 'POINTER' and prop.fixed_type.identifier == 'Object':
                dependency = getattr(owner, prop.identifier, None)
                if dependency is not None:
                    dependencies.append(dependency)
        if owner.type == 'BOOLEAN' and getattr(owner, 'operand_type', '') == 'COLLECTION' and owner.collection:
            dependencies.extend(owner.collection.all_objects)
    return any(_depends_on(dependency, target, visited) for dependency in dependencies)


def _evaluated_mesh(context, obj, *, allow_empty=False):
    context.view_layer.update()
    evaluated = obj.evaluated_get(context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        if mesh is None or (not allow_empty and not mesh.vertices):
            raise ValueError('The configured modifier produced no mesh geometry')
        if any(not math.isfinite(coordinate) for vertex in mesh.vertices for coordinate in vertex.co):
            raise ValueError('The configured modifier produced non-finite geometry')
    finally:
        evaluated.to_mesh_clear()


class OBJECT_OT_axismeld_m3_mesh_boolean(Operator):
    bl_idname = 'object.axismeld_m3_mesh_boolean'
    bl_label = 'Mesh Boolean'
    bl_options = {'REGISTER', 'UNDO'}

    operation: EnumProperty(items=[(value, label, '') for value, label in
                                  (('UNION', 'Union'), ('DIFFERENCE', 'Difference'),
                                   ('INTERSECT', 'Intersection'))], default='DIFFERENCE')
    reverse: BoolProperty(name='Other Minus Active', default=False)

    @classmethod
    def poll(cls, context):
        return _boolean_targets(context) is not None

    def execute(self, context):
        targets = _boolean_targets(context)
        if targets is None:
            self.report({'WARNING'}, 'Select exactly two visible editable meshes with faces')
            return {'CANCELLED'}
        target, operand = targets[::-1] if self.reverse else targets
        if _depends_on(operand, target):
            self.report({'WARNING'}, 'Boolean operand already depends on its result object')
            return {'CANCELLED'}
        modifier = None
        try:
            modifier = target.modifiers.new('AxisMeld Boolean', 'BOOLEAN')
            modifier.operation = self.operation
            modifier.object = operand
            modifier.solver = 'EXACT'
            _evaluated_mesh(context, target, allow_empty=True)
        except Exception as error:
            if modifier is not None:
                target.modifiers.remove(modifier)
            context.view_layer.update()
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


# Fixed modifier presets, not an arbitrary modifier/RNA path supplied by a profile.
_MODIFIERS = {
    'decimate': ('DECIMATE', {'ratio': .5}),
    'remesh': ('REMESH', {'mode': 'VOXEL', 'voxel_size': .1}),
    'subsurf': ('SUBSURF', {'levels': 1, 'render_levels': 1}),
    'mirror': ('MIRROR', {'use_axis': (True, False, False), 'use_bisect_axis': (True, False, False),
                          'use_clip': True, 'use_mirror_merge': True}),
    'array': ('ARRAY', {'count': 2, 'relative_offset_displace': (1.0, 0.0, 0.0)}),
    'solidify': ('SOLIDIFY', {'thickness': .1}),
    'wireframe': ('WIREFRAME', {'thickness': .02}),
    'weld': ('WELD', {'merge_threshold': .0001}),
    'skin': ('SKIN', {}),
    'build': ('BUILD', {'frame_duration': 1.0}),
    'weighted_normal': ('WEIGHTED_NORMAL', {'keep_sharp': True, 'weight': 50}),
    'normal_edit': ('NORMAL_EDIT', {'mode': 'DIRECTIONAL', 'offset': (0.0, 0.0, 1.0)}),
}


class _MeshModifier(Operator):
    bl_options = {'REGISTER', 'UNDO'}
    modifier_key = ''

    @classmethod
    def poll(cls, context):
        if not _editable_mesh(context) or not context.object.data.vertices:
            return False
        mesh = context.object.data
        if cls.modifier_key == 'skin':
            return bool(mesh.edges) and not mesh.polygons and mesh.users == 1
        return bool(mesh.polygons)

    def execute(self, context):
        if not type(self).poll(context):
            self.report({'WARNING'}, 'Active mesh does not meet this modifier input requirements')
            return {'CANCELLED'}
        obj = context.object
        kind, properties = _MODIFIERS[self.modifier_key]
        modifier = None
        had_skin = bool(obj.data.skin_vertices)
        try:
            modifier = obj.modifiers.new('AxisMeld ' + self.modifier_key.replace('_', ' ').title(), kind)
            for attribute, value in properties.items():
                setattr(modifier, attribute, value)
            if kind == 'BUILD':
                modifier.frame_start = context.scene.frame_current - .5
            if kind == 'SKIN' and not obj.data.skin_vertices:
                # Native modifier creation owns the required skin-vertex layer.
                obj.modifiers.remove(modifier)
                modifier = None
                with context.temp_override(object=obj, active_object=obj,
                                           selected_objects=[obj], selected_editable_objects=[obj]):
                    result = bpy.ops.object.modifier_add('EXEC_DEFAULT', False, type='SKIN')
                if result != {'FINISHED'}:
                    raise ValueError('Native Skin modifier setup failed')
                modifier = obj.modifiers[-1]
            _evaluated_mesh(context, obj)
        except Exception as error:
            if modifier is not None:
                obj.modifiers.remove(modifier)
            if kind == 'SKIN' and not had_skin and obj.data.skin_vertices:
                with context.temp_override(object=obj, active_object=obj):
                    bpy.ops.mesh.customdata_skin_clear('EXEC_DEFAULT', False)
            context.view_layer.update()
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


_modifier_classes = tuple(type('OBJECT_OT_axismeld_m3_mesh_modifier_' + name, (_MeshModifier,), {
    'bl_idname': 'object.axismeld_m3_mesh_modifier_' + name,
    'bl_label': 'Mesh ' + name.replace('_', ' ').title() + ' Modifier',
    'modifier_key': name,
}) for name in _MODIFIERS)


_OVERLAYS = {
    'display.vertex_normals': 'show_vertex_normals',
    'display.split_normals': 'show_split_normals',
    'display.face_normals': 'show_face_normals',
    'display.edge_length': 'show_extra_edge_length',
    'display.edge_angle': 'show_extra_edge_angle',
    'display.face_area': 'show_extra_face_area',
    'display.face_angle': 'show_extra_face_angle',
    'display.crease_marks': 'show_edge_crease',
    'display.sharp_edges': 'show_edge_sharp',
    'display.face_centers': 'show_face_center',
    'display.component_indices': 'show_extra_indices',
    'display.vertex_dots': 'show_vertex_dots',
}


def _view(context):
    return bool(context.area and context.area.type == 'VIEW_3D' and context.space_data and
                context.space_data.type == 'VIEW_3D')


class VIEW3D_OT_axismeld_m3_mesh_overlay(Operator):
    bl_idname = 'view3d.axismeld_m3_mesh_overlay'
    bl_label = 'Mesh Viewport Overlay'
    bl_options = {'INTERNAL'}
    attribute: EnumProperty(items=[(name, name.replace('show_', '').replace('_', ' ').title(), '')
                                   for name in _OVERLAYS.values()])

    @classmethod
    def poll(cls, context):
        return _view(context)

    def execute(self, context):
        if self.attribute == 'show_edge_sharp' and polygon_display.in_maya(context):
            return bpy.ops.view3d.axismeld_polygon_guides(command='display.soft_hard_edges')
        if self.attribute == 'show_vertex_dots' and not _vertex_dots(context):
            return {'CANCELLED'}
        overlay = context.space_data.overlay
        setattr(overlay, self.attribute, not getattr(overlay, self.attribute))
        return {'FINISHED'}


def _surface_snapshot(context, *, suggest=False):
    obj = context.active_object
    mesh = obj.data
    n = len(mesh.vertices)
    faces = len(mesh.polygons)
    loops = len(mesh.loops)
    tris = loops - 2 * faces
    if (n > 50000 or len(mesh.edges) > 240000 or faces > 80000 or loops > 240000 or
            not 0 < tris <= 80000):
        return None, None

    # The popup may outlive a change to the source mesh. Hash only geometry, never
    # custom data. Recheck transform, layer collection and selection on confirm.
    digest = blake2b(digest_size=16)
    coords = array('f', [0.0]) * (3 * n)
    mesh.vertices.foreach_get('co', coords)
    digest.update(coords)
    for items, prop, width in ((mesh.edges, 'vertices', 2), (mesh.loops, 'vertex_index', 1),
                               (mesh.polygons, 'loop_start', 1)):
        values = array('i', [0]) * (width * len(items))
        items.foreach_get(prop, values)
        digest.update(values)
    state = (obj.session_uid, mesh.session_uid, context.collection.session_uid,
             context.view_layer.active_layer_collection.as_pointer(),
             tuple(map(tuple, obj.matrix_world)), n, len(mesh.edges), loops, faces, digest.digest())
    if not suggest:
        return state, None

    # Include hidden triangulation diagonals. Bound the suggested refinement
    # using the same edge scale as the native remesher, even on mixed densities.
    indices = array('i', [0]) * (3 * tris)
    mesh.loop_triangles.foreach_get('vertices', indices)
    points = list(zip(coords[::3], coords[1::3], coords[2::3]))
    longest = total = 0.0
    for i in range(0, len(indices), 3):
        a, b, c = (points[indices[i + j]] for j in range(3))
        sides = math.dist(a, b), math.dist(b, c), math.dist(c, a)
        longest = max(longest, *sides)
        total += sum(d * d for d in sides)
    length = max(longest / 6, math.sqrt(total / (3 * max(tris, 120))))
    return state, length if math.isfinite(length) and length > 0 else None


class MESH_OT_axismeld_m3_remesh_surface(Operator):
    bl_idname = 'mesh.axismeld_m3_remesh_surface'
    bl_label = 'Remesh Surface as Wire Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    target_length: FloatProperty(name='Target Edge Length (Local)', subtype='DISTANCE',
                                 min=0.0, precision=5, default=0.1)
    iterations: IntProperty(name='Iterations', min=1, max=5, default=3, options={'SKIP_SAVE'})
    show_options: BoolProperty(default=True, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _view(context) and not bpy.app.background and bpy.ops.mesh.axismeld_uniform_copy.poll()

    def invoke(self, context, _event):
        from . import menubar_runtime as runtime

        self._source = runtime.source_token(context)
        self._state, length = _surface_snapshot(context, suggest=True)
        if not self._source or length is None:
            self.report({'WARNING'}, 'Use a valid surface with up to 50,000 vertices and 80,000 triangles')
            return {'CANCELLED'}
        self.target_length = length
        return context.window_manager.invoke_props_dialog(self, width=395)

    def draw(self, _context):
        layout = self.layout
        layout.prop(self, 'target_length')
        if self.show_options:
            layout.prop(self, 'iterations')
        layout.label(text='Creates a separate wire mesh, excluded from rendering.', icon='INFO')
        layout.label(text='Keeps the original. No UVs, materials or attributes are copied.')

    def execute(self, context):
        from . import menubar_runtime as runtime

        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if source is None or not math.isfinite(self.target_length) or self.target_length <= 0:
            return {'CANCELLED'}
        with runtime._override(source):
            if not self.poll(context) or _surface_snapshot(context)[0] != self._state:
                self.report({'WARNING'}, 'Surface or destination changed. Open Remesh again.')
                return {'CANCELLED'}
            return bpy.ops.mesh.axismeld_uniform_copy(
                'EXEC_DEFAULT', False, target_length=self.target_length, iterations=self.iterations)


def _patch_snapshot(context):
    obj = context.edit_object
    if not obj or len(context.objects_in_mode) != 1 or not context.collection:
        return None, None
    mesh = obj.data
    if not 0 < mesh.total_face_sel <= 80000:
        return None, None
    bm = bmesh.from_edit_mesh(mesh)
    digest = blake2b(digest_size=24)
    ids = {}
    tris = 0
    longest = total = 0.0
    for ordinal, face in enumerate(bm.faces):
        if not face.select:
            continue
        count = len(face.verts)
        tris += count - 2
        if face.hide or not 3 <= count <= 256 or tris > 80000:
            return None, None
        digest.update(array('i', (ordinal, count)))
        lo = [math.inf] * 3
        hi = [-math.inf] * 3
        for vert in face.verts:
            index = ids.setdefault(vert, len(ids))
            if vert.hide or index >= 50000:
                return None, None
            digest.update(array('i', (index, vert.index)))
            co = tuple(vert.co)
            digest.update(array('f', co))
            for k, value in enumerate(co):
                if not math.isfinite(value):
                    return None, None
                lo[k] = min(lo[k], value)
                hi[k] = max(hi[k], value)
        # A per-face diagonal bounds even the internal tessellation edges.
        diagonal = math.dist(lo, hi)
        longest = max(longest, diagonal)
        total += diagonal * diagonal * (count - 2)
    length = max(longest / 6, math.sqrt(total / max(tris * 2, 120)))
    if not math.isfinite(length) or length <= 0:
        return None, None
    state = (obj.session_uid, mesh.session_uid, context.collection.session_uid,
             context.view_layer.active_layer_collection.as_pointer(),
             tuple(map(tuple, obj.matrix_world)), digest.digest())
    return state, length


class MESH_OT_axismeld_m3_remesh_faces(Operator):
    bl_idname = 'mesh.axismeld_m3_remesh_faces'
    bl_label = 'Remesh Selected Faces as Wire Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    target_length: FloatProperty(name='Target Edge Length (Local)', subtype='DISTANCE',
                                 min=0.0, precision=5, default=0.1, options={'SKIP_SAVE'})
    iterations: IntProperty(name='Iterations', min=1, max=5, default=3, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return (_view(context) and not bpy.app.background and context.mode == 'EDIT_MESH' and
                bpy.ops.mesh.axismeld_uniform_faces_copy.poll())

    def invoke(self, context, _event):
        from . import menubar_runtime as runtime

        self._source = runtime.source_token(context)
        self._state, length = _patch_snapshot(context)
        if not self._source or length is None:
            self.report({'WARNING'}, 'Select one visible patch on a single editable mesh')
            return {'CANCELLED'}
        self.target_length = length
        return context.window_manager.invoke_props_dialog(self, width=425)

    def draw(self, _context):
        layout = self.layout
        layout.prop(self, 'target_length')
        if self.show_options:
            layout.prop(self, 'iterations')
        layout.label(text='Boundary edges stay fixed. Only interior edges can adapt.')
        layout.label(text='Overlapping wire copy, excluded from rendering.')
        layout.label(text='No materials or attributes are copied.')

    def execute(self, context):
        from . import menubar_runtime as runtime

        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if source is None or not math.isfinite(self.target_length) or self.target_length <= 0:
            return {'CANCELLED'}
        with runtime._override(source):
            if not self.poll(context) or _patch_snapshot(context)[0] != self._state:
                self.report({'WARNING'}, 'Face selection or destination changed. Open Remesh again.')
                return {'CANCELLED'}
            return bpy.ops.mesh.axismeld_uniform_faces_copy(
                'EXEC_DEFAULT', False, target_length=self.target_length, iterations=self.iterations)


class _ThemeDimension:
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return (_view(context) and context.mode in {'OBJECT', 'EDIT_MESH'} and
                not bpy.app.background and bool(context.preferences.themes))

    def _state(self, theme):
        return theme.as_pointer(), theme.filepath, getattr(theme.view_3d, self.field)

    def invoke(self, context, _event):
        self._initial = self._state(context.preferences.themes[0])
        self.size = self._initial[2]
        return context.window_manager.invoke_props_dialog(
            self, width=400, title=self.bl_label, confirm_text='Apply to All 3D Views')

    def draw(self, context):
        self.layout.label(text='This theme preference affects all 3D views.', icon='INFO')
        self.layout.label(text='It may be saved automatically. Scene Undo does not restore it.')
        self.layout.prop(self, 'size')

    def execute(self, context):
        if not hasattr(self, '_initial') or not self.poll(context):
            return {'CANCELLED'}
        theme = context.preferences.themes[0]
        if self._state(theme) != self._initial:
            from .translations import iface
            self.report({'WARNING'}, iface(self.changed))
            return {'CANCELLED'}
        if self.size == self._initial[2]:
            return {'CANCELLED'}
        setattr(theme.view_3d, self.field, self.size)
        return {'FINISHED'}


class VIEW3D_OT_axismeld_m3_vertex_size(_ThemeDimension, Operator):
    bl_idname = 'view3d.axismeld_m3_vertex_size'
    bl_label = 'Vertex Size (Global Theme)'
    field = 'vertex_size'
    changed = 'Theme or vertex size changed. Reopen the dialog.'
    size: IntProperty(name='Vertex Size', subtype='PIXEL', min=1, max=32, default=1, options={'SKIP_SAVE'})


class VIEW3D_OT_axismeld_m3_edge_width(_ThemeDimension, Operator):
    bl_idname = 'view3d.axismeld_m3_edge_width'
    bl_label = 'Edge Width (Global Theme)'
    field = 'edge_width'
    changed = 'Theme or edge width changed. Reopen the dialog.'
    size: IntProperty(name='Edge Width', subtype='PIXEL', min=1, max=32, default=1, options={'SKIP_SAVE'})


class VIEW3D_OT_axismeld_m3_normal_length(Operator):
    bl_idname = 'view3d.axismeld_m3_normal_length'
    bl_label = 'Normal Display Length'
    bl_options = {'INTERNAL'}
    length: FloatProperty(name='Length', default=.1, min=.00001, max=100000)

    @classmethod
    def poll(cls, context):
        return _view(context)

    def invoke(self, context, _event):
        self.length = context.space_data.overlay.normals_length
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        context.space_data.overlay.normals_length = self.length
        return {'FINISHED'}


def _edit_overlay(context):
    return _view(context) and _editable_mesh(context, ('EDIT_MESH',))


def _vertex_dots(context):
    if not _edit_overlay(context):
        return False
    overlay = context.space_data.overlay
    if not hasattr(overlay, 'show_vertex_dots') or not overlay.show_overlays:
        return False
    vertex, edge, face = context.tool_settings.mesh_select_mode
    return not vertex and (edge or face)


def _face_centers(context):
    return (_edit_overlay(context) and context.space_data.shading.type != 'WIREFRAME' and
            not context.space_data.shading.show_xray)


def _distortion(context):
    if not _edit_overlay(context):
        return False
    shading = context.space_data.shading
    xray = (shading.show_xray_wireframe and shading.xray_alpha_wireframe < 1.0
            if shading.type == 'WIREFRAME' else
            shading.show_xray and shading.xray_alpha < 1.0 if shading.type == 'SOLID' else False)
    return not xray


class VIEW3D_OT_axismeld_m3_mesh_distortion(Operator):
    bl_idname = 'view3d.axismeld_m3_mesh_distortion'
    bl_label = 'Face Distortion Analysis'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return _distortion(context)

    def execute(self, context):
        overlay = context.space_data.overlay
        statvis = context.scene.tool_settings.statvis
        previous = overlay.show_statvis, statvis.type
        try:
            enabled = previous == (True, 'DISTORT')
            statvis.type = 'DISTORT'
            overlay.show_statvis = not enabled
        except (AttributeError, TypeError, ValueError, RuntimeError) as error:
            overlay.show_statvis, statvis.type = previous
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


class VIEW3D_OT_axismeld_m3_modeling_toolkit(Operator):
    bl_idname = 'view3d.axismeld_m3_modeling_toolkit'
    bl_label = 'Modeling Toolkit'
    bl_options = {'INTERNAL'}

    toggle: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        from bl_ui import space_axismeld_dock as dock
        return bool(_view(context) and dock._toolkit_visible(context, dock._MODELING)
                    and dock._sidebar(context.area) and not getattr(context.area, 'axismeld_toolkit_detached', False))

    def execute(self, context):
        from bl_ui import space_axismeld_dock as dock
        if not self.poll(context):
            return {'CANCELLED'}
        if dock._show(context.window, context.area, dock._MODELING, toggle=self.toggle):
            return {'FINISHED'}
        return {'CANCELLED'}


def _window_toolbox(context):
    from bl_ui.space_axismeld_layout import is_maya
    return is_maya(context) and not context.screen.show_fullscreen


class VIEW3D_OT_axismeld_m3_modeling_toolbar(Operator):
    bl_idname = 'view3d.axismeld_m3_modeling_toolbar'
    bl_label = 'Show Modeling Toolbar'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return _view(context) and (not _window_toolbox(context) or bpy.ops.workspace.axismeld_toolbox.poll())

    def execute(self, context):
        if _window_toolbox(context):
            return bpy.ops.workspace.axismeld_toolbox('EXEC_DEFAULT', False)
        context.space_data.show_region_toolbar = not context.space_data.show_region_toolbar
        return {'FINISHED'}


def _active_color(context):
    return context.object.data.color_attributes.active_color


def _shared_color_instances(context):
    if not _editable_mesh(context) or len(context.selected_objects) != 1:
        return False
    obj = context.object
    if context.active_object != obj or context.selected_objects[0] != obj or obj.data.users < 2:
        return False
    color = _active_color(context)
    if color is None or color.is_internal:
        return False
    # Match native OBDATA. Equal names, materials or color values never imply sharing.
    return any(other != obj and other.type == 'MESH' and other.data == obj.data
               for other in context.selectable_objects)


def _color_target(context):
    obj = context.object
    active = _active_color(context)
    return (context.scene.session_uid, obj.session_uid, obj.data.session_uid,
            active.as_pointer(), active.name, active.domain, active.data_type)


class _ColorAction(Operator):
    bl_options = {'REGISTER', 'UNDO'}
    action = ''
    name: StringProperty(name='Name', default='Color')
    domain: EnumProperty(name='Domain', items=[('POINT', 'Vertex', ''), ('CORNER', 'Face Corner', '')],
                         default='CORNER')
    data_type: EnumProperty(name='Storage', items=[('FLOAT_COLOR', 'Float Color', ''),
                                                  ('BYTE_COLOR', 'Byte Color', '')], default='FLOAT_COLOR')
    color: FloatVectorProperty(name='Color', subtype='COLOR', size=4, min=0, max=1,
                               default=(1, 1, 1, 1))

    @classmethod
    def poll(cls, context):
        if not _editable_mesh(context, ('OBJECT', 'EDIT_MESH') if cls.action == 'set' else ('OBJECT',)):
            return False
        active = _active_color(context)
        if cls.action == 'add':
            return True
        if active is None:
            return False
        if cls.action == 'convert':
            return bpy.ops.geometry.color_attribute_convert.poll()
        if cls.action == 'set' and context.mode == 'EDIT_MESH':
            bm = bmesh.from_edit_mesh(context.object.data)
            elements = bm.verts if active.domain == 'POINT' else bm.faces
            return any(element.select and not element.hide for element in elements)
        return True

    def draw(self, context):
        if self.action == 'convert':
            self.layout.use_property_split = True
            self.layout.use_property_decorate = False
            self.layout.prop(self, 'domain', expand=True)
            self.layout.prop(self, 'data_type', expand=True)
            return
        if self.action == 'active':
            self.layout.prop_search(self, 'name', context.object.data, 'color_attributes')
        elif self.action in ('add', 'rename'):
            self.layout.prop(self, 'name')
        if self.action == 'add':
            self.layout.prop(self, 'domain')
            self.layout.prop(self, 'data_type')
        if self.action in ('add', 'set'):
            self.layout.prop(self, 'color')

    def _protected(self, context, destination=None):
        try:
            vertex_keys.protect_attribute(context, _active_color(context), destination)
        except ValueError as exc:
            self.report({'WARNING'}, str(exc))
            return True
        return False

    def invoke(self, context, _event):
        if self.action in {'rename', 'convert', 'remove'}:
            if self._protected(context):
                return {'CANCELLED'}
            self._color_source = _color_target(context)
        if self.action == 'convert':
            active = _active_color(context)
            if not self.properties.is_property_set('domain'):
                self.domain = active.domain
            if not self.properties.is_property_set('data_type'):
                self.data_type = active.data_type
            return context.window_manager.invoke_props_dialog(
                self, width=300, title='Convert Color Attribute Domain', confirm_text='Convert')
        if self.action in ('rename', 'active'):
            self.name = _active_color(context).name
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        if not type(self).poll(context):
            return {'CANCELLED'}
        if self.action in {'rename', 'convert', 'remove'}:
            source = getattr(self, '_color_source', None)
            if source is not None and source != _color_target(context):
                from .custom_axis import text
                self.report({'WARNING'}, text(context, 'Object or active color changed. Try again.',
                                               '物体或活动颜色属性已变化，请重试。'))
                return {'CANCELLED'}
            if self._protected(context, self.name.strip() if self.action == 'rename' else None):
                return {'CANCELLED'}
            if self.action == 'convert':
                return bpy.ops.geometry.color_attribute_convert(
                    'EXEC_DEFAULT', False, domain=self.domain, data_type=self.data_type)
        mesh = context.object.data
        attributes = mesh.color_attributes
        active = attributes.active_color
        # Layer collection access can rebuild CustomData storage; keep identities,
        # not a borrowed layer pointer, across BMesh access or attribute creation.
        active_name = active.name if active is not None else None
        active_domain = active.domain if active is not None else None
        active_type = active.data_type if active is not None else None
        if self.action in ('add', 'rename') and not self.name.strip():
            self.report({'WARNING'}, 'A nonempty color attribute name is required')
            return {'CANCELLED'}
        if self.action == 'active':
            attribute = attributes.get(self.name)
            if attribute is None:
                return {'CANCELLED'}
            attributes.active_color = attribute
            return {'FINISHED'}
        if self.action == 'rename':
            active.name = self.name.strip()
            return {'FINISHED'}
        if self.action == 'remove':
            attributes.remove(active)
            return {'FINISHED'}
        created = None
        old_values = []
        try:
            if self.action == 'add':
                created = attributes.new(name=self.name.strip(), type=self.data_type, domain=self.domain)
                attributes.active_color = created
                values = created.data
                for value in values:
                    value.color = self.color
            elif context.mode == 'OBJECT':
                values = active.data
                old_values = [(value, tuple(value.color)) for value in values]
                for value in values:
                    value.color = self.color
            else:
                bm = bmesh.from_edit_mesh(mesh)
                layers = bm.verts.layers if active_domain == 'POINT' else bm.loops.layers
                layer = (layers.float_color if active_type == 'FLOAT_COLOR' else layers.color).get(active_name)
                if layer is None:
                    raise ValueError('Active edit color layer is unavailable')
                elements = ([v for v in bm.verts if v.select and not v.hide] if active_domain == 'POINT' else
                            [loop for face in bm.faces if face.select and not face.hide for loop in face.loops])
                if not elements:
                    raise ValueError('Select vertices or faces in the active color attribute domain')
                old_values = [(element, tuple(element[layer])) for element in elements]
                # RNA .color is scene-linear; BMesh byte-color layers expose stored
                # sRGB bytes. Float-color layers already use scene-linear values.
                color = ((*Color(self.color[:3]).from_scene_linear_to_srgb(), self.color[3])
                         if active_type == 'BYTE_COLOR' else self.color)
                for element in elements:
                    element[layer] = color
                bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
            mesh.update()
        except Exception as error:
            if created is not None:
                attributes.remove(created)
                if active_name is not None:
                    attributes.active_color = attributes.get(active_name)
            else:
                for element, value in old_values:
                    if context.mode == 'OBJECT':
                        element.color = value
                    else:
                        element[layer] = value
                if context.mode == 'EDIT_MESH':
                    bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


# Match the native conversion operator's nonpersistent defaults, including direct EXEC.
_convert_props = {
    'domain': EnumProperty(name='Domain', items=[('POINT', 'Vertex', ''), ('CORNER', 'Face Corner', '')],
                           default='POINT', options={'SKIP_SAVE'}),
    'data_type': EnumProperty(name='Data Type', items=[('FLOAT_COLOR', 'Float Color', ''),
                                                       ('BYTE_COLOR', 'Byte Color', '')],
                              default='FLOAT_COLOR', options={'SKIP_SAVE'}),
}

_color_classes = tuple(type('MESH_OT_axismeld_m3_color_' + action, (_ColorAction,), {
    'bl_idname': 'mesh.axismeld_m3_color_' + action,
    'bl_label': {'add': 'Create Color Attribute', 'remove': 'Delete Active Color Attribute',
                 'convert': 'Convert Color Attribute',
                 'rename': 'Rename Active Color Attribute', 'active': 'Choose Active Color Attribute',
                 'set': 'Set Color Value'}[action],
    'action': action,
    '__annotations__': dict(_convert_props if action == 'convert' else _ColorAction.__annotations__),
}) for action in ('add', 'remove', 'rename', 'active', 'set', 'convert'))


class MESH_OT_axismeld_m3_color_display(Operator):
    bl_idname = 'mesh.axismeld_m3_color_display'
    bl_label = 'Display Active Vertex Colors'
    bl_options = {'INTERNAL'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _view(context) and _editable_mesh(context, ('OBJECT', 'EDIT_MESH')) and bool(_active_color(context))

    def execute(self, context):
        if self.command:
            return color_preview.apply(context, self.command)
        shading = context.space_data.shading
        shading.color_type = 'MATERIAL' if shading.color_type == 'VERTEX' else 'VERTEX'
        if shading.color_type == 'MATERIAL' and color_preview.view(context):
            context.space_data.axismeld_vertex_lighting = 0
        return {'FINISHED'}


class VIEW3D_OT_axismeld_restore_vertex_lighting(Operator):
    bl_idname = 'view3d.axismeld_restore_vertex_lighting'
    bl_label = 'Use Original Viewport Lighting'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        space = color_preview.view(context)
        return bool(space and space.axismeld_vertex_lighting)

    def execute(self, context):
        context.space_data.axismeld_vertex_lighting = 0
        context.area.tag_redraw()
        return {'FINISHED'}


def _preview_poll(key):
    return lambda context: color_preview.allowed(context, key)


def command_state(context, command):
    if command in color_preview.CHOICES:
        return color_preview.state(context, command)
    if command in subdiv_components.COMMAND_POLLS:
        return subdiv_components.state(context, command)
    if command in subdiv_smoothness.COMMAND_POLLS:
        return subdiv_smoothness.state(context, command)
    if command == surface_display.COMMAND or command in surface_display.POINT_COMMANDS:
        return surface_display.state(context, command)
    if command == polygon_display.LIMIT or command in polygon_display.POLYGON_COMMANDS:
        state = polygon_display.state(context, command)
        if state is not None:
            return state
    if command in primitive_workflow.SETTINGS:
        return 'checkbox', primitive_workflow.SETTINGS[command]
    if command == 'display.vertex_dots' and _view(context):
        return 'checkbox', bool(getattr(context.space_data.overlay, 'show_vertex_dots', False))
    if command in _OVERLAYS and _view(context):
        return 'checkbox', bool(getattr(context.space_data.overlay, _OVERLAYS[command]))
    if command == 'color.display_active' and _view(context):
        return 'checkbox', context.space_data.shading.color_type == 'VERTEX'
    if command == 'display.modeling_toolkit' and _view(context):
        from bl_ui import space_axismeld_dock as dock
        return 'checkbox', (getattr(context.area, 'axismeld_toolkit_detached', False) or
                            dock._current(context.area) == dock._MODELING)
    if command == 'display.modeling_toolbar' and _view(context):
        if _window_toolbox(context):
            return 'checkbox', context.window.axismeld_toolbox_visible
        return 'checkbox', context.space_data.show_region_toolbar
    if command == 'display.distortion_analysis' and _view(context):
        return 'checkbox', (context.space_data.overlay.show_statvis and
                            context.scene.tool_settings.statvis.type == 'DISTORT')
    if command in MESH_TOOL_IDS and context.workspace and context.mode == 'EDIT_MESH':
        tool = context.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
        if tool:
            return 'radio', tool.idname == MESH_TOOL_IDS[command]
    return None


def _edit_meshes(context):
    if context.mode != 'EDIT_MESH':
        return ()
    return tuple(bmesh.from_edit_mesh(obj.data) for obj in context.objects_in_mode_unique_data
                 if obj.type == 'MESH' and obj.is_editable and obj.data.is_editable and
                 obj.visible_get(view_layer=context.view_layer))


def _menu_query(bm, action):
    """Only the wrapped edit mesh can answer these read-only native queries."""
    query = getattr(bm, '_axm_menu_query_v1', None)
    return query(action) if query is not None else None


def _split_by_edges(context):
    # The native operator also connects isolated wire islands. Shared endpoints
    # are not required, but both kinds of selected geometry must be in one mesh.
    return any(any(face.select and not face.hide for face in bm.faces) and
               any(edge.select and not edge.hide and edge.is_wire for edge in bm.edges)
               for bm in _edit_meshes(context))


def _bridge(context):
    for bm in _edit_meshes(context):
        result = _menu_query(bm, 'BRIDGE')
        if result is not None:
            if result:
                return True
            continue
        edges = {edge for edge in bm.edges if edge.select and not edge.hide}
        groups = 0
        while edges:
            groups += 1
            pending = [edges.pop()]
            while pending:
                edge = pending.pop()
                for vertex in edge.verts:
                    linked = edges.intersection(vertex.link_edges)
                    edges.difference_update(linked)
                    pending.extend(linked)
        if groups >= 2:
            return True
    return False


class MESH_OT_axismeld_m3_separate_shells(Operator):
    """Split one complete mesh into objects by its disconnected parts"""
    bl_idname = 'mesh.axismeld_m3_separate_shells'
    bl_label = 'Separate Polygon Shells'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if (not _editable_mesh(context) or len(context.selected_objects) != 1 or
                context.object != context.active_object or getattr(context.space_data, 'type', '') != 'VIEW_3D' or
                context.space_data.local_view is not None):
            return False
        mesh = context.object.data
        return (mesh.users == 1 and not mesh.shape_keys and not mesh.library and
                not mesh.override_library and len(mesh.polygons) > 1 and bpy.ops.mesh.separate.poll())

    def execute(self, context):
        # Don't build a second BMesh or walk the whole mesh while drawing a menu.
        # Loose geometry would otherwise be turned into extra, non-polygon objects.
        import numpy as np
        mesh = context.object.data
        for name in ('.hide_vert', '.hide_edge', '.hide_poly'):
            attr = mesh.attributes.get(name)
            if attr is not None:
                hidden = np.empty(len(attr.data), dtype=np.bool_)
                attr.data.foreach_get('value', hidden)
                if hidden.any():
                    self.report({'WARNING'}, 'Reveal all mesh components before separating shells')
                    return {'CANCELLED'}
        indices = np.empty(len(mesh.loops), dtype=np.int32)
        for key, size in (('vertex_index', len(mesh.vertices)), ('edge_index', len(mesh.edges))):
            mesh.loops.foreach_get(key, indices)
            used = np.zeros(size, dtype=np.bool_)
            used[indices] = True
            if not used.all():
                self.report({'WARNING'}, 'Use Separate by Loose Parts for loose edges or vertices')
                return {'CANCELLED'}
        del indices, used
        result = bpy.ops.mesh.separate('EXEC_DEFAULT', False, type='LOOSE')
        if result == {'CANCELLED'}:
            self.report({'INFO'}, 'No separate polygon shells were found')
        return result


def _component_patch(bm, domain, count):
    '''Collect one bounded selection, not the entire edit mesh on every menu draw.'''
    seq = (bm.verts, bm.edges, bm.faces)[domain]
    kind = (bmesh.types.BMVert, bmesh.types.BMEdge, bmesh.types.BMFace)[domain]
    first = bm.select_history.active
    if domain == 2 and not isinstance(first, kind):
        first = bm.faces.active
    if not isinstance(first, kind) or not first.select:
        if len(seq) > 4096:
            return set()
        first = next((item for item in seq if item.select), None)
    if first is None:
        return set()
    patch = {first}
    todo = [first]
    while todo and len(patch) < count:
        item = todo.pop()
        neighbors = ((edge for v in item.verts for edge in v.link_edges) if domain == 1 else
                     (face for e in item.edges for face in e.link_faces))
        for other in neighbors:
            if other.select and other not in patch:
                patch.add(other)
                todo.append(other)
    return patch if len(patch) == count else set()


def _clear_fan(v):
    return (not v.hide and v.is_manifold and
            all(not f.hide for f in v.link_faces) and
            all(not e.hide and (e.is_boundary or e.is_contiguous) for e in v.link_edges))


def _flip_pair(edge, faces):
    if any(len(f.verts) != 3 for f in faces):
        return False
    a, b = edge.verts
    c, d = (next(v for v in f.verts if v not in (a, b)) for f in faces)
    if any(e.other_vert(c) == d for e in c.link_edges):
        return False
    # Reject folded, concave and degenerate pairs, including the prospective diagonal.
    def opposite(p, q, x, y):
        axis = q.co - p.co
        return axis.cross(x.co - p.co).dot(axis.cross(y.co - p.co)) < 0

    return opposite(a, b, c, d) and opposite(c, d, a, b)


def _dissolve_patch(bm, domain, count):
    """Find disconnected selections without scanning a large mesh on each menu poll."""
    seq = bm.edges if domain else bm.verts
    if len(seq) <= 4096:
        items = {item for item in seq if item.select}
    else:
        kind = bmesh.types.BMEdge if domain else bmesh.types.BMVert
        items = {item for item in bm.select_history if isinstance(item, kind) and item.select}
        if domain and len(items) < count:
            # Loop selection often records just the clicked edge.
            todo = list(items)
            seen = set()
            while todo and len(items) < count:
                for vert in todo.pop().verts:
                    if vert in seen:
                        continue
                    seen.add(vert)
                    for edge in vert.link_edges:
                        if edge.select and edge not in items:
                            items.add(edge)
                            todo.append(edge)
    return items if len(items) == count else set()


def _independent_dissolves(items, domain, verts):
    # Native dissolve joins face pairs in sequence. No input face may be used twice.
    if domain:
        for vert in verts:
            degree = sum(edge.select for edge in vert.link_edges)
            if degree == 2:
                if vert.is_boundary or len(vert.link_edges) != 4:
                    return False
            elif degree != 1 or (not vert.is_boundary and len(vert.link_edges) < 4):
                return False
    consumed = set()
    checked = set(verts)
    outputs = set()
    for item in items:
        faces = tuple(item.link_faces)
        if any(face in consumed for face in faces):
            return False
        consumed.update(faces)
        rim = {vert for face in faces for vert in face.verts}
        if domain:
            if not item.is_manifold or len(rim) != sum(len(face.verts) for face in faces) - 2:
                return False
        else:
            if item.is_boundary or len(faces) < 3:
                return False
            rim.remove(item)
            if len(rim) != sum(len(face.verts) - 2 for face in faces):
                return False
        if not all(_clear_fan(vert) for vert in rim - checked):
            return False
        checked.update(rim)
        # Two legal joins can together close onto the same set of vertices.
        result = frozenset(rim)
        if result in outputs or any(len(face.verts) == len(rim) and set(face.verts) == rim
                                    for face in next(iter(rim)).link_faces):
            return False
        outputs.add(result)
    return True


def _component_operation(context, action):
    if (not _editable_mesh(context, ('EDIT_MESH',)) or len(context.objects_in_mode) != 1 or
            context.object.data.users != 1 or getattr(context.space_data, 'type', '') != 'VIEW_3D' or
            context.space_data.local_view is not None):
        return None
    mode = tuple(context.tool_settings.mesh_select_mode)
    if sum(mode) != 1:
        return None
    domain = mode.index(True)
    detach = action == 'detach_components'
    flip = action == 'flip_triangle_edge'
    mesh = context.object.data
    counts = tuple(mesh.count_selected_items())
    count = counts[domain]
    batch = action == 'delete_edge_vertex' and count > 1
    if (not count or count > 256 or (count != 1 and not batch and (not detach or domain == 0)) or
            (flip and domain != 1) or (not detach and domain == 2)):
        return None
    if batch and (counts[2] or (domain == 0 and counts[1]) or counts[0] > 2 * count or
                  getattr(context.space_data, 'axismeld_isolate_session', 0)):
        return None
    bm = bmesh.from_edit_mesh(mesh)
    patch = _dissolve_patch(bm, domain, count) if batch else _component_patch(bm, domain, count)
    if not patch:
        return None
    faces = patch if domain == 2 else set()
    edges = patch if domain == 1 else {e for f in faces for e in f.edges}
    verts = patch if domain == 0 else {v for e in edges for v in e.verts}
    # Hidden/scripted selections still count, and split accepts all three domains.
    if (counts != (len(verts), len(edges), len(faces)) or
            not all(v.select and _clear_fan(v) for v in verts) or not all(e.select for e in edges)):
        return None
    if detach:
        if domain == 2:
            if any(f not in faces for e in edges for f in e.link_faces):
                return bpy.ops.mesh.split, {}
        elif domain == 0:
            if len(next(iter(verts)).link_faces) > 1:
                return bpy.ops.mesh.edge_split, {'type': 'VERT'}
        elif count > 1 and all(e.is_manifold for e in edges):
            # Both ends of a single internal edge rejoin in BM_vert_separate_hflag.
            # A path ending on a mesh boundary would instead split its endpoint.
            for v in verts:
                degree = sum(e.select for e in v.link_edges)
                if degree > 2 or (degree == 1 and v.is_boundary):
                    return None
            return bpy.ops.mesh.edge_split, {'type': 'EDGE'}
        return None

    if batch:
        if not _independent_dissolves(patch, domain, verts):
            return None
        if domain == 0:
            return bpy.ops.mesh.dissolve_verts, {'use_face_split': False, 'use_boundary_tear': False}
        return bpy.ops.mesh.dissolve_edges, {'use_verts': False, 'use_face_split': False}

    item = next(iter(patch))
    adjacent = tuple(item.link_faces)
    rim = {v for f in adjacent for v in f.verts}
    if not all(_clear_fan(v) for v in rim - verts):
        return None
    if domain == 1:
        if not item.is_manifold or len(rim) != sum(len(f.verts) for f in adjacent) - 2:
            return None
        if flip:
            if _flip_pair(item, adjacent):
                return bpy.ops.mesh.edge_rotate, {'use_ccw': False}
            return None
        if any(not v.is_boundary and len(v.link_edges) < 4 for v in verts):
            return None
    else:
        if item.is_boundary or len(adjacent) < 3:
            return None
        rim.remove(item)
        if len(rim) != sum(len(f.verts) - 2 for f in adjacent):
            return None
    # Joining faces into an already existing face can silently delete a whole shell.
    if any(set(f.verts) == rim for f in next(iter(rim)).link_faces):
        return None
    if domain == 0:
        return bpy.ops.mesh.dissolve_verts, {'use_face_split': False, 'use_boundary_tear': False}
    return bpy.ops.mesh.dissolve_edges, {'use_verts': False, 'use_face_split': False}


class _MeshComponentAction(Operator):
    bl_options = {'REGISTER', 'UNDO'}
    action = ''

    @classmethod
    def poll(cls, context):
        operation = _component_operation(context, cls.action)
        return operation is not None and operation[0].poll()

    def execute(self, context):
        operation = _component_operation(context, self.action)
        if operation is None or not operation[0].poll():
            return {'CANCELLED'}
        operator, kwargs = operation
        return operator('EXEC_DEFAULT', False, **kwargs)


_component_classes = tuple(type('MESH_OT_axismeld_m3_' + name, (_MeshComponentAction,), {
    'bl_idname': 'mesh.axismeld_m3_' + name,
    'bl_label': label,
    'action': name,
}) for name, label in (('flip_triangle_edge', 'Flip Triangle Edge'),
                       ('detach_components', 'Detach'),
                       ('delete_edge_vertex', 'Delete Edge/Vertex')))


def _edge_rotate(context):
    for bm in _edit_meshes(context):
        result = _menu_query(bm, 'EDGE_ROTATE')
        if result is None:
            result = any(edge.select and not edge.hide and len(edge.link_faces) == 2 for edge in bm.edges)
        if result:
            return True
    return False


def _connect_path(context):
    for bm in _edit_meshes(context):
        result = _menu_query(bm, 'CONNECT_PATH')
        if result is not None:
            if result:
                return True
            continue
        selected = [vertex for vertex in bm.verts if vertex.select and not vertex.hide]
        if len(selected) == 2:
            start, end = selected
            if any(end in edge.verts for edge in start.link_edges):
                continue  # Existing edge; no path split can be created.
            reached, pending = {start}, [start]
            while pending:
                vertex = pending.pop()
                for edge in vertex.link_edges:
                    other = edge.other_vert(vertex)
                    if edge.link_faces and not edge.hide and not other.hide and other not in reached:
                        reached.add(other)
                        pending.append(other)
            if end in reached:
                return True
        elif len(selected) > 2:
            history = [element for element in bm.select_history if element.select and not element.hide]
            if len(history) >= 2 and len({type(element) for element in history}) == 1 and not isinstance(history[0], bmesh.types.BMFace):
                return True
    return False


def _connect_pairs(context):
    from itertools import islice
    found = False
    for bm in _edit_meshes(context):
        # vert_connect falls back to a cross-face path for exactly two vertices
        # without a shared face. One suitable mesh must not authorize that on another.
        sample = list(islice((v for v in bm.verts if v.select), 3))
        if len(sample) < 2:
            continue
        if len(sample) == 2:
            a, b = sample
            if a.hide or b.hide or not any(not f.hide and b in f.verts for f in a.link_faces):
                return False
            found |= not any(b in e.verts for e in a.link_edges)
            continue
        if found:
            continue
        for face in bm.faces:
            if face.hide:
                continue
            selected = [vertex for vertex in face.verts if vertex.select and not vertex.hide]
            if any(not any(second in edge.verts for edge in first.link_edges)
                   for i, first in enumerate(selected) for second in selected[i + 1:]):
                found = True
                break
    return found


def _face_boolean(context):
    return any(any(face.select and not face.hide for face in bm.faces) and
               any(not face.select and not face.hide for face in bm.faces) for bm in _edit_meshes(context))


def _voxel(context):
    return (_editable_mesh(context) and bool(context.object.data.polygons) and
            context.object.data.shape_keys is None and context.object.data.users == 1)


def _quadriflow(context):
    if not _voxel(context):
        return False
    bm = bmesh.new()
    try:
        bm.from_mesh(context.object.data)
        return bool(bm.faces) and all(edge.is_manifold for edge in bm.edges)
    finally:
        bm.free()


def _projection(context):
    if not _view(context) or not any(bm.faces for bm in _edit_meshes(context)):
        return False
    for obj in context.selected_objects:
        if obj.mode == 'EDIT' or obj.type not in {'MESH', 'CURVE', 'SURFACE', 'FONT'} or not obj.visible_get():
            continue
        evaluated = obj.evaluated_get(context.evaluated_depsgraph_get())
        mesh = evaluated.to_mesh()
        if mesh is None:
            continue
        bm = bmesh.new()
        try:
            bm.from_mesh(mesh)
            if any(edge.is_wire or edge.is_boundary for edge in bm.edges):
                return True
        finally:
            bm.free()
            evaluated.to_mesh_clear()
    return False


def _boolean_poll(context, reverse=False):
    pair = _boolean_targets(context)
    if pair is None:
        return False
    target, operand = pair[::-1] if reverse else pair
    return not _depends_on(operand, target)


def _target_weld(context):
    return (not context.preferences.view.use_axismeld_blender_ui and
            tuple(context.objects_in_mode) == (context.edit_object,) and
            bpy.ops.mesh.axismeld_target_weld.poll())


SNAPSHOT_POLLS = (object_cleanup.can_start, object_unsmooth.can_start, object_retopology.can_start)

COMMAND_POLLS = {
    **vertex_bake_ui.COMMAND_POLLS, **vertex_keys.COMMAND_POLLS, **vertex_prelight.COMMAND_POLLS,
    'mesh.merge_border_edges.options': mesh_parameters.border_poll,
    'mesh.create_polygon.options': create_polygon_options.MESH_OT_axismeld_create_polygon_options.poll,
    'tool.mesh_connect': connect_tool.can_activate,
    'mesh.cleanup_selection.options': object_cleanup.can_start,
    'mesh.object_unsmooth': object_unsmooth.can_start,
    'mesh.object_unsmooth.options': object_unsmooth.can_start,
    'select.polygon_filter': polygon_filter.VIEW3D_OT_axismeld_polygon_filter.poll,
    **mesh_conform.COMMAND_POLLS,
    **mesh_flip.COMMAND_POLLS,
    **paint_reduce_weights.COMMAND_POLLS,
    **transfer_weight_paint.COMMAND_POLLS,
    **explicit_normals.COMMAND_POLLS,
    **smooth_display.COMMAND_POLLS,
    **subdiv_smoothness.COMMAND_POLLS,
    **subdiv_components.COMMAND_POLLS,
    **subdiv_visibility.COMMAND_POLLS,
    **color_set_options.COMMAND_POLLS, **mesh_display_tools.COMMAND_POLLS,
    **combine_options.COMMAND_POLLS, **extrude_options.COMMAND_POLLS, **mesh_transfer_options.COMMAND_POLLS,
    **connect_options.COMMAND_POLLS, **face_output_options.COMMAND_POLLS,
    **boolean_copy_options.COMMAND_POLLS,
    **smooth_proxy.COMMAND_POLLS, **boolean_options.COMMAND_POLLS, **modifier_options.COMMAND_POLLS,
    **{key: object_retopology.can_start
       for key in ('mesh.retopologize_copy', 'mesh.retopologize_copy.options')},
    **{key: (lambda context: bpy.ops.mesh.axismeld_mirror_faces.poll())
       for key in ('mesh.mirror_faces', 'mesh.mirror_faces.options')},
    'mesh.reorder_vertices': reorder_vertices.MESH_OT_axismeld_reorder_vertices.poll,
    'mesh.transfer_vertex_order': transfer_vertex_order.MESH_OT_axismeld_transfer_vertex_order.poll,
    'mesh.subdiv_hole_copy': subdiv_hole.MESH_OT_axismeld_subdiv_hole_copy.poll,
    'mesh.subdiv_hole_copy.options': subdiv_hole.MESH_OT_axismeld_subdiv_hole_copy.poll,
    nurbs_control.COMMAND: nurbs_control.allowed,
    nurbs_control.COMMAND + '.options': nurbs_control.allowed,
    surface_display.COMMAND: surface_display.allowed,
    **{key: (lambda context, centers=centers: surface_display.point_allowed(context, centers))
       for key, centers in surface_display.POINT_COMMANDS.items()},
    primitive_workflow.EXIT_AFTER: primitive_workflow.interactive,
    'tool.mesh_target_weld': _target_weld,
    'tool.mesh_crease': crease_tool.can_activate,
    'mesh.interactive_crease_vertices.options': lambda c: crease_tool.can_edit(c, 'POINT'),
    'mesh.interactive_crease_edges.options': lambda c: crease_tool.can_edit(c, 'EDGE'),
    **{identifier: _edit_overlay for identifier in
       ('display.crease_marks', 'display.sharp_edges', 'display.component_indices')},
    'display.vertex_dots': _vertex_dots,
    'display.face_centers': _face_centers,
    'display.distortion_analysis': _distortion,
    **{'mesh.boolean_' + suffix: _boolean_poll
       for suffix in ('union', 'difference', 'intersection', 'difference_reverse')},
    'mesh.boolean_difference_reverse': lambda c: _boolean_poll(c, True),
    'mesh.bridge': _bridge,
    'mesh.split_by_edges': _split_by_edges,
    'mesh.edge_rotate_cw': _edge_rotate,
    'mesh.edge_rotate_ccw': _edge_rotate,
    'mesh.connect_path': _connect_path,
    'mesh.connect_pairs': _connect_pairs,
    **{'mesh.boolean_faces_' + name: _face_boolean for name in ('union', 'difference', 'intersection')},
    'mesh.remesh_voxel': _voxel,
    'mesh.quad_remesh': _quadriflow,
    'mesh.project_cut': _projection,
    **{('color.set_value' if cls.action == 'set' else 'color.attribute_' + cls.action): cls.poll
       for cls in _color_classes},
    'color.link_preview': color_link.OBJECT_OT_axismeld_color_link_preview.poll,
    'color.select_shared_instances': _shared_color_instances,
    'color.display_active': MESH_OT_axismeld_m3_color_display.poll,
    **{key: _preview_poll(key) for key in color_preview.CHOICES},
    'color.paint_mode': lambda c: _editable_mesh(c) and bool(c.object.data.polygons),
    'mesh.colors_rotate': lambda c: bool(_edit_meshes(c)) and _active_color(c) is not None,
    'mesh.colors_reverse': lambda c: bool(_edit_meshes(c)) and _active_color(c) is not None,
}

classes = (*smart_bevel.classes, *smart_extrude.classes,
           *mesh_conform.classes, *mesh_flip.classes, *paint_reduce_weights.classes,
           *paint_return.classes, *transfer_weight_paint.classes,
           *create_polygon_options.classes, *crease_tool.classes, *empty_poly_build.classes, *split_projected_copy.classes,
           *transform_components.classes, *object_retopology.classes, *object_unsmooth.classes,
           *bridge_faces.classes,
           nurbs_control.CURVE_OT_axismeld_nurbs_control,
           *wedge_face.classes, *polygon_filter.classes, *surface_display.classes, MESH_OT_axismeld_pick_walk_loop,
           *ordered_vertices.classes, reorder_vertices.MESH_OT_axismeld_reorder_vertices,
           transfer_vertex_order.MESH_OT_axismeld_transfer_vertex_order,
           subdiv_hole.MESH_OT_axismeld_subdiv_hole_copy, MESH_OT_axismeld_m3_make_hole_copy, *crease_sets.classes, polygon_display.VIEW3D_OT_axismeld_polygon_guides, polygon_preferences.VIEW3D_OT_axismeld_polygon_display_preferences,
           *color_link.classes, *face_material_clipboard.classes, OBJECT_OT_axismeld_m3_mesh_boolean, *_modifier_classes, VIEW3D_OT_axismeld_m3_mesh_overlay,
           *primitive_workflow.classes, smooth_display.VIEW3D_OT_axismeld_smooth_display,
           subdiv_smoothness.MESH_OT_axismeld_subdiv_smoothness,
           subdiv_components.MESH_OT_axismeld_subdiv_components,
           subdiv_visibility.VIEW3D_OT_axismeld_subdiv_visibility,
           *boolean_copy_options.classes,
           smooth_proxy.OBJECT_OT_axismeld_smooth_proxy, *boolean_options.classes,
           *connect_options.classes, *face_output_options.classes,
           *color_set_options.classes, *mesh_display_tools.classes,
           *combine_options.classes, *extrude_options.classes, *mesh_transfer_options.classes,
           VIEW3D_OT_axismeld_m3_vertex_size, VIEW3D_OT_axismeld_m3_edge_width, MESH_OT_axismeld_m3_remesh_surface,
           MESH_OT_axismeld_m3_remesh_faces,
           VIEW3D_OT_axismeld_m3_normal_length, VIEW3D_OT_axismeld_m3_modeling_toolbar, VIEW3D_OT_axismeld_m3_mesh_distortion,
           *point_motion.classes, *vertex_bake_ui.classes, *vertex_keys.classes, *vertex_prelight.classes,
           *_color_classes, MESH_OT_axismeld_m3_color_display, VIEW3D_OT_axismeld_restore_vertex_lighting,
           MESH_OT_axismeld_m3_separate_shells,
           merge_options.MESH_OT_axismeld_merge_options,
           *_component_classes, *mesh_parameters.classes, *normal_options.classes, *vertex_normal.classes, *explicit_normals.classes,
           *transfer_attributes.classes,
           VIEW3D_OT_axismeld_m3_modeling_toolkit, *cleanup_selection.classes, *object_cleanup.classes,
           *connect_edges.classes)
