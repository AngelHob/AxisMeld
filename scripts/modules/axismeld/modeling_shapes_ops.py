# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounded curve and deformation operations; each composite owns one undo."""
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty
from mathutils import Matrix, Vector
from . import inner_shrinkwrap, rigid_translation, tension_copy, tweak_layer, weight_io, wire_controls, wire_rest, wrap_influences
from . import intermediate_source, stitch_evaluation, surface_tangent, surface_tangent_edit, wire_holder
from . import deformer_members, soft_mod
from . import surface_blend, surface_curve_edit, surface_fillet, surface_handles
from . import surface_project, surface_round, surface_section, surface_trim
from . import subdiv_copy
from . import subdiv_surface
from . import shape_bake, shape_mask_groups, shape_swap, surface_boundary, surface_copy, surface_rails, surface_seams, surface_solid
from . import curve_hardness, curve_align, curve_fillet, curve_intersections, curve_smoothing, point_on_curve, project_curve, surface_bevel, surface_loft, surface_planar


def _source(context):
    obj = context.active_object
    return obj if obj and obj.type == 'MESH' and obj.mode == 'OBJECT' and obj.is_editable and obj.data.is_editable else None


def _targets(context, kind):
    return [obj for obj in context.selected_objects
            if obj != context.active_object and obj.type == kind]


def _closed_mesh(obj):
    counts = {}
    for face in obj.data.polygons:
        for edge in face.edge_keys:
            edge = tuple(sorted(edge))
            counts[edge] = counts.get(edge, 0) + 1
    return bool(counts) and all(count == 2 for count in counts.values())


def _can_deform(context, kind):
    obj = _source(context)
    if not obj or not obj.data.vertices:
        return False
    if kind == 'CURVE':
        return len(_targets(context, 'CURVE')) == 1 and bool(_targets(context, 'CURVE')[0].data.splines)
    if kind in {'SHRINKWRAP', 'SURFACE_DEFORM', 'MESH_DEFORM'}:
        targets = _targets(context, 'MESH')
        if len(targets) != 1 or not targets[0].data.polygons:
            return False
        if kind == 'MESH_DEFORM':
            if not _closed_mesh(targets[0]) or abs(targets[0].matrix_world.determinant()) < 1e-10:
                return False
            # Reject obviously invalid cages before allocating/binding. Native binding
            # remains authoritative for non-convex geometry inside these bounds.
            matrix = targets[0].matrix_world.inverted() @ obj.matrix_world
            bounds = [Vector(v) for v in targets[0].bound_box]
            return all(min(v[i] for v in bounds) <= (matrix @ vertex.co)[i] <= max(v[i] for v in bounds)
                       for vertex in obj.data.vertices for i in range(3))
        return True
    if kind == 'WARP':
        targets = _targets(context, 'EMPTY')
        return len(targets) == 2 and targets[0].matrix_world != targets[1].matrix_world
    if kind == 'LAPLACIANDEFORM':
        selected = sum(v.select for v in obj.data.vertices)
        return bool(obj.data.polygons) and 0 < selected < len(obj.data.vertices)
    return True


KINDS = ('BEND', 'TWIST', 'TAPER', 'STRETCH', 'WAVE', 'LATTICE', 'SHRINKWRAP',
         'CURVE', 'SURFACE_DEFORM', 'MESH_DEFORM', 'CORRECTIVE_SMOOTH',
         'LAPLACIANDEFORM', 'SMOOTH', 'LAPLACIANSMOOTH', 'CAST', 'DISPLACE', 'WARP', 'SOLIDIFY')


def _fit_target(context):
    obj = context.active_object
    curve = obj.data
    if len(curve.splines) != 1:
        return None
    spline = curve.splines[0]
    if (spline.type not in {'POLY', 'NURBS'} or spline.use_cyclic_u or
            not 3 <= len(spline.points) <= 512):
        return None
    collection = context.collection
    return (context.scene.session_uid, collection.session_uid,
            context.view_layer.active_layer_collection.as_pointer(),
            obj.session_uid, curve.session_uid, tuple(map(tuple, obj.matrix_world)), curve.dimensions,
            spline.type, spline.order_u, spline.use_endpoint_u, spline.use_bezier_u,
            tuple((tuple(point.co), point.weight, point.radius, point.tilt, point.weight_softbody)
                  for point in spline.points),
            spline.material_index, obj.active_material_index,
            tuple((slot.link, slot.material.session_uid if slot.material else 0) for slot in obj.material_slots),
            tuple(mat.session_uid if mat else 0 for mat in curve.materials))


def _rebuild_target(context):
    obj = context.active_object
    curve = obj.data
    if (len(curve.splines) != 1 or obj.parent or obj.modifiers or obj.constraints or obj.animation_data or
            curve.animation_data or curve.shape_keys or curve.bevel_object or curve.taper_object or
            curve.extrude or curve.offset or curve.bevel_depth or curve.use_path or
            curve.bevel_factor_start != 0 or curve.bevel_factor_end != 1 or
            any(owner.library or owner.override_library for owner in (obj, curve))):
        return None
    spline = curve.splines[0]
    bezier = spline.type == 'BEZIER'
    points = spline.bezier_points if bezier else spline.points
    if spline.use_cyclic_u or spline.hide or spline.point_count_v != 1 or not 2 <= len(points) <= 512:
        return None
    controls = tuple((tuple(p.co), p.radius, p.tilt, p.weight_softbody, p.hide,
                      (tuple(p.handle_left), tuple(p.handle_right)) if bezier else p.weight)
                     for p in points)
    return (context.scene.session_uid, context.collection.session_uid,
            context.view_layer.active_layer_collection.as_pointer(), obj.session_uid, curve.session_uid,
            tuple(map(tuple, obj.matrix_world)), curve.dimensions, spline.type, spline.order_u,
            spline.use_endpoint_u, spline.use_bezier_u, controls, spline.material_index, obj.active_material_index,
            tuple((slot.link, slot.material.session_uid if slot.material else 0) for slot in obj.material_slots),
            tuple(mat.session_uid if mat else 0 for mat in curve.materials))


class AXISMELD_OT_rebuild_curve(bpy.types.Operator):
    bl_idname = 'axismeld.rebuild_curve'
    bl_label = 'Rebuild Curve'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    spans: IntProperty(default=4, min=1, max=64, options={'SKIP_SAVE'})
    degree: EnumProperty(items=(('1', '1', ''), ('3', '3', '')), default='3', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(context.area and context.area.type == 'VIEW_3D' and
                    bpy.ops.curve.axismeld_rebuild.poll())

    def invoke(self, context, _event):
        if not self.show_options:
            return self.execute(context)
        from . import menubar_runtime as runtime
        from bl_ui.space_axismeld_layout import _t
        self._source = runtime.source_token(context)
        self._state = _rebuild_target(context)
        if self._state is None or not self._source:
            self.report({'WARNING'}, 'Select one static open Poly, Bezier or NURBS curve')
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, title=_t(context, 'Rebuild Curve', '重建曲线'), width=320, translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        self.layout.prop(self, 'spans', text=_t(context, 'Spans', '跨数'), translate=False)
        row = self.layout.row()
        row.label(text=_t(context, 'Degree', '次数'), translate=False)
        row.prop(self, 'degree', expand=True, text='')
        self.layout.label(text=_t(context, 'Keep source and endpoints', '保留原曲线和两个端点'), translate=False)

    def execute(self, context):
        if not self.show_options:
            return self._apply()
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            if not self.poll(bpy.context) or self._state != _rebuild_target(bpy.context):
                self.report({'WARNING'}, 'Curve or destination changed. Open Rebuild Curve again.')
                return {'CANCELLED'}
            return self._apply()

    def _apply(self):
        return bpy.ops.curve.axismeld_rebuild('EXEC_DEFAULT', False, spans=self.spans, degree=int(self.degree))


class AXISMELD_OT_fit_bspline(bpy.types.Operator):
    bl_idname = 'axismeld.fit_bspline'
    bl_label = 'Fit B-spline'
    bl_options = {'INTERNAL', 'UNDO'}

    tolerance: FloatProperty(name='Fit Tolerance (Local)', subtype='DISTANCE', precision=6,
                             min=1.0e-6, max=1.0e6, default=0.01)

    @classmethod
    def poll(cls, context):
        return (not bpy.app.background and context.area and context.area.type == 'VIEW_3D' and
                bpy.ops.curve.axismeld_fit_bspline.poll())

    def invoke(self, context, _event):
        from . import menubar_runtime as runtime
        self._source = runtime.source_token(context)
        self._state = _fit_target(context)
        if not self._state or not self._source:
            self.report({'WARNING'}, 'Use one open linear spline with 3 to 512 points')
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self, width=360)

    def draw(self, _context):
        self.layout.prop(self, 'tolerance')
        self.layout.label(text='Creates a new cubic NURBS curve and keeps the original.', icon='INFO')

    def execute(self, context):
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if source is None:
            return {'CANCELLED'}
        with runtime._override(source):
            if not self.poll(context) or self._state != _fit_target(context):
                self.report({'WARNING'}, 'Curve or destination changed. Open Fit B-spline again.')
                return {'CANCELLED'}
            return bpy.ops.curve.axismeld_fit_bspline('EXEC_DEFAULT', False, tolerance=self.tolerance)


class AXISMELD_OT_m3_deform(bpy.types.Operator):
    bl_idname = 'axismeld.m3_deform'
    bl_label = 'Configure Deformation'
    bl_options = {'REGISTER', 'UNDO'}

    kind: EnumProperty(items=[(item, item.replace('_', ' ').title(), '') for item in KINDS])
    strength: FloatProperty(name='Strength / Angle', default=0.5, min=-10.0, max=10.0)
    iterations: IntProperty(name='Iterations', default=3, min=1, max=100)
    axis: EnumProperty(items=[(axis, axis, '') for axis in 'XYZ'], default='Z')

    @classmethod
    def poll(cls, context):
        return bool(_source(context))

    def execute(self, context):
        if not _can_deform(context, self.kind):
            self.report({'WARNING'}, 'Select an editable mesh and the required valid target(s)')
            return {'CANCELLED'}
        obj = context.active_object
        modifier = None
        cage = cage_data = texture = group = None
        coordinates = None
        try:
            modifier = obj.modifiers.new('AxisMeld ' + self.kind.replace('_', ' ').title(),
                                         'SIMPLE_DEFORM' if self.kind in {'BEND', 'TWIST', 'TAPER', 'STRETCH'} else self.kind)
            if self.kind in {'BEND', 'TWIST', 'TAPER', 'STRETCH'}:
                modifier.deform_method = self.kind
                modifier.deform_axis = self.axis
                modifier.factor = self.strength
            elif self.kind == 'WAVE':
                modifier.height = self.strength
                modifier.width = 1.5
                modifier.speed = 0.0
                modifier.narrowness = 1.0
            elif self.kind == 'LATTICE':
                cage_data = bpy.data.lattices.new('AxisMeld Lattice')
                cage_data.points_u = cage_data.points_v = cage_data.points_w = 3
                cage = bpy.data.objects.new('AxisMeld Lattice', cage_data)
                context.collection.objects.link(cage)
                bounds = [Vector(v) for v in obj.bound_box]
                low = Vector(tuple(min(v[i] for v in bounds) for i in range(3)))
                high = Vector(tuple(max(v[i] for v in bounds) for i in range(3)))
                # Parenting preserves inherited shear, which assigning matrix_world
                # to a parentless object would lose during TRS decomposition.
                cage.parent = obj
                cage.matrix_parent_inverse = Matrix.Identity(4)
                cage.matrix_basis = (Matrix.Translation((low + high) * 0.5) @
                                     Matrix.Diagonal(tuple(max(high[i] - low[i], 0.01) * 1.05
                                                           for i in range(3)) + (1.0,)))
                modifier.object = cage
                for point in cage_data.points:
                    point.co_deform.x += self.strength * (point.co_deform.z + 0.5) ** 2
            elif self.kind in {'SHRINKWRAP', 'SURFACE_DEFORM', 'MESH_DEFORM'}:
                target = _targets(context, 'MESH')[0]
                if self.kind == 'SHRINKWRAP':
                    modifier.target = target
                    modifier.wrap_method = 'NEAREST_SURFACEPOINT'
                    modifier.offset = 0.05
                else:
                    if self.kind == 'MESH_DEFORM':
                        modifier.object = target
                        modifier.precision = 4
                        bind = bpy.ops.object.meshdeform_bind
                    else:
                        modifier.target = target
                        bind = bpy.ops.object.surfacedeform_bind
                    context.view_layer.update()
                    result = bind('EXEC_DEFAULT', False, modifier=modifier.name)
                    if result != {'FINISHED'} or not modifier.is_bound:
                        raise ValueError('Native binding failed; check target topology and enclosure')
            elif self.kind == 'CURVE':
                modifier.object = _targets(context, 'CURVE')[0]
                modifier.deform_axis = 'POS_' + self.axis
            elif self.kind == 'CORRECTIVE_SMOOTH':
                modifier.factor = self.strength
                modifier.iterations = self.iterations
                modifier.rest_source = 'BIND'
                modifier.use_only_smooth = True
                context.view_layer.update()
                result = bpy.ops.object.correctivesmooth_bind('EXEC_DEFAULT', False, modifier=modifier.name)
                if result != {'FINISHED'} or not modifier.is_bind:
                    raise ValueError('Corrective Smooth binding failed')
            elif self.kind == 'LAPLACIANDEFORM':
                group = obj.vertex_groups.new(name='AxisMeld Anchors')
                indices = [v.index for v in obj.data.vertices if v.select]
                group.add(indices, 1.0, 'REPLACE')
                modifier.vertex_group = group.name
                modifier.iterations = self.iterations
                context.view_layer.update()
                result = bpy.ops.object.laplaciandeform_bind('EXEC_DEFAULT', False, modifier=modifier.name)
                if result != {'FINISHED'} or not modifier.is_bind:
                    raise ValueError('Laplacian binding failed')
                coordinates = [v.co.copy() for v in obj.data.vertices]
                for index in indices:
                    obj.data.vertices[index].co.z += self.strength
                obj.data.update()
            elif self.kind in {'SMOOTH', 'LAPLACIANSMOOTH'}:
                if self.kind == 'SMOOTH':
                    modifier.factor = self.strength
                else:
                    modifier.lambda_factor = self.strength
                    modifier.use_volume_preserve = False
                modifier.iterations = self.iterations
            elif self.kind == 'CAST':
                modifier.factor = self.strength
                modifier.cast_type = 'SPHERE'
                modifier.radius = 1.0
            elif self.kind == 'DISPLACE':
                texture = bpy.data.textures.new('AxisMeld Deformation Noise', type='CLOUDS')
                # Default .25 samples the regular .5-unit Cube grid at noise lattice
                # points, all exactly midlevel .5. Avoid a neutral default result.
                texture.noise_scale = 0.37
                modifier.texture = texture
                modifier.texture_coords = 'GLOBAL'
                modifier.strength = self.strength
            elif self.kind == 'WARP':
                targets = sorted(_targets(context, 'EMPTY'), key=lambda item: item.name)
                modifier.object_from, modifier.object_to = targets
                modifier.strength = self.strength
                modifier.falloff_type = 'NONE'
            elif self.kind == 'SOLIDIFY':
                modifier.thickness = self.strength * 0.2
            context.view_layer.update()
            if self.kind == 'CURVE':
                wire_rest.remember(context, obj, modifier)
            elif self.kind == 'SURFACE_DEFORM':
                wrap_influences.remember(context, obj, modifier)
            return {'FINISHED'}
        except (RuntimeError, ValueError, TypeError, AttributeError) as exc:
            if coordinates:
                for vertex, co in zip(obj.data.vertices, coordinates):
                    vertex.co = co
            if modifier:
                obj.modifiers.remove(modifier)
            if group:
                obj.vertex_groups.remove(group)
            if cage:
                bpy.data.objects.remove(cage, do_unlink=True)
            if cage_data:
                bpy.data.lattices.remove(cage_data)
            if texture:
                bpy.data.textures.remove(texture)
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}


class AXISMELD_OT_m3_curve_geometry(bpy.types.Operator):
    bl_idname = 'axismeld.m3_curve_geometry'
    bl_label = 'Curve Geometry'
    bl_options = {'REGISTER', 'UNDO'}
    kind: EnumProperty(items=[('OFFSET', '2D Offset', ''), ('BEVEL', 'Round Bevel', ''), ('PROFILE', 'Selected Curve Profile', ''),
                              ('RESOLUTION', 'Sampling Resolution', '')])
    amount: FloatProperty(default=0.15, min=0.0, max=100.0)
    resolution: IntProperty(default=24, min=1, max=1024)

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.is_editable and obj.type in {'CURVE', 'SURFACE'} and obj.data.is_editable)

    def execute(self, context):
        data = context.active_object.data
        if self.kind == 'OFFSET':
            if context.active_object.type != 'CURVE' or data.dimensions != '2D':
                return {'CANCELLED'}
            data.offset = self.amount
        elif self.kind == 'BEVEL':
            data.bevel_mode = 'ROUND'
            data.bevel_depth = self.amount
            data.bevel_resolution = 3
        elif self.kind == 'PROFILE':
            if not _can_profile(context):
                return {'CANCELLED'}
            data.bevel_mode = 'OBJECT'
            data.bevel_object = _targets(context, 'CURVE')[0]
        else:
            data.resolution_u = data.resolution_v = self.resolution
            for spline in data.splines:
                spline.resolution_u = spline.resolution_v = self.resolution
        return {'FINISHED'}


def _shape_targets(context):
    obj = _source(context)
    targets = _targets(context, 'MESH') if obj else []
    if not targets or abs(obj.matrix_world.determinant()) < 1e-10 or (obj.data.shape_keys and not obj.data.shape_keys.use_relative):
        return False
    topology = tuple(tuple(face.vertices) for face in obj.data.polygons)
    edges = tuple(tuple(edge.vertices) for edge in obj.data.edges)
    return all(len(target.data.vertices) == len(obj.data.vertices) and
               tuple(tuple(face.vertices) for face in target.data.polygons) == topology and
               tuple(tuple(edge.vertices) for edge in target.data.edges) == edges for target in targets)


def _can_profile(context):
    obj = context.active_object
    targets = _targets(context, 'CURVE')
    return bool(obj and obj.type == 'CURVE' and obj.data.is_editable and len(targets) == 1
                and targets[0].data.splines and targets[0].data.bevel_object != obj)


class AXISMELD_OT_m3_shape_targets(bpy.types.Operator):
    bl_idname = 'axismeld.m3_shape_targets'
    bl_label = 'Selected Meshes to Shape Keys'
    bl_options = {'REGISTER', 'UNDO'}
    value: FloatProperty(name='First Target Influence', default=1.0, min=0.0, max=1.0)

    @classmethod
    def poll(cls, context):
        return bool(_shape_targets(context))

    def execute(self, context):
        if not self.poll(context):
            return {'CANCELLED'}
        obj = context.active_object
        created = []
        try:
            if not obj.data.shape_keys:
                created.append(obj.shape_key_add(name='Basis', from_mix=False))
            for index, target in enumerate(_targets(context, 'MESH')):
                key = obj.shape_key_add(name=target.name, from_mix=False)
                created.append(key)
                matrix = obj.matrix_world.inverted() @ target.matrix_world
                for point, vertex in zip(key.data, target.data.vertices):
                    point.co = matrix @ vertex.co
                key.value = self.value if index == 0 else 0.0
            obj.active_shape_key_index = len(obj.data.shape_keys.key_blocks) - len(_targets(context, 'MESH'))
            return {'FINISHED'}
        except (RuntimeError, ValueError) as exc:
            for key in reversed(created):
                obj.shape_key_remove(key)
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}


def _valid_cyclic_axis(count, order, bezier, endpoint):
    # Both outcomes must satisfy BKE's nurb_check_valid, regardless of current state.
    return (2 <= order <= count and
            (not bezier or (count % (order - 1) == 0 and (endpoint or count > order))))


def _can_convert_triples(context, target):
    obj = context.active_object
    if (context.mode != 'EDIT_CURVE' or not obj or obj != context.edit_object or obj.type != 'CURVE'
            or len(context.objects_in_mode) != 1 or not obj.is_editable or obj.library
            or obj.override_library or obj.modifiers or obj.animation_data):
        return False
    data = obj.data
    if (not data.is_editable or data.library or data.override_library or data.users != 1
            or data.shape_keys or data.animation_data or len(data.splines) != 1
            or data.bevel_object or data.taper_object or data.bevel_depth or data.extrude or data.offset
            or data.bevel_factor_start != 0 or data.bevel_factor_end != 1 or data.use_path):
        return False
    row = data.splines[0]
    if row.hide or row.use_cyclic_u:
        return False
    if target == 'NURBS':
        points = row.bezier_points
        if row.type != 'BEZIER' or len(points) < 2:
            return False
        if not all(p.select_control_point and p.select_left_handle and p.select_right_handle for p in points):
            return False
    elif target == 'BEZIER':
        points = row.points
        if (row.type != 'NURBS' or row.point_count_v != 1 or row.order_u != 4
                or not row.use_bezier_u or row.use_endpoint_u or len(points) < 6 or len(points) % 3):
            return False
        if not all(p.select and p.weight == 1.0 for p in points):
            return False
    else:
        return False
    radius, goal = points[0].radius, points[0].weight_softbody
    return all(not p.hide and not p.tilt and p.radius == radius and p.weight_softbody == goal
               for p in points) and not obj.children


class AXISMELD_OT_convert_curve_triples(bpy.types.Operator):
    bl_idname = 'axismeld.convert_curve_triples'
    bl_label = 'Convert Curve Control Points'
    bl_options = {'UNDO', 'INTERNAL'}

    target: EnumProperty(items=(('BEZIER', 'Bézier', ''), ('NURBS', 'NURBS', '')), options={'HIDDEN'})

    def execute(self, context):
        if not self.properties.is_property_set('target') or not _can_convert_triples(context, self.target):
            return {'CANCELLED'}
        # Check ID references on commit only. External users can address individual points.
        ob = context.edit_object
        refs = bpy.data.user_map(subset={ob, ob.data})
        for owner in refs.get(ob, set()) | refs.get(ob.data, set()):
            if owner == ob:
                continue
            if isinstance(owner, (bpy.types.Scene, bpy.types.Collection)):
                animation = getattr(owner, 'animation_data', None)
                if not animation or not animation.drivers:
                    continue
            self.report({'WARNING'}, 'Another data-block depends on this curve')
            return {'CANCELLED'}
        # The native default discards Bézier handles even when targeting NURBS.
        return bpy.ops.curve.spline_type_set('EXEC_DEFAULT', False, type=self.target, use_handles=True)


def _can_choose_open_close(context):
    active = context.edit_object
    if context.mode != 'EDIT_SURFACE' or not active or active != context.active_object:
        return False
    # Invoke inspects only the active object, but exec visits every edited data-block.
    # A selected one-row NURBS would silently toggle U even when the user chooses V.
    active_selected = False
    for obj in context.objects_in_mode:
        if obj.type != 'SURFACE' or obj.mode != 'EDIT' or not obj.is_editable or not obj.data.is_editable:
            return False
        for spline in obj.data.splines:
            if spline.type != 'NURBS':
                return False
            if not any(point.select for point in spline.points):
                continue
            u, v = spline.point_count_u, spline.point_count_v
            if (spline.hide or len(spline.points) != u * v or any(point.hide for point in spline.points)
                    or not _valid_cyclic_axis(u, spline.order_u, spline.use_bezier_u, spline.use_endpoint_u)
                    or not _valid_cyclic_axis(v, spline.order_v, spline.use_bezier_v, spline.use_endpoint_v)):
                return False
            if obj == active:
                active_selected = True
    return active_selected


def _selected_points(context):
    obj = context.active_object
    if not obj or not obj.is_editable or obj.mode != 'EDIT' or not obj.data or not obj.data.is_editable:
        return False
    if obj.type == 'MESH':
        import bmesh
        return any(v.select for v in bmesh.from_edit_mesh(obj.data).verts)
    if obj.type in {'CURVE', 'SURFACE'}:
        return any(p.select_control_point for s in obj.data.splines for p in s.bezier_points) or any(
            p.select for s in obj.data.splines for p in s.points)
    return False


class AXISMELD_OT_m3_hook(bpy.types.Operator):
    bl_idname = 'axismeld.m3_hook'
    bl_label = 'Hook Selected Points'
    bl_options = {'REGISTER', 'UNDO'}
    offset: FloatProperty(name='Controller Z Offset', default=0.25, min=-100.0, max=100.0)

    @classmethod
    def poll(cls, context):
        return _selected_points(context)

    def execute(self, context):
        obj = context.active_object
        if not self.poll(context):
            return {'CANCELLED'}
        before = {modifier.as_pointer() for modifier in obj.modifiers}
        objects_before = {item.as_pointer() for item in bpy.data.objects}
        try:
            result = bpy.ops.object.hook_add_newob('EXEC_DEFAULT', False)
            hook = next((m for m in obj.modifiers if m.as_pointer() not in before and m.type == 'HOOK'), None)
            if result != {'FINISHED'} or not hook or not hook.object:
                raise ValueError('Native Hook did not create a valid controller')
            hook.object.location.z += self.offset
            return {'FINISHED'}
        except (RuntimeError, ValueError, TypeError, AttributeError) as exc:
            for modifier in tuple(obj.modifiers):
                if modifier.as_pointer() not in before:
                    obj.modifiers.remove(modifier)
            for item in tuple(bpy.data.objects):
                if item.as_pointer() not in objects_before:
                    bpy.data.objects.remove(item, do_unlink=True)
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}


def _modifier(context, kind):
    obj = context.active_object
    if not obj or not obj.is_editable:
        return None
    active = obj.modifiers.active
    if active and active.type == kind:
        return active
    modifiers = [m for m in obj.modifiers if m.type == kind]
    return modifiers[0] if len(modifiers) == 1 else None


def _can_manage(context, kind, action):
    allowed = {'HOOK': {'ASSIGN', 'RESET'}, 'SHRINKWRAP': {'SET_TARGET', 'CLEAR_TARGET'},
               'CURVE': {'SET_TARGET'}, 'SURFACE_DEFORM': {'BIND', 'UNBIND'},
               'MESH_DEFORM': {'BIND', 'UNBIND'}}
    if action not in allowed.get(kind, set()):
        return False
    modifier = _modifier(context, kind)
    if not modifier:
        return False
    if kind == 'HOOK':
        return _selected_points(context) and bool(modifier.object)
    if not _source(context):
        return False
    if action == 'SET_TARGET':
        return _can_deform(context, kind)
    if action == 'CLEAR_TARGET':
        return bool(modifier.target) if kind == 'SHRINKWRAP' else False
    if action == 'UNBIND':
        return bool(modifier.is_bound)
    target = modifier.object if kind == 'MESH_DEFORM' else modifier.target
    return bool(target and target.type == 'MESH' and target.data.polygons and not modifier.is_bound)


class AXISMELD_OT_m3_deform_manage(bpy.types.Operator):
    bl_idname = 'axismeld.m3_deform_manage'
    bl_label = 'Deformation Target / Binding'
    bl_options = {'REGISTER', 'UNDO'}
    kind: EnumProperty(items=[(kind, kind.replace('_', ' ').title(), '')
                             for kind in ('SHRINKWRAP', 'SURFACE_DEFORM', 'MESH_DEFORM', 'CURVE', 'HOOK')])
    action: EnumProperty(items=[(action, action.replace('_', ' ').title(), '')
                               for action in ('SET_TARGET', 'CLEAR_TARGET', 'BIND', 'UNBIND', 'ASSIGN', 'RESET')])

    @classmethod
    def poll(cls, context):
        return bool(context.active_object and context.active_object.is_editable)

    def execute(self, context):
        if not _can_manage(context, self.kind, self.action):
            return {'CANCELLED'}
        modifier = _modifier(context, self.kind)
        if self.kind == 'HOOK':
            operator = bpy.ops.object.hook_assign if self.action == 'ASSIGN' else bpy.ops.object.hook_reset
            return operator('EXEC_DEFAULT', False, modifier=modifier.name)
        if self.action == 'CLEAR_TARGET':
            modifier.target = None
        elif self.action == 'SET_TARGET':
            target = _targets(context, 'CURVE' if self.kind == 'CURVE' else 'MESH')[0]
            if self.kind == 'CURVE':
                modifier.object = target
            elif self.kind == 'SHRINKWRAP':
                modifier.target = target
            else:
                return {'CANCELLED'}
        else:
            bind = bpy.ops.object.meshdeform_bind if self.kind == 'MESH_DEFORM' else bpy.ops.object.surfacedeform_bind
            result = bind('EXEC_DEFAULT', False, modifier=modifier.name)
            if result != {'FINISHED'}:
                return {'CANCELLED'}
        return {'FINISHED'}


DEFORM_IDS = {'bend': 'BEND', 'twist': 'TWIST', 'taper': 'TAPER', 'stretch': 'STRETCH',
              'wave': 'WAVE', 'lattice': 'LATTICE', 'shrinkwrap': 'SHRINKWRAP', 'curve': 'CURVE',
              'surface_bind': 'SURFACE_DEFORM', 'mesh_bind': 'MESH_DEFORM',
              'corrective_smooth': 'CORRECTIVE_SMOOTH', 'laplacian': 'LAPLACIANDEFORM',
              'smooth': 'SMOOTH', 'laplacian_smooth': 'LAPLACIANSMOOTH', 'cast': 'CAST',
              'displace': 'DISPLACE', 'warp': 'WARP', 'solidify': 'SOLIDIFY'}
COMMAND_POLLS = {'deform.' + key: (lambda context, kind=kind: _can_deform(context, kind))
                 for key, kind in DEFORM_IDS.items()}
COMMAND_POLLS.update({
    'deform.wire_reference': wire_rest.AXISMELD_OT_wire_rest.poll,
    'deform.wire_reset': wire_rest.AXISMELD_OT_wire_rest.poll,
    'deform.wire_detach': wire_rest.AXISMELD_OT_wire_rest.poll,
    'curve.pen': lambda c: bool(c.active_object and c.active_object.type == 'CURVE' and
                               c.active_object.is_editable and c.active_object.data.is_editable),
    'curve.draw': lambda c: bool(c.active_object and c.active_object.type == 'CURVE' and
                                c.active_object.is_editable and c.active_object.data.is_editable),
    'deform.add_tweak': tweak_layer.AXISMELD_OT_add_tweak.poll,
    'deform.shape_mask_groups': shape_mask_groups.AXISMELD_OT_shape_mask_groups.poll,
    'deform.tension_copy': tension_copy.AXISMELD_OT_tension_copy.poll,
    'deform.tension_copy.options': tension_copy.AXISMELD_OT_tension_copy.poll,
    'deform.rigid_translation_copy': rigid_translation.AXISMELD_OT_rigid_translation_copy.poll,
    'deform.display_input_wire': lambda c: intermediate_source.available(c, True),
    'deform.hide_input_wire': lambda c: intermediate_source.available(c, False),
    'deform.shape_key_join': _shape_targets,
    'deform.export_weights': weight_io.AXISMELD_OT_export_weights.poll,
    'deform.import_weights': weight_io.AXISMELD_OT_import_weights.poll,
    'deform.hook_selected': _selected_points,
    'surface.sweep_profile': _can_profile,
    'surface.choose_open_close': _can_choose_open_close,
    'curve.nurbs_to_bezier': lambda c: _can_convert_triples(c, 'BEZIER'),
    'curve.bezier_to_nurbs': lambda c: _can_convert_triples(c, 'NURBS'),
    'curve.offset_geometry': lambda c: bool(c.active_object and c.active_object.type == 'CURVE'
                                            and c.active_object.data.is_editable and c.active_object.data.dimensions == '2D'),
})
for _id in ('auto', 'vector', 'aligned', 'free'):
    COMMAND_POLLS['curve.handle_' + _id] = lambda c: bool(c.active_object and c.active_object.type == 'CURVE' and
        _selected_points(c) and
        any(p.select_control_point or p.select_left_handle or p.select_right_handle
            for s in c.active_object.data.splines for p in s.bezier_points))
_selected_curve_ids = ('duplicate', 'attach_segments', 'detach', 'separate', 'open_close', 'extrude',
                       'subdivide', 'reverse', 'smooth', 'delete_points')
for _prefix in ('curve.', 'surface.'):
    for _id in _selected_curve_ids:
        COMMAND_POLLS[_prefix + _id] = _selected_points
for _id in ('spline_bezier', 'spline_nurbs', 'spline_poly', 'smooth_tilt', 'smooth_radius',
            'smooth_weight', 'tilt', 'clear_tilt', 'recalculate_handles', 'radius', 'weight',
            'decimate', 'dissolve_points', 'delete_segments'):
    COMMAND_POLLS['curve.' + _id] = _selected_points
COMMAND_POLLS.update(wrap_influences.COMMAND_POLLS)
COMMAND_POLLS.update(surface_fillet.COMMAND_POLLS)
COMMAND_POLLS.update(surface_round.COMMAND_POLLS)
COMMAND_POLLS.update(surface_blend.COMMAND_POLLS)
COMMAND_POLLS.update(wire_controls.COMMAND_POLLS)
COMMAND_POLLS.update(inner_shrinkwrap.COMMAND_POLLS)
COMMAND_POLLS.update(shape_bake.COMMAND_POLLS)
COMMAND_POLLS.update(surface_section.COMMAND_POLLS)
COMMAND_POLLS.update(surface_project.COMMAND_POLLS)
COMMAND_POLLS.update(surface_curve_edit.COMMAND_POLLS)
COMMAND_POLLS.update(surface_trim.COMMAND_POLLS)
COMMAND_POLLS.update(surface_handles.COMMAND_POLLS)
COMMAND_POLLS.update(surface_solid.COMMAND_POLLS)
COMMAND_POLLS.update(subdiv_copy.COMMAND_POLLS)
COMMAND_POLLS.update(surface_seams.COMMAND_POLLS)
COMMAND_POLLS.update(wire_holder.COMMAND_POLLS)
COMMAND_POLLS[stitch_evaluation.COMMAND] = stitch_evaluation.AXISMELD_OT_stitch_evaluation.poll
COMMAND_POLLS.update(subdiv_surface.COMMAND_POLLS)
COMMAND_POLLS.update(surface_copy.COMMAND_POLLS)
COMMAND_POLLS.update(surface_rails.COMMAND_POLLS)
COMMAND_POLLS.update(surface_boundary.COMMAND_POLLS)
COMMAND_POLLS.update(surface_loft.COMMAND_POLLS)
COMMAND_POLLS.update(surface_planar.COMMAND_POLLS)
COMMAND_POLLS.update(surface_bevel.COMMAND_POLLS)
COMMAND_POLLS.update(surface_tangent.COMMAND_POLLS)
COMMAND_POLLS.update(surface_tangent_edit.COMMAND_POLLS)
COMMAND_POLLS.update(soft_mod.COMMAND_POLLS)
COMMAND_POLLS.update(deformer_members.COMMAND_POLLS)
COMMAND_POLLS.update(curve_hardness.COMMAND_POLLS)
COMMAND_POLLS.update(curve_align.COMMAND_POLLS)
COMMAND_POLLS.update(curve_fillet.COMMAND_POLLS)
COMMAND_POLLS.update(curve_intersections.COMMAND_POLLS)
COMMAND_POLLS.update(curve_smoothing.COMMAND_POLLS)
COMMAND_POLLS['surface.open_close_v'] = _selected_points
COMMAND_POLLS['surface.revolve'] = lambda c: bool(c.active_object and c.active_object.type == 'SURFACE') and _selected_points(c) and any(
    s.type == 'NURBS' and s.point_count_v == 1 and any(p.select for p in s.points)
    for s in c.active_object.data.splines)
for _kind in ('surface', 'mesh'):
    for _action in ('bind', 'unbind'):
        COMMAND_POLLS['deform.' + _kind + '_' + _action + '_existing'] = (
            lambda c, kind=_kind.upper() + '_DEFORM', action=_action.upper(): _can_manage(c, kind, action))
for _id, _kind, _action in (
        ('shrinkwrap_target', 'SHRINKWRAP', 'SET_TARGET'),
        ('shrinkwrap_clear', 'SHRINKWRAP', 'CLEAR_TARGET'),
        ('curve_target', 'CURVE', 'SET_TARGET'), ('hook_assign', 'HOOK', 'ASSIGN'), ('hook_reset', 'HOOK', 'RESET')):
    COMMAND_POLLS['deform.' + _id] = lambda c, kind=_kind, action=_action: _can_manage(c, kind, action)
for _id in ('curve.bevel_geometry', 'curve.resolution', 'surface.resolution'):
    COMMAND_POLLS[_id] = lambda c, kind='SURFACE' if _id.startswith('surface') else 'CURVE': bool(
        c.active_object and c.active_object.type == kind and c.active_object.data.is_editable)
def command_state(context, command):
    return stitch_evaluation.state(context) if command == stitch_evaluation.COMMAND else None


classes = (*wrap_influences.classes, *wire_rest.classes, *wire_controls.classes, *shape_swap.classes, *surface_copy.classes, *surface_tangent.classes, *surface_tangent_edit.classes, *curve_hardness.classes, *curve_align.classes, *curve_intersections.classes, *point_on_curve.classes, *project_curve.classes, *surface_bevel.classes, *curve_fillet.classes, *curve_smoothing.classes,
           *subdiv_copy.classes, *surface_fillet.classes, *surface_blend.classes, *surface_round.classes, *surface_section.classes, *surface_project.classes,
           *surface_curve_edit.classes, *surface_trim.classes, *surface_handles.classes, *surface_solid.classes, *surface_seams.classes, *subdiv_surface.classes, *surface_rails.classes, *surface_boundary.classes, *surface_loft.classes, *surface_planar.classes,
           AXISMELD_OT_convert_curve_triples, AXISMELD_OT_fit_bspline, AXISMELD_OT_rebuild_curve,
           AXISMELD_OT_m3_deform, AXISMELD_OT_m3_curve_geometry,
           *deformer_members.classes, *soft_mod.classes, *tweak_layer.classes, *weight_io.classes,
           *tension_copy.classes, *rigid_translation.classes, *inner_shrinkwrap.classes, *shape_mask_groups.classes, *shape_bake.classes,
           *intermediate_source.classes, *wire_holder.classes, *stitch_evaluation.classes,
           AXISMELD_OT_m3_shape_targets, AXISMELD_OT_m3_hook, AXISMELD_OT_m3_deform_manage)
