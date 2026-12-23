# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounded Common adapters. Each compound geometry operation owns exactly one undo."""
import bpy
from bpy.props import EnumProperty, FloatProperty, FloatVectorProperty, IntProperty, StringProperty
from bpy.types import Operator
from mathutils import Matrix, Vector

from .duplicate_special import OBJECT_OT_axismeld_m3_duplicate_special
from .object_annotation import VIEW3D_OT_axismeld_m3_object_annotation
from . import camera_cuts, plugin_vr_shapes
from . import parameter_pick, position_markers
from .construction_visibility import (
    VIEW3D_OT_axismeld_m3_construction_visibility, VIEW3D_OT_axismeld_m3_control_visibility, VIEW3D_OT_axismeld_m3_wrap_visibility,
)
from . import cluster_curve, contiguous_options, euler_order, face_corners, similar_options
from . import transform_options
from .euler_order import OBJECT_OT_axismeld_m3_reorder_rotation, OBJECT_OT_axismeld_m3_rotation_order
from . import custom_axis_ops
from . import group_options, joint_size, manual_lods, model_lods, parent_options
from . import jiggle_cache, jiggle, pose_correction, pose_interpolator, scene_assembly, transfer_attribute_options, view_target_filters
from . import align_objects_options, align_tool, normal_move_options, point_to_point
from . import bounds_options, convert_preview, convert_type_displace, display_options, edges_to_curve, pivot_options
from . import asset_attach, asset_controls, asset_fields, asset_locks, asset_nodes, asset_templates
from . import simulation_view
from . import expression_view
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
from . import stroke_path
from . import rigid_view
from . import stroke_preview
from . import ink_tubes
from . import script_paint
from . import ml_deformer
from . import animation_snapshots
from . import constraint_mute, prune_groups, sculpt_cast, wrinkle
from . import hair_mesh, liquid_mesh, point_mesh
from . import joint_mask, mask_return, mask_select, object_walk, particle_mask, pixel_move
from . import asset_members, create_asset, create_camera, create_light, create_set, curve_create_options, free_image_plane
from . import illustrator_create, stroke_convert, stroke_nurbs, texture_to_geometry
from . import attribute_sample_options, display_gizmos, select_bones, visibility_families, volume_primitives, world_light
from . import component_visibility, nurbs_display_options, visibility_options
from . import replace_options, snap_together_options, universal_options
from . import type_tool
from .translations import iface
from . import match_options, node_evaluation, selection_by_type_ui
from . import surface_border, surface_cv_visibility, surface_hull
from . import object_picking
from . import default_manipulator
from .match_pivots import TRANSFORM_OT_axismeld_m3_match_pivots
from .bake_pivot import TRANSFORM_OT_axismeld_m3_bake_pivot
from .polygon_extras import MESH_OT_axismeld_m3_polygon_extra
from . import nurbs_primitives
from .point_to_point import (
    TRANSFORM_OT_axismeld_m3_point_to_point, TRANSFORM_OT_axismeld_m3_two_points, TRANSFORM_OT_axismeld_m3_three_points,
)
from . import window_elements
from .viewport_roles import supported_mask as supported_role_mask
from .modeling_common import (ADAPTED_VIEWPORT_FILTERS, ALL, SETTINGS, SPECS, VIEWPORT_FILTERS,
                              VIEWPORT_ROLES, WORKSPACE_BARS, WINDOW_UI_COMMANDS)


def _object_mode(context):
    return bool(context.mode == 'OBJECT' and context.scene and context.scene.is_editable)


def _selected(context):
    return tuple(context.selected_objects)


def _editable(objects):
    return bool(objects) and all(obj.is_editable for obj in objects)


def _has_animation(obj):
    data = obj.animation_data
    return bool(data and (data.drivers or data.action or data.nla_tracks))


def _object_selection(context):
    return _object_mode(context) and _editable(_selected(context))


def _restore_selection(context, selected, active):
    context.view_layer.update()
    for obj in context.view_layer.objects:
        if obj is not None:
            obj.select_set(obj in selected)
    context.view_layer.objects.active = active


def _parent_state(objects):
    return {obj: (obj.parent, obj.parent_type, obj.parent_bone, obj.matrix_parent_inverse.copy(),
                  obj.matrix_basis.copy()) for obj in objects}


def _restore_parents(states):
    for obj, (parent, kind, bone, inverse, basis) in states.items():
        obj.parent = parent
        obj.parent_type = kind
        obj.parent_bone = bone
        obj.matrix_parent_inverse = inverse
        obj.matrix_basis = basis


def _plain_parentable(objects):
    return all(not obj.constraints and (obj.parent is None or
               (obj.parent_type == 'OBJECT' and abs(obj.parent.matrix_world.determinant()) > 1e-10))
               for obj in objects)


class OBJECT_OT_axismeld_m3_group(Operator):
    bl_idname = 'object.axismeld_m3_group'
    bl_label = 'Group Objects'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return (_object_selection(context) and context.scene.collection.is_editable and
                _plain_parentable(_selected(context)))

    def execute(self, context):
        selected = _selected(context)
        active = context.view_layer.objects.active
        selected_set = set(selected)
        roots = []
        for obj in selected:
            parent = obj.parent
            while parent is not None and parent not in selected_set:
                parent = parent.parent
            if parent is None:
                roots.append(obj)
        states = _parent_state(roots)
        parent = roots[0].parent
        if any(obj.parent != parent for obj in roots):
            parent = None
        group = None
        try:
            group = bpy.data.objects.new('Group', None)
            group.empty_display_type = 'GROUP'
            context.scene.collection.objects.link(group)
            group.parent = parent
            center = sum((obj.matrix_world.translation for obj in roots), Vector()) / len(roots)
            group_world = Matrix.Translation(center)
            group.matrix_parent_inverse = parent.matrix_world.inverted_safe() if parent else Matrix.Identity(4)
            group.matrix_basis = group_world
            for obj in roots:
                parent_transform = obj.parent.matrix_world @ obj.matrix_parent_inverse if obj.parent else Matrix.Identity(4)
                obj.parent = group
                obj.parent_type = 'OBJECT'
                obj.matrix_parent_inverse = group_world.inverted() @ parent_transform
            _restore_selection(context, {group}, group)
        except Exception as error:
            _restore_parents(states)
            if group is not None:
                bpy.data.objects.remove(group, do_unlink=True)
            _restore_selection(context, set(selected), active)
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


def _ungroupable(context):
    selected = _selected(context)
    return (_object_mode(context) and _editable(selected) and
            all(obj.type == 'EMPTY' and obj.instance_type == 'NONE' and obj.children for obj in selected) and
            all(child.is_editable for group in selected for child in group.children) and
            _plain_parentable(child for group in selected for child in group.children) and
            _ungroup_matrices_supported(selected))


def _matrix_has_shear(matrix):
    location, rotation, scale = matrix.decompose()
    restored = Matrix.LocRotScale(location, rotation, scale)
    return any(abs(matrix[row][column] - restored[row][column]) > 1e-5
               for row in range(3) for column in range(3))


def _ungroup_matrices_supported(groups):
    # Blender unparented objects can store only TRS. Refuse an operation that
    # would require discarding existing shear when no surviving parent remains.
    groups = set(groups)
    for group in groups:
        for child in group.children:
            if child in groups:
                continue
            parent = child.parent
            while parent in groups:
                parent = parent.parent
            if parent is not None and abs(parent.matrix_world.determinant()) <= 1e-10:
                return False
            if parent is None and _matrix_has_shear(child.matrix_world):
                return False
    return True


class OBJECT_OT_axismeld_m3_ungroup(Operator):
    bl_idname = 'object.axismeld_m3_ungroup'
    bl_label = 'Ungroup Empty Parents'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _ungroupable(context)

    def execute(self, context):
        groups = set(_selected(context))
        children = {child for group in groups for child in group.children if child not in groups}
        states = _parent_state(children)
        try:
            # All targets were validated before edits; detach before deleting any parent.
            for child in children:
                parent = child.parent
                while parent in groups:
                    parent = parent.parent
                world = child.matrix_world.copy()
                parent_transform = child.parent.matrix_world @ child.matrix_parent_inverse
                child.parent = parent
                child.parent_type = 'OBJECT'
                if parent:
                    child.matrix_parent_inverse = parent.matrix_world.inverted() @ parent_transform
                else:
                    # Parent inverse is ignored without a parent. Exact shear is not
                    # representable as object TRS; such targets are rejected by poll.
                    child.matrix_parent_inverse = Matrix.Identity(4)
                    child.matrix_world = world
        except Exception as error:
            _restore_parents(states)
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        for group in groups:
            bpy.data.objects.remove(group, do_unlink=True)
        active = sorted(children, key=lambda obj: obj.name)[0] if children else None
        _restore_selection(context, children, active)
        return {'FINISHED'}


class TRANSFORM_OT_axismeld_m3_match(Operator):
    bl_idname = 'transform.axismeld_m3_match'
    bl_label = 'Match or Reset Transforms'
    bl_options = {'REGISTER', 'UNDO'}

    action: EnumProperty(items=[(key, label, '') for key, label in (
        ('ALL', 'All'), ('LOCATION', 'Location'), ('ROTATION', 'Rotation'), ('SCALE', 'Scale'), ('RESET', 'Reset'))])

    @classmethod
    def poll(cls, context):
        return _object_selection(context)

    def execute(self, context):
        if not _match_poll(context, self.action):
            return {'CANCELLED'}
        objects = _selected(context)
        target = context.view_layer.objects.active
        if self.action != 'RESET' and (target not in objects or len(objects) < 2):
            return {'CANCELLED'}
        before = {obj: obj.matrix_basis.copy() for obj in objects}
        try:
            if self.action == 'RESET':
                for obj in objects:
                    obj.location = (0.0, 0.0, 0.0)
                    if obj.rotation_mode == 'QUATERNION':
                        obj.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
                    elif obj.rotation_mode == 'AXIS_ANGLE':
                        obj.rotation_axis_angle = (0.0, 0.0, 1.0, 0.0)
                    else:
                        obj.rotation_euler = (0.0, 0.0, 0.0)
                    obj.scale = (1.0, 1.0, 1.0)
            else:
                target_world = target.matrix_world.copy()
                target_loc, target_rot, target_scale = target_world.decompose()
                for obj in objects:
                    if obj == target:
                        continue
                    if self.action == 'ALL':
                        obj.matrix_world = target_world
                    elif self.action == 'LOCATION':
                        world = obj.matrix_world.copy()
                        world.translation = target_loc
                        obj.matrix_world = world
                    else:
                        loc, rot, scale = obj.matrix_world.decompose()
                        obj.matrix_world = Matrix.LocRotScale(
                            target_loc if self.action == 'LOCATION' else loc,
                            target_rot if self.action == 'ROTATION' else rot,
                            target_scale if self.action == 'SCALE' else scale)
        except Exception as error:
            for obj, matrix in before.items():
                obj.matrix_basis = matrix
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


def _match_poll(context, action):
    if not _object_selection(context):
        return False
    objects = _selected(context)
    if any(obj.constraints or (obj.animation_data and obj.animation_data.drivers) for obj in objects):
        return False
    if action == 'RESET':
        return True
    target = context.active_object
    if target not in objects or len(objects) < 2:
        return False
    target_world = target.matrix_world
    target_location, target_rotation, target_scale = target_world.decompose()
    for obj in objects:
        if obj == target:
            continue
        if obj.parent and (obj.parent_type != 'OBJECT' or abs(obj.parent.matrix_world.determinant()) <= 1e-10):
            return False
        if action == 'LOCATION':
            continue
        if action == 'ALL':
            desired = target_world
        else:
            location, rotation, scale = obj.matrix_world.decompose()
            desired = Matrix.LocRotScale(location, target_rotation if action == 'ROTATION' else rotation,
                                        target_scale if action == 'SCALE' else scale)
        parent_transform = obj.parent.matrix_world @ obj.matrix_parent_inverse if obj.parent else Matrix.Identity(4)
        if abs(parent_transform.determinant()) <= 1e-10 or _matrix_has_shear(parent_transform.inverted() @ desired):
            return False
    return True


def _copy_objects():
    return bpy.ops.view3d.copybuffer('EXEC_DEFAULT', False)


class MESH_OT_axismeld_m3_cut(Operator):
    bl_idname = 'mesh.axismeld_m3_cut'
    bl_label = 'Cut Objects'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _object_selection(context) and bpy.ops.view3d.copybuffer.poll() and bpy.ops.object.delete.poll()

    def execute(self, _context):
        # No delete is attempted if the clipboard operation failed or was cancelled.
        if _copy_objects() != {'FINISHED'}:
            return {'CANCELLED'}
        return bpy.ops.object.delete('EXEC_DEFAULT', False, use_global=False)


def _last_duplicate(context):
    operators = context.window_manager.operators
    return bool(operators and operators[-1].bl_idname in {
        'OBJECT_OT_duplicate_move', 'MESH_OT_duplicate_move', 'CURVE_OT_duplicate_move'})


class OBJECT_OT_axismeld_m3_duplicate_repeat(Operator):
    bl_idname = 'object.axismeld_m3_duplicate_repeat'
    bl_label = 'Repeat Duplicate Transform'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return _last_duplicate(context) and bpy.ops.screen.repeat_last.poll()

    def invoke(self, _context, _event):
        # Let the repeated native operator own its undo step (WM_operator_call_py).
        return bpy.ops.screen.repeat_last('INVOKE_DEFAULT', True)


class MESH_OT_axismeld_m3_delete_components(Operator):
    bl_idname = 'mesh.axismeld_m3_delete_components'
    bl_label = 'Delete Components'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode in {'EDIT_MESH', 'EDIT_CURVE', 'EDIT_SURFACE'}

    confirmation: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @staticmethod
    def _chinese(context):
        view = context.preferences.view
        return view.use_translate_interface and view.language.startswith('zh')

    def _changed(self, context):
        self.report({'WARNING'}, '独立显示范围或选区已改变，请重新删除' if self._chinese(context) else
                    'Isolation or selection changed. Choose Delete again')
        return {'CANCELLED'}

    def invoke(self, context, event):
        from . import face_isolation

        try:
            impact = face_isolation.delete_impact(context)
        except (AttributeError, IndexError, ReferenceError, RuntimeError, TypeError, ValueError):
            return self._changed(context)
        if impact is None:
            return self.execute(context)
        count, loose, self.confirmation = impact
        chinese = self._chinese(context)
        parts = []
        if count:
            parts.append(f'{count} 个面' if chinese else f'{count} face' + ('s' if count != 1 else ''))
        if loose:
            parts.append(f'{loose} 个松散元素' if chinese else
                         f'{loose} loose element' + ('s' if loose != 1 else ''))
        message = ('将删除范围外的' + '、'.join(parts) if chinese else
                   'Outside this view: ' + ', '.join(parts))
        return context.window_manager.invoke_confirm(
            self, event, title='删除独立显示范围外的内容？' if chinese else 'Delete outside isolation?',
            message=message, confirm_text='删除' if chinese else 'Delete', icon='WARNING', translate=False)

    def execute(self, context):
        from . import face_isolation

        # Screen Repeat Last goes straight to exec, reusing the prior operator.
        # A previous confirmation never authorizes another destructive action.
        repeat = self.options.is_repeat_last
        if repeat or self.confirmation:
            try:
                impact = face_isolation.delete_impact(context)
            except (AttributeError, IndexError, ReferenceError, RuntimeError, TypeError, ValueError):
                return self._changed(context)
            if repeat:
                if impact:
                    self.report({'WARNING'}, '重复操作会删除独立显示范围外的内容，请按 Delete 确认'
                                if self._chinese(context) else
                                'Repeat would delete outside isolation. Press Delete to confirm')
                    return {'CANCELLED'}
            elif not impact or impact[2] != self.confirmation:
                return self._changed(context)
        if context.mode == 'EDIT_MESH':
            kind = face_isolation.delete_kind(context.tool_settings.mesh_select_mode)
            return bpy.ops.mesh.delete('EXEC_DEFAULT', False, type=kind)
        return bpy.ops.curve.delete('EXEC_DEFAULT', False, type='VERT')


def _select_controller_targets(operator, context, action):
    if getattr(context.space_data, 'type', '') != 'VIEW_3D':
        return {'CANCELLED'}
    layer = context.view_layer
    # Like native Select Grouped > Hook, but across owners. Bone subtargets
    # must not turn into a request to select an entire armature.
    if action == 'SPHERE_CAST_TARGETS':
        from .display_targets import target_objects
        controllers = target_objects(layer, 'SPHERE_CAST')
    elif action == 'CURVE_TARGETS':
        controllers = {mod.object for owner in layer.objects for mod in owner.modifiers
                       if mod.type == 'CURVE' and mod.object is not None and
                       mod.object.type == 'CURVE' and mod.object != owner}
    else:
        controllers = {mod.object for owner in layer.objects for mod in owner.modifiers
                       if mod.type == 'HOOK' and mod.object is not None and not mod.subtarget}
    eligible = tuple(context.selectable_objects)
    targets = controllers.intersection(eligible)
    if not targets:
        view = context.preferences.view
        zh = view.use_translate_interface and view.language.startswith('zh')
        if action == 'SPHERE_CAST_TARGETS':
            operator.report({'INFO'}, '当前视区没有可选的球形投射控制物体' if zh else
                            'No selectable sphere Cast control objects in this viewport')
            return {'CANCELLED'}
        if action == 'CURVE_TARGETS':
            operator.report({'INFO'}, '当前视区没有可选的曲线变形控制对象' if zh else
                            'No selectable Curve modifier targets in this viewport')
            return {'CANCELLED'}
        operator.report({'INFO'}, '当前视区没有可选的钩挂控制物体' if zh else
                        'No selectable Hook controller objects in this viewport')
        return {'CANCELLED'}
    active = layer.objects.active
    next_active = active if active in targets else next(obj for obj in eligible if obj in targets)
    previous = set(context.selected_objects).intersection(eligible)
    if previous == targets and active == next_active:
        return {'CANCELLED'}
    changed = previous ^ targets
    try:
        for obj in changed:
            obj.select_set(obj in targets, view_layer=layer)
        layer.objects.active = next_active
    except RuntimeError as error:
        for obj in changed:
            obj.select_set(obj in previous, view_layer=layer)
        layer.objects.active = active
        operator.report({'WARNING'}, str(error))
        return {'CANCELLED'}
    return {'FINISHED'}


class OBJECT_OT_axismeld_m3_select(Operator):
    bl_idname = 'object.axismeld_m3_select'
    bl_label = 'Select Object Collection'
    bl_options = {'REGISTER', 'UNDO'}

    action: EnumProperty(items=[(key, key.title(), '') for key in
                                ('HIERARCHY', 'GEOMETRY', 'IMAGE', 'ASSETS', 'HOOK_TARGETS',
                                 'CURVE_TARGETS', 'SPHERE_CAST_TARGETS')])

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and context.view_layer is not None

    def execute(self, context):
        if self.action in {'HOOK_TARGETS', 'CURVE_TARGETS', 'SPHERE_CAST_TARGETS'}:
            return _select_controller_targets(self, context, self.action)
        if self.action == 'HIERARCHY':
            targets = set(_selected(context))
            stack = list(targets)
            while stack:
                for child in stack.pop().children:
                    if child not in targets:
                        targets.add(child)
                        stack.append(child)
        else:
            predicates = {
                'GEOMETRY': lambda obj: obj.type in {'MESH', 'CURVE', 'SURFACE', 'FONT', 'META'},
                'IMAGE': lambda obj: obj.type == 'EMPTY' and obj.empty_display_type == 'IMAGE',
                'ASSETS': lambda obj: obj.asset_data is not None,
            }
            targets = {obj for obj in context.view_layer.objects if predicates[self.action](obj)}
        for obj in context.view_layer.objects:
            if obj.visible_get(view_layer=context.view_layer) and not obj.hide_select:
                obj.select_set(obj in targets)
        return {'FINISHED'}


def _setting_owner(context, owner):
    if owner == 'TOOLS':
        return context.tool_settings
    space = context.space_data
    if not space or space.type != 'VIEW_3D':
        return None
    return {'SPACE': space, 'OVERLAY': space.overlay, 'SHADING': space.shading}[owner]


def _surface_hulls_available(context):
    view = context.space_data
    if (context.mode != 'EDIT_SURFACE' or getattr(view, 'type', '') != 'VIEW_3D' or
            not view.overlay.show_overlays or not view.show_object_viewport_surf or
            not hasattr(view.overlay, 'show_surface_hulls')):
        return False
    for obj in context.objects_in_mode_unique_data:
        if obj.type != 'SURFACE' or not obj.visible_get(view_layer=context.view_layer, viewport=view):
            continue
        for spline in obj.data.splines:
            width = spline.point_count_u
            if spline.type != 'NURBS' or width < 2 or spline.point_count_v < 2:
                continue
            # Match the existing cage batch. Hidden endpoints remove the entire edge.
            points = spline.points
            for index, point in enumerate(points):
                if point.hide:
                    continue
                if ((index % width and not points[index - 1].hide) or
                        (index >= width and not points[index - width].hide)):
                    return True
    return False


def _edit_points_available(context, identifier):
    from bl_ui.space_axismeld_layout import is_maya
    from .commands import PRESET_NAME

    surface = identifier == 'display.surface_cvs'
    if context.mode != ('EDIT_SURFACE' if surface else 'EDIT_LATTICE'):
        return False
    view = _setting_owner(context, 'SPACE')
    attr = SETTINGS[identifier][1]
    config = context.window_manager.keyconfigs.active
    if (not hasattr(view, attr) or not config or config.name != PRESET_NAME or
            not is_maya(context) or context.screen.show_fullscreen):
        return False
    # Permit recovery even when the user subsequently hides all overlays.
    if not getattr(view, attr):
        return True
    if not view.overlay.show_overlays:
        return False
    for obj in context.objects_in_mode_unique_data:
        if not obj.visible_get(view_layer=context.view_layer, viewport=view):
            continue
        if surface:
            if (obj.type == 'SURFACE' and view.show_object_viewport_surf and
                    any(not point.hide for spline in obj.data.splines for point in spline.points)):
                return True
        elif obj.type == 'LATTICE' and view.show_object_viewport_lattice and len(obj.data.points):
            return True
    return False


def _setting_for_mode(context, identifier):
    if identifier == 'display.grid':
        from bl_ui.space_axismeld_layout import is_maya_panel
        view = _setting_owner(context, 'SPACE')
        if view and view.region_3d and is_maya_panel(context):
            # The inline panel button and Show > Grid use this exact flag too.
            return 'OVERLAY', viewport_grid_property(view, context), None, 'checkbox'
    # The shared header and B act on objects outside Edit Mode.
    if identifier == 'transform.proportional' and context.mode == 'OBJECT':
        identifier = 'transform.proportional_objects'
    return SETTINGS[identifier]


class TRANSFORM_OT_axismeld_proportional_options(Operator):
    bl_idname = 'transform.axismeld_proportional_options'
    bl_label = 'Proportional Modification Options'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        from . import soft_selection
        return soft_selection.available(context, soft_selection.TOGGLE)[0]

    def invoke(self, context, event):
        from . import menubar_runtime
        self._source = menubar_runtime.source_token(context)
        self._mode = context.mode
        self._workspace = context.workspace.session_uid
        if not self._source or not self.poll(context):
            return {'CANCELLED'}
        return context.window_manager.invoke_popup(self, width=265)

    def draw(self, context):
        from . import menubar_runtime
        from bl_ui.space_view3d import VIEW3D_PT_proportional_edit
        source = menubar_runtime._from_token(context, self._source, True)
        if (not source or context.mode != self._mode or context.workspace.session_uid != self._workspace or
                not context.scene.is_editable):
            self.layout.label(text=iface('Source view changed.'), translate=False)
            return
        attr = _setting_for_mode(context, 'transform.proportional')[1]
        self.layout.prop(context.tool_settings, attr, text=iface('Soft Select'), translate=False)
        self.layout.separator()
        # Native disabled state, distance units, falloff and connected/projected rules.
        VIEW3D_PT_proportional_edit.draw(self, context)

    def execute(self, context):
        return {'FINISHED'}


def _setting_available(context, identifier):
    if identifier in {'display.hide_type_armature', 'display.show_type_armature'}:
        view = _setting_owner(context, 'SPACE')
        return bool(context.mode == 'OBJECT' and context.area and context.area.type == 'VIEW_3D' and
                    view and context.area.spaces.active == view and context.screen.is_editable and
                    hasattr(view, 'show_object_viewport_armature') and
                    not view.is_property_readonly('show_object_viewport_armature'))
    if identifier == 'display.highlight_affected':
        from bl_ui.space_axismeld_layout import is_maya_panel
        from .commands import PRESET_NAME
        view = _setting_owner(context, 'SPACE')
        return bool(context.mode == 'OBJECT' and hasattr(view, 'axismeld_highlight_affected') and
                    is_maya_panel(context) and context.area.spaces.active == view and
                    getattr(context.window_manager.keyconfigs.active, 'name', '') == PRESET_NAME and
                    (view.axismeld_highlight_affected or view.overlay.show_overlays))
    if identifier == 'display.handle_visibility':
        from bl_ui.space_axismeld_layout import is_maya_panel
        from .commands import PRESET_NAME
        view = _setting_owner(context, 'SPACE')
        return bool(context.mode == 'OBJECT' and hasattr(view, 'axismeld_show_selection_handles') and
                    is_maya_panel(context) and context.area.spaces.active == view and
                    getattr(context.window_manager.keyconfigs.active, 'name', '') == PRESET_NAME)
    if identifier == 'display.transform_center':
        from bl_ui.space_axismeld_layout import is_maya_panel
        view = _setting_owner(context, 'SPACE')
        if (context.mode != 'OBJECT' or not hasattr(view, 'axismeld_transform_center') or
                not is_maya_panel(context)):
            return False
        return view.axismeld_transform_center or (
            view.overlay.show_overlays and context.tool_settings.transform_pivot_point != 'INDIVIDUAL_ORIGINS')
    if identifier in {'display.surface_cvs', 'display.lattice_points', 'display.lattice_shape'}:
        return _edit_points_available(context, identifier)
    if identifier == 'display.fast_interaction':
        view = _setting_owner(context, 'SPACE')
        if not hasattr(view, 'axismeld_fast_interaction'):
            return False
        return view.axismeld_fast_interaction or (
            view.shading.type == 'SOLID' and view.overlay.show_overlays and not view.overlay.show_retopology)
    if identifier == 'display.surface_hulls':
        return _surface_hulls_available(context)
    if identifier == 'display.xray':
        return bool(context.space_data and context.space_data.type == 'VIEW_3D')
    owner, attribute, _value, _kind = _setting_for_mode(context, identifier)
    target = _setting_owner(context, owner)
    return target is not None and hasattr(target, attribute)


# Use only native type visibility bits. Selectability, hide flags, local view
# membership, overlays and plugin properties are independent of these presets.
_VIEW_TYPES = tuple('show_object_viewport_' + name for name in (
    'mesh', 'curve', 'surf', 'meta', 'font', 'curves', 'pointcloud', 'volume',
    'grease_pencil', 'armature', 'lattice', 'empty', 'light', 'light_probe', 'camera', 'speaker'))
_FILTER_GROUPS = {
    'ALL': _VIEW_TYPES,
    'NONE': _VIEW_TYPES,
    'GEOMETRY': tuple(VIEWPORT_FILTERS[key][1] for key in ('CURVE', 'SURF', 'MESH')),
    'FX': ('show_object_viewport_curves', 'show_object_viewport_pointcloud', 'show_object_viewport_volume'),
    # JOINTS is an overlay, not the object type filter.
    'RIGGING': ('show_object_viewport_armature', 'show_object_viewport_lattice', 'show_object_viewport_empty'),
    'LIGHTING': ('show_object_viewport_camera', 'show_object_viewport_light', 'show_object_viewport_light_probe'),
    'UTILITIES': (VIEWPORT_FILTERS['STROKES'][1], 'show_object_viewport_speaker'),
}


def viewport_grid_property(view, context=None):
    region = view.region_3d
    if context is not None:
        from bl_ui.space_axismeld_layout import is_maya_panel
        if is_maya_panel(context):
            from .menubar_runtime import view_pane
            # Quad panes share the overlay but can display different grid types.
            region = view_pane(context, view) or region
    return 'show_ortho_grid' if region.is_orthographic_side_view and not region.is_perspective else 'show_floor'


def _filter_target(view, action, context=None):
    if action == 'GRID':
        return view.overlay, viewport_grid_property(view, context)
    target = view.overlay if action in {
        'OUTLINE', 'JOINTS', 'MOTION_TRAILS', 'ANNOTATION', 'CLIP_GHOSTS'} else view
    return target, VIEWPORT_FILTERS[action][1]


def _subtype_supported(context, attribute):
    from bl_ui.space_axismeld_layout import is_maya
    from .commands import PRESET_NAME
    return (hasattr(context.space_data, attribute) and
            getattr(context.window_manager.keyconfigs.active, 'name', '') == PRESET_NAME and is_maya(context))


def image_filter_supported(context):
    return _subtype_supported(context, 'axismeld_show_image_empties')


def image_filter_available(context):
    return image_filter_supported(context) and context.space_data.show_object_viewport_empty


def _role_parent_visible(view, action):
    bit, mesh_only = VIEWPORT_ROLES[action][:2]
    return (bool(supported_role_mask(view) & bit) and (not mesh_only or view.show_object_viewport_mesh) and
            (action != 'FOLLICLES' or view.show_object_viewport_curves))


def role_filter_available(context, action):
    return (context.mode == 'OBJECT' and _subtype_supported(context, 'axismeld_hidden_roles') and
            _role_parent_visible(context.space_data, action))


# Keep the four native Measurement switches authoritative, including manual edits.
MEASUREMENT_FIELDS = ('show_extra_edge_length', 'show_extra_edge_angle',
                      'show_extra_face_area', 'show_extra_face_angle')
_measurement_masks = {}


def measurement_filter_available(context):
    view = context.space_data
    return bool(context.mode == 'EDIT_MESH' and view and view.type == 'VIEW_3D' and
                view.overlay.show_overlays and view.overlay.show_text and
                (view.local_view is None or
                 (hasattr(view, 'axismeld_isolate_counts') and not view.axismeld_isolate_counts())))


def _toggle_measurements(view):
    overlay = view.overlay
    key = (view.id_data.session_uid, view.as_pointer())
    before = tuple(getattr(overlay, prop) for prop in MEASUREMENT_FIELDS)
    hide = any(before)
    after = (False,) * 4 if hide else _measurement_masks.get(key, (True, False, True, False))
    try:
        for prop, old, new in zip(MEASUREMENT_FIELDS, before, after):
            if old != new:
                setattr(overlay, prop, new)
    except (AttributeError, RuntimeError, TypeError):
        for prop, old in zip(MEASUREMENT_FIELDS, before):
            if getattr(overlay, prop) != old:
                setattr(overlay, prop, old)
        return {'CANCELLED'}
    if hide:
        # Drop closed screens and areas only on an explicit toggle, never while drawing menus.
        if len(_measurement_masks) >= 128:
            live = {(screen.session_uid, space.as_pointer()) for screen in bpy.data.screens
                    for area in screen.areas for space in area.spaces if space.type == 'VIEW_3D'}
            for stale in _measurement_masks.keys() - live:
                del _measurement_masks[stale]
        _measurement_masks[key] = before
    else:
        _measurement_masks.pop(key, None)
    return {'FINISHED'}



def viewport_filter_checked(view, action, context=None):
    if action in plugin_vr_shapes.FILTERS:
        return plugin_vr_shapes.checked(view, action)
    if action in view_target_filters.ROWS:
        return bool(context and view_target_filters.checked(context, action))
    if action == 'ALL' and context and view_target_filters.capture(context)[0] > 0:
        return False
    if action == 'DIMENSIONS':
        return any(getattr(view.overlay, prop) for prop in MEASUREMENT_FIELDS)
    if action in VIEWPORT_ROLES:
        return (_role_parent_visible(view, action) and
                not (getattr(view, 'axismeld_hidden_roles', -1) & VIEWPORT_ROLES[action][0]))
    if action == 'IMAGE_PLANES':
        return view.show_object_viewport_empty and getattr(view, 'axismeld_show_image_empties', False)
    if action == 'ALL' and (not getattr(view, 'axismeld_show_image_empties', True) or
                            (getattr(view, 'axismeld_hidden_roles', 0) & supported_role_mask(view))):
        return False
    target, attribute = _filter_target(view, action, context)
    if attribute:
        return getattr(target, attribute)
    return all(getattr(view, prop) == (action != 'NONE') for prop in _FILTER_GROUPS[action])


class VIEW3D_OT_axismeld_viewport_filter(Operator):
    bl_idname = 'view3d.axismeld_viewport_filter'
    bl_label = 'Viewport'
    bl_options = {'INTERNAL'}

    action: EnumProperty(items=[(key, label, '') for key, (label, _) in VIEWPORT_FILTERS.items()])

    @classmethod
    def poll(cls, context):
        return context.area and context.area.type == 'VIEW_3D'

    def execute(self, context):
        view = context.space_data
        if self.action in plugin_vr_shapes.FILTERS:
            if not plugin_vr_shapes.toggle(view, self.action):
                return {'CANCELLED'}
            context.area.tag_redraw()
            return {'FINISHED'}
        if self.action in view_target_filters.ROWS:
            if not view_target_filters.toggle(context, self.action):
                self.report({'WARNING'}, iface(view_target_filters.FAILED))
                return {'CANCELLED'}
            return {'FINISHED'}
        if self.action == 'ALL' and view_target_filters.capture(context)[0] > 0:
            if not view_target_filters.replace(context, 0):
                self.report({'WARNING'}, iface(view_target_filters.FAILED))
                return {'CANCELLED'}
        if self.action == 'DIMENSIONS':
            if not measurement_filter_available(context):
                return {'CANCELLED'}
            return _toggle_measurements(view)
        if self.action in VIEWPORT_ROLES:
            if not role_filter_available(context, self.action):
                return {'CANCELLED'}
            view.axismeld_hidden_roles ^= VIEWPORT_ROLES[self.action][0]
            context.area.tag_redraw()
            return {'FINISHED'}
        if self.action == 'IMAGE_PLANES' and not image_filter_available(context):
            return {'CANCELLED'}
        target, attribute = _filter_target(view, self.action, context)
        if attribute:
            setattr(target, attribute, not getattr(target, attribute))
        else:
            visible = (self.action == 'ALL' if self.action in {'ALL', 'NONE'}
                       else not viewport_filter_checked(view, self.action, context))
            for prop in _FILTER_GROUPS[self.action]:
                if getattr(view, prop) != visible:
                    setattr(view, prop, visible)
            if self.action == 'ALL' and image_filter_supported(context) and not view.axismeld_show_image_empties:
                view.axismeld_show_image_empties = True
            if (self.action == 'ALL' and _subtype_supported(context, 'axismeld_hidden_roles') and
                    view.axismeld_hidden_roles & supported_role_mask(view)):
                view.axismeld_hidden_roles &= ~supported_role_mask(view)
        context.area.tag_redraw()
        return {'FINISHED'}


def _workspace_bars_visible_context(context):
    from bl_ui.space_axismeld_layout import is_maya
    return is_maya(context) and not context.screen.show_fullscreen


def _workspace_bars_editable(context):
    return (_workspace_bars_visible_context(context) and context.workspace.is_editable
            and context.workspace.get('axismeld_layout_locked') != 1)


def command_state(context, identifier):
    if identifier == ink_tubes.DISPLAY:
        return ink_tubes.state(context, identifier)
    if identifier == camera_cuts.KEY:
        return 'checkbox', camera_cuts.checked(context)
    if identifier in {asset_members.CLEAR, asset_members.CHOOSE}:
        getter = getattr(context.space_data, 'axismeld_has_current_asset', None)
        return 'radio', bool(getter and getter()) == (identifier == asset_members.CHOOSE)
    if identifier == select_bones.NAMES:
        return select_bones.command_state(context, identifier)
    if identifier == 'display.surface_cage_only' and context.mode == 'EDIT_SURFACE':
        return 'checkbox', bpy.ops.view3d.axismeld_surface_cage_clear.poll()
    if identifier in object_picking.COMMANDS:
        return 'radio', object_picking.checked(context, object_picking.COMMANDS[identifier])
    if identifier in nurbs_primitives.SETTINGS:
        return 'checkbox', nurbs_primitives.SETTINGS[identifier]
    if identifier.startswith('transform.default_manipulator_'):
        choice = identifier.removeprefix('transform.default_manipulator_').upper()
        return 'radio', default_manipulator.common_choice(context) == choice
    if identifier == 'snap.live_target':
        return 'checkbox', bpy.ops.view3d.axismeld_live_clear.poll()
    if identifier in {'display.toolbox', 'display.time_slider'}:
        if not _workspace_bars_visible_context(context):
            return None
        prop = ('axismeld_time_slider_visible' if identifier == 'display.time_slider'
                else 'axismeld_toolbox_visible')
        visible = getattr(context.window, prop, None)
        return ('checkbox', visible) if type(visible) is bool else None
    if identifier in WORKSPACE_BARS:
        if not _workspace_bars_visible_context(context):
            return None
        # Locked workspaces still report the current state. Hidden bars remain reachable.
        hidden = context.workspace.get('axismeld_hidden_bars', 0)
        bit = WORKSPACE_BARS[identifier][1]
        return 'checkbox', not (type(hidden) is int and hidden & bit)
    if identifier.startswith('display.viewport_'):
        action = identifier.removeprefix('display.viewport_').upper()
        if action in VIEWPORT_FILTERS and VIEW3D_OT_axismeld_viewport_filter.poll(context):
            indicator = 'checkbox' if action in ADAPTED_VIEWPORT_FILTERS else 'radio'
            return indicator, viewport_filter_checked(context.space_data, action, context)
    if identifier == 'display.isolate':
        return 'checkbox', getattr(getattr(context, 'space_data', None), 'local_view', None) is not None
    if identifier == 'display.xray' and _setting_available(context, identifier):
        shading = context.space_data.shading
        return ('checkbox', shading.show_xray_wireframe if shading.type == 'WIREFRAME' else shading.show_xray)
    if identifier not in SETTINGS or not _setting_available(context, identifier):
        return None
    owner, attribute, value, kind = _setting_for_mode(context, identifier)
    if kind is None:
        return None  # Explicit On/Off actions are ordinary rows, not toggle indicators.
    current = getattr(_setting_owner(context, owner), attribute)
    expected = set(value) if isinstance(value, tuple) else value
    return (kind, bool(current) if value is None else current == expected)


class OBJECT_OT_axismeld_m3_setting(Operator):
    bl_idname = 'object.axismeld_m3_setting'
    bl_label = 'Modeling Viewport Setting'
    bl_options = {'INTERNAL'}

    action: EnumProperty(items=[(key, key, '') for key in (*SETTINGS, 'display.xray')])

    @classmethod
    def poll(cls, context):
        return context.mode in ALL and context.tool_settings is not None

    def execute(self, context):
        if not _setting_available(context, self.action):
            return {'CANCELLED'}
        if self.action == 'display.xray':
            target = context.space_data.shading
            attribute = 'show_xray_wireframe' if target.type == 'WIREFRAME' else 'show_xray'
            setattr(target, attribute, not getattr(target, attribute))
        else:
            owner, attribute, value, _kind = _setting_for_mode(context, self.action)
            target = _setting_owner(context, owner)
            setattr(target, attribute, not getattr(target, attribute) if value is None else (
                set(value) if isinstance(value, tuple) else value))
        if context.area:
            context.area.tag_redraw()
        return {'FINISHED'}


CREATORS = {
    'ICOSPHERE': ('mesh.primitive_ico_sphere_add', {}),
    'GRID': ('mesh.primitive_grid_add', {}),
    'CIRCLE': ('mesh.primitive_circle_add', {'fill_type': 'NOTHING'}),
    'MONKEY': ('mesh.primitive_monkey_add', {}),
    'PYRAMID': ('mesh.primitive_cone_add', {'vertices': 4, 'radius2': 0.0}),
    'PRISM': ('mesh.primitive_cone_add', {'vertices': 3, 'radius1': 1.0, 'radius2': 1.0}),
    'CURVE_BEZIER': ('curve.primitive_bezier_curve_add', {}),
    'CURVE_BEZIER_CIRCLE': ('curve.primitive_bezier_circle_add', {}),
    'CURVE_NURBS': ('curve.primitive_nurbs_curve_add', {}),
    'CURVE_NURBS_CIRCLE': ('curve.primitive_nurbs_circle_add', {}),
    'CURVE_PATH': ('curve.primitive_nurbs_path_add', {}),
    **{'SURFACE_' + name.upper(): ('surface.primitive_nurbs_surface_' + name + '_add', {})
       for name in ('curve', 'circle', 'surface', 'cylinder', 'sphere', 'torus')},
    'LOCATOR': ('object.empty_add', {'type': 'PLAIN_AXES'}),
    'EMPTY_GROUP': ('object.empty_add', {'type': 'GROUP'}),
    'TEXT': ('object.text_add', {}),
    'LATTICE': ('object.add', {'type': 'LATTICE'}),
}
for _kind, _native in (('SPHERE', 'mesh.primitive_uv_sphere_add'), ('CUBE', 'mesh.primitive_cube_add'),
                       ('CYLINDER', 'mesh.primitive_cylinder_add'), ('CONE', 'mesh.primitive_cone_add'),
                       ('PLANE', 'mesh.primitive_plane_add'), ('TORUS', 'mesh.primitive_torus_add')):
    CREATORS['SUBDIV_' + _kind] = (_native, {})


def _operator(identifier):
    namespace, name = identifier.split('.')
    return getattr(getattr(bpy.ops, namespace), name)


def _creation_poll(context, kind):
    return _object_mode(context) and _operator(CREATORS[kind][0]).poll()


_PRIMITIVE_FIELDS = {
    'ICOSPHERE': ('subdivisions', 'radius'),
    'GRID': ('x_subdivisions', 'y_subdivisions', 'size'),
    'CIRCLE': ('vertices', 'radius', 'fill_type'),
    'MONKEY': ('size',),
    'PYRAMID': ('pyramid_sides', 'radius', 'depth', 'end_fill_type'),
    'PRISM': ('prism_sides', 'radius', 'depth', 'end_fill_type'),
    'SUBDIV_SPHERE': ('segments', 'ring_count', 'radius'),
    'SUBDIV_CUBE': ('size',),
    'SUBDIV_CYLINDER': ('vertices', 'radius', 'depth', 'end_fill_type'),
    'SUBDIV_CONE': ('vertices', 'radius1', 'radius2', 'depth', 'end_fill_type'),
    'SUBDIV_PLANE': ('size',),
    'SUBDIV_TORUS': ('major_segments', 'minor_segments', 'major_radius', 'minor_radius'),
}
_PRIMITIVE_FILLS = (
    ('NOTHING', 'Nothing', ''),
    ('NGON', 'N-Gon', ''),
    ('TRIFAN', 'Triangle Fan', ''),
)


def _primitive_distance(name, default, *, torus=False):
    return FloatProperty(name=name, subtype='DISTANCE', unit='LENGTH', default=default,
                         min=0.0, max=10000.0 if torus else 1e12, soft_min=0.0 if torus or not default else 0.001,
                         soft_max=100.0, options={'SKIP_SAVE'})


class OBJECT_OT_axismeld_m3_create(Operator):
    bl_idname = 'object.axismeld_m3_create'
    bl_label = 'Create Blender Primitive'
    bl_options = {'REGISTER', 'UNDO'}

    kind: EnumProperty(items=[(key, key.replace('_', ' ').title(), '') for key in CREATORS])
    subdivisions: IntProperty(name='Subdivisions', default=2, min=1, max=8, options={'SKIP_SAVE'})
    x_subdivisions: IntProperty(name='X Subdivisions', default=10, min=1, max=1000, options={'SKIP_SAVE'})
    y_subdivisions: IntProperty(name='Y Subdivisions', default=10, min=1, max=1000, options={'SKIP_SAVE'})
    vertices: IntProperty(name='Vertices', default=32, min=3, max=500, options={'SKIP_SAVE'})
    pyramid_sides: IntProperty(name='Vertices', default=4, min=3, max=500, options={'SKIP_SAVE'})
    prism_sides: IntProperty(name='Vertices', default=3, min=3, max=500, options={'SKIP_SAVE'})
    segments: IntProperty(name='Segments', default=32, min=3, max=500, options={'SKIP_SAVE'})
    ring_count: IntProperty(name='Rings', default=16, min=3, max=500, options={'SKIP_SAVE'})
    size: _primitive_distance('Size', 2.0)
    radius: _primitive_distance('Radius', 1.0)
    radius1: _primitive_distance('Radius 1', 1.0)
    radius2: _primitive_distance('Radius 2', 0.0)
    depth: _primitive_distance('Depth', 2.0)
    fill_type: EnumProperty(name='Fill Type', items=_PRIMITIVE_FILLS, default='NOTHING', options={'SKIP_SAVE'})
    end_fill_type: EnumProperty(name='Cap Fill Type', items=_PRIMITIVE_FILLS, default='NGON', options={'SKIP_SAVE'})
    major_segments: IntProperty(name='Major Segments', default=48, min=3, max=256, options={'SKIP_SAVE'})
    minor_segments: IntProperty(name='Minor Segments', default=12, min=3, max=256, options={'SKIP_SAVE'})
    major_radius: _primitive_distance('Major Radius', 1.0, torus=True)
    minor_radius: _primitive_distance('Minor Radius', 0.25, torus=True)

    def draw(self, _context):
        self.layout.prop(self, 'kind')
        for field in _PRIMITIVE_FIELDS.get(self.kind, ()):
            self.layout.prop(self, field)

    @classmethod
    def poll(cls, context):
        return _object_mode(context)

    def execute(self, context):
        if not _creation_poll(context, self.kind):
            return {'CANCELLED'}
        identifier, values = CREATORS[self.kind]
        properties = dict(values, align='WORLD', location=tuple(context.scene.cursor.location),
                          rotation=(0.0, 0.0, 0.0))
        # Keep untouched native defaults, including the shape-specific cone arguments.
        for field in _PRIMITIVE_FIELDS.get(self.kind, ()):
            if not self.properties.is_property_set(field):
                continue
            value = getattr(self, field)
            if field in {'pyramid_sides', 'prism_sides'}:
                properties['vertices'] = value
            elif field == 'radius' and self.kind in {'PYRAMID', 'PRISM'}:
                properties['radius1'] = value
                if self.kind == 'PRISM':
                    properties['radius2'] = value
            else:
                properties[field] = value
        operation = _operator(identifier)
        if 'enter_editmode' in operation.get_rna_type().properties:
            properties['enter_editmode'] = False
        result = operation('EXEC_DEFAULT', False, **properties)
        if result == {'FINISHED'} and self.kind == 'EMPTY_GROUP':
            context.active_object.name = 'Group'
        if result == {'FINISHED'} and self.kind.startswith('SUBDIV_'):
            modifier = context.active_object.modifiers.new('Subdivision', 'SUBSURF')
            modifier.levels = 2
            modifier.render_levels = 2
        return result


_hidden_batches = []
_pending_toggle = None
_template_batch = frozenset()
_TEMPLATE = '_axismeld_m3_template'


def _selected_flags(context):
    return tuple(obj for obj in context.view_layer.objects if obj.select_get(view_layer=context.view_layer))


def _hide_scope(context):
    return (context.window.as_pointer() if context.window else None,
            context.workspace.session_uid if context.workspace else None, context.scene.session_uid,
            context.view_layer.as_pointer(), context.view_layer.name)


def _remember_hidden(context, uids, *, toggle=False, active=None):
    global _pending_toggle
    _pending_toggle = None
    if not uids:
        return
    batch = _hide_scope(context), frozenset(uids)
    _hidden_batches.append(batch)
    del _hidden_batches[:-20]
    if toggle:
        _pending_toggle = (batch, active.session_uid if active else None)


def _hidden_record(context):
    scope = _hide_scope(context)
    layer = context.view_layer
    hidden = None
    for index in reversed(range(len(_hidden_batches))):
        owner, uids = _hidden_batches[index]
        if owner != scope:
            continue
        if hidden is None:
            hidden = {obj.session_uid: obj for obj in layer.objects if obj.hide_get(view_layer=layer)}
        found = tuple(hidden[uid] for uid in uids if uid in hidden)
        if found:
            return index, found
    return None, ()


def _last_hidden(context):
    return _hidden_record(context)[1]


def _template_targets(context):
    selected = _selected_flags(context)
    if selected:
        return tuple(obj for obj in selected if _TEMPLATE in obj)
    # hide_select removes viewport selection. Retain the exact last batch so the
    # inverse command is available immediately without selecting restricted objects.
    return tuple(obj for obj in context.view_layer.objects if obj.session_uid in _template_batch and _TEMPLATE in obj)


def _display_poll(context, action):
    if not _object_mode(context):
        return False
    if action == 'TOGGLE':
        from . import visibility_options
        return visibility_options.available(context)
    if action == 'SHOW_LAST':
        return _editable(_last_hidden(context))
    if action == 'SHOW_ALL':
        return any(obj.hide_get() and obj.is_editable for obj in context.view_layer.objects)
    if action in {'HIDE_ALL', 'HIDE_GEOMETRY', 'SHOW_GEOMETRY', 'HIDE_DEFORMED', 'SHOW_DEFORMED'}:
        return _editable(_display_batch(context, action))
    objects = _selected_flags(context)
    if action == 'HIDE_UNSELECTED':
        return bool(objects) and all(obj.is_editable for obj in context.view_layer.objects if obj not in objects)
    if action == 'UNTEMPLATE':
        return _editable(_template_targets(context))
    return _editable(objects)


def _display_batch(context, action):
    objects = tuple(context.view_layer.objects)
    if action == 'HIDE_ALL':
        return objects
    geometry = tuple(obj for obj in objects if obj.type in {'MESH', 'CURVE', 'SURFACE', 'META', 'FONT'})
    if action.endswith('GEOMETRY'):
        return geometry
    deformers = {'ARMATURE', 'CAST', 'CORRECTIVE_SMOOTH', 'CURVE', 'DISPLACE', 'HOOK', 'LAPLACIANDEFORM',
                 'LATTICE', 'MESH_DEFORM', 'SHRINKWRAP', 'SIMPLE_DEFORM', 'SMOOTH', 'SURFACE_DEFORM', 'WARP', 'WAVE'}
    return tuple(obj for obj in geometry if any(mod.type in deformers and mod.show_viewport for mod in obj.modifiers))


class VIEW3D_OT_axismeld_m3_object_display(Operator):
    bl_idname = 'view3d.axismeld_m3_object_display'
    bl_label = 'Object Display'
    bl_options = {'REGISTER', 'UNDO'}

    action: EnumProperty(items=[(key, key.replace('_', ' ').title(), '') for key in (
        'HIDE_SELECTED', 'HIDE_UNSELECTED', 'SHOW_SELECTED', 'SHOW_ALL', 'SHOW_LAST', 'TOGGLE',
        'TEMPLATE', 'UNTEMPLATE', 'BOUNDS', 'SOLID', 'WIRE', 'TEXTURED', 'IN_FRONT', 'AXES',
        'HIDE_ALL', 'HIDE_GEOMETRY', 'SHOW_GEOMETRY', 'HIDE_DEFORMED', 'SHOW_DEFORMED')])

    @classmethod
    def poll(cls, context):
        return _object_mode(context)

    def execute(self, context):
        global _template_batch, _pending_toggle
        if self.action == 'TOGGLE':
            from . import visibility_options
            return visibility_options.toggle(context, self)
        if not _display_poll(context, self.action):
            return {'CANCELLED'}
        selected = _selected_flags(context)
        active = context.view_layer.objects.active
        objects = selected
        if self.action == 'HIDE_UNSELECTED':
            objects = tuple(obj for obj in context.view_layer.objects if obj not in selected)
        elif self.action == 'SHOW_ALL':
            objects = tuple(obj for obj in context.view_layer.objects if obj.is_editable and obj.hide_get())
        elif self.action == 'SHOW_LAST':
            last_index, objects = _hidden_record(context)
        elif self.action == 'UNTEMPLATE':
            objects = _template_targets(context)
        elif self.action in {'HIDE_ALL', 'HIDE_GEOMETRY', 'SHOW_GEOMETRY', 'HIDE_DEFORMED', 'SHOW_DEFORMED'}:
            objects = _display_batch(context, self.action)
        before = {obj: (obj.hide_get(), obj.hide_select, obj.display_type, obj.show_in_front, obj.show_axis,
                        dict(obj[_TEMPLATE]) if _TEMPLATE in obj else None) for obj in objects}
        hide = self.action.startswith('HIDE_')
        try:
            for obj in objects:
                if self.action.startswith(('HIDE_', 'SHOW_')):
                    obj.hide_set(hide)
                elif self.action == 'TEMPLATE':
                    if _TEMPLATE not in obj:
                        obj[_TEMPLATE] = {'hide_select': int(obj.hide_select), 'display_type': obj.display_type}
                    obj.hide_select = True
                    obj.display_type = 'WIRE'
                elif self.action == 'UNTEMPLATE' and _TEMPLATE in obj:
                    saved = obj[_TEMPLATE]
                    obj.hide_select = bool(saved['hide_select'])
                    obj.display_type = saved['display_type']
                    del obj[_TEMPLATE]
                elif self.action == 'IN_FRONT':
                    obj.show_in_front = not obj.show_in_front
                elif self.action == 'AXES':
                    obj.show_axis = not obj.show_axis
                elif self.action in {'BOUNDS', 'SOLID', 'WIRE', 'TEXTURED'}:
                    obj.display_type = self.action
        except Exception as error:
            for obj, (hidden, selectable, display, front, axes, saved) in before.items():
                obj.hide_set(hidden)
                obj.hide_select = selectable
                obj.display_type = display
                obj.show_in_front = front
                obj.show_axis = axes
                if saved is None:
                    if _TEMPLATE in obj:
                        del obj[_TEMPLATE]
                else:
                    obj[_TEMPLATE] = saved
            _restore_selection(context, set(selected), active)
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        if hide:
            _remember_hidden(context, {obj.session_uid for obj in objects if not before[obj][0]})
        elif self.action.startswith('SHOW_'):
            _pending_toggle = None
            if self.action == 'SHOW_LAST' and last_index is not None:
                _hidden_batches.pop(last_index)
        elif self.action == 'TEMPLATE':
            _template_batch = frozenset(obj.session_uid for obj in objects)
        return {'FINISHED'}


def _component_boundary_poll(context):
    if (context.mode != 'EDIT_MESH' or len(context.objects_in_mode) != 1 or
            getattr(context.space_data, 'type', None) != 'VIEW_3D' or
            getattr(context.space_data, 'axismeld_isolate_session', 0)):
        return False
    mesh = context.edit_object.data
    modes = tuple(context.tool_settings.mesh_select_mode)
    counts = (mesh.total_vert_sel, mesh.total_edge_sel, mesh.total_face_sel)
    return mesh.is_editable and sum(modes) == 1 and counts[modes.index(True)] > 0


def _component_boundary(operator, context):
    import bmesh
    if not _component_boundary_poll(context):
        return {'CANCELLED'}
    mesh = context.edit_object.data
    bm = bmesh.from_edit_mesh(mesh)
    domains = (bm.verts, bm.edges, bm.faces)
    index = tuple(context.tool_settings.mesh_select_mode).index(True)
    if bm.select_mode != {('VERT', 'EDGE', 'FACE')[index]}:
        return {'CANCELLED'}
    if any(elem.hide for domain in domains for elem in domain):
        operator.report({'WARNING'}, 'Selection Boundary requires a fully visible mesh')
        return {'CANCELLED'}

    # Same-domain neighbors, following the non-face-step Blender shrink convention.
    # Inspect first, since region_extend itself can flush and validate selection.
    def on_boundary(elem):
        if index == 0:
            return any(not edge.other_vert(elem).select for edge in elem.link_edges)
        if index == 1:
            return any(not edge.select for vert in elem.verts for edge in vert.link_edges)
        return any(not face.select for edge in elem.edges for face in edge.link_faces)

    interior = []
    found = False
    for elem in domains[index]:
        if elem.select:
            if on_boundary(elem):
                found = True
            else:
                interior.append(elem)
    if not found:
        operator.report({'INFO'}, 'No unselected neighbors. Selection kept')
        return {'CANCELLED'}
    if not interior:
        return {'CANCELLED'}
    for elem in interior:
        elem.select = False
    bm.select_flush_mode(flush_down=True)
    bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
    return {'FINISHED'}


class MESH_OT_axismeld_m3_selection_convert(Operator):
    bl_idname = 'mesh.axismeld_m3_selection_convert'
    bl_label = 'Convert Mesh Selection'
    bl_options = {'REGISTER', 'UNDO'}
    action: EnumProperty(items=[(key, key.replace('_', ' ').title(), '') for key in (
        'CONTAINED_EDGES', 'CONTAINED_FACES', 'VERTEX_PERIMETER', 'FACE_PERIMETER', 'MULTI', 'SURFACE_CV_BOUNDARY',
        'COMPONENT_BOUNDARY')])

    @classmethod
    def poll(cls, context):
        if context.mode == 'OBJECT':
            obj = context.active_object
            return bool(obj and obj.type == 'MESH' and obj.select_get() and
                        obj.is_editable and obj.data.is_editable and
                        obj.visible_get(view_layer=context.view_layer) and bpy.ops.object.mode_set.poll())
        return context.mode in {'EDIT_MESH', 'EDIT_SURFACE'} and context.edit_object.data.is_editable

    def execute(self, context):
        if context.mode == 'OBJECT':
            if self.action != 'MULTI' or bpy.ops.object.mode_set('EXEC_DEFAULT', mode='EDIT') != {'FINISHED'}:
                return {'CANCELLED'}
        if self.action == 'COMPONENT_BOUNDARY':
            return _component_boundary(self, context)
        if self.action == 'SURFACE_CV_BOUNDARY':
            if context.mode != 'EDIT_SURFACE':
                return {'CANCELLED'}
            for obj in context.objects_in_mode_unique_data:
                for spline in obj.data.splines:
                    width, height = spline.point_count_u, spline.point_count_v
                    selected = {index for index, point in enumerate(spline.points) if point.select and not point.hide}
                    for index, point in enumerate(spline.points):
                        u, v = index % width, index // width
                        neighbors = []
                        for du, dv in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                            nu, nv = u + du, v + dv
                            if spline.use_cyclic_u:
                                nu %= width
                            if spline.use_cyclic_v:
                                nv %= height
                            neighbors.append(nv * width + nu if 0 <= nu < width and 0 <= nv < height else -1)
                        point.select = index in selected and any(neighbor not in selected for neighbor in neighbors)
            return {'FINISHED'}
        if context.mode != 'EDIT_MESH':
            return {'CANCELLED'}
        if self.action == 'MULTI':
            context.tool_settings.mesh_select_mode = (True, True, True)
            return {'FINISHED'}
        import bmesh
        for obj in context.objects_in_mode_unique_data:
            bm = bmesh.from_edit_mesh(obj.data)
            verts = {vert for vert in bm.verts if vert.select and not vert.hide}
            edges = {edge for edge in bm.edges if edge.select and not edge.hide}
            faces = {face for face in bm.faces if face.select and not face.hide}
            if self.action == 'CONTAINED_EDGES':
                chosen = {edge for edge in bm.edges if not edge.hide and all(vert in verts for vert in edge.verts)}
                domain = 'EDGE'
            elif self.action == 'CONTAINED_FACES':
                chosen = {face for face in bm.faces if not face.hide and all(vert in verts for vert in face.verts)}
                domain = 'FACE'
            else:
                boundary = {edge for edge in bm.edges if not edge.hide and
                            any(face in faces for face in edge.link_faces) and
                            (len(edge.link_faces) == 1 or any(face not in faces for face in edge.link_faces))}
                if self.action == 'FACE_PERIMETER':
                    chosen = {face for edge in boundary for face in edge.link_faces if face in faces}
                    domain = 'FACE'
                else:
                    chosen = {vert for edge in boundary for vert in edge.verts}
                    if not faces:
                        chosen = {vert for vert in verts if vert.is_boundary or
                                  any(edge.other_vert(vert) not in verts for edge in vert.link_edges)}
                    domain = 'VERT'
            for elements in (bm.faces, bm.edges, bm.verts):
                for element in elements:
                    element.select_set(False)
            bm.select_mode = {domain}
            for element in chosen:
                element.select_set(True)
            bm.select_flush_mode()
            bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
        context.tool_settings.mesh_select_mode = tuple(domain == key for key in ('VERT', 'EDGE', 'FACE'))
        return {'FINISHED'}


class VIEW3D_OT_axismeld_m3_wire_color(Operator):
    bl_idname = 'view3d.axismeld_m3_wire_color'
    bl_label = 'Set Object Wireframe Color'
    bl_options = {'REGISTER', 'UNDO'}
    color: FloatVectorProperty(name='Color', subtype='COLOR', size=4, min=0.0, max=1.0,
                               default=(0.8, 0.8, 0.8, 1.0))

    @classmethod
    def poll(cls, context):
        return _object_selection(context) and context.space_data is not None and context.space_data.type == 'VIEW_3D'

    def invoke(self, context, _event):
        self.color = context.active_object.color if context.active_object else _selected(context)[0].color
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        before = {obj: tuple(obj.color) for obj in _selected(context)}
        shading = context.space_data.shading
        old_source = shading.wireframe_color_type
        try:
            for obj in before:
                obj.color = self.color
            shading.wireframe_color_type = 'OBJECT'
        except Exception as error:
            for obj, color in before.items():
                obj.color = color
            shading.wireframe_color_type = old_source
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


def _custom_keys(context, *, extra_only=False):
    obj = context.active_object
    if extra_only and obj:
        # Match Channel Box extra attributes without depending on the UI package.
        registered = obj.bl_rna.properties
        return tuple(key for key, value in obj.items()
                     if key and not key.startswith('_') and isinstance(value, (float, int, bool, str)) and
                     registered.get(key) is None)
    return tuple(key for key in obj.keys() if not key.startswith('_') and
                 isinstance(obj[key], (str, float, int, bool))) if obj else ()


# Enum callbacks receive OperatorProperties, not the Python Operator instance.
# Weak owners also discard state if Blender destroys a dialog without cancel.
from weakref import WeakValueDictionary
_custom_dialogs = WeakValueDictionary()
# Blender borrows dynamic-enum strings even outside dialogs (EXEC/F9). Keep one
# copy of each encountered user name for this module's lifetime, not per call.
_custom_property_names = {}
# Dynamic enum numbers survive a redraw or F9. Removing a newly registered RNA
# property must never transfer its number to the following editable property.
_extra_property_numbers = {}


def _property_items(self, context):
    draft = _custom_dialogs.get(self.as_pointer())
    if draft and draft._custom_dialog_extra != self.extra_only:
        return []
    if self.extra_only:
        if draft:
            keys = draft._custom_dialog_keys
            if context:
                if draft._custom_dialog_source != _custom_source(context):
                    return []
                live = set(_custom_keys(context, extra_only=True))
                keys = tuple(key for key in keys if key in live)
        else:
            keys = _custom_keys(context, extra_only=True) if context else ()
        return [(_custom_property_names.setdefault(key, key), _custom_property_names[key], '',
                 _extra_property_numbers.setdefault(key, len(_extra_property_numbers) + 1))
                for key in keys]
    keys = draft._custom_dialog_keys if draft else (_custom_keys(context) if context else ())
    return [(_custom_property_names.setdefault(key, key),
             _custom_property_names[key], '') for key in keys]


def _custom_source(context):
    """Only stable scalar identities; never retain borrowed RNA references."""
    obj = context.active_object
    if not _object_mode(context) or obj is None or not obj.is_editable:
        return None
    return (context.window.as_pointer() if context.window else 0,
            context.scene.session_uid, context.view_layer.as_pointer(),
            obj.session_uid, context.mode)


def _custom_load_draft(self, context):
    key = self.property
    if key not in _custom_keys(context, extra_only=self.extra_only):
        return
    value = context.active_object[key]
    self.name = key
    self.kind = ('BOOLEAN' if isinstance(value, bool) else 'INTEGER' if isinstance(value, int)
                 else 'FLOAT' if isinstance(value, float) else 'STRING')
    self.value = str(value)


def _custom_property_update(self, context):
    draft = _custom_dialogs.get(self.as_pointer())
    if draft and draft._custom_dialog_source == _custom_source(context) and self.action == 'EDIT':
        _custom_load_draft(self, context)


class OBJECT_OT_axismeld_m3_custom_property(Operator):
    bl_idname = 'object.axismeld_m3_custom_property'
    bl_label = 'Object Custom Property'
    bl_options = {'REGISTER', 'UNDO'}
    action: EnumProperty(items=[(key, key.title(), '') for key in ('ADD', 'EDIT', 'DELETE')])
    extra_only: bpy.props.BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    property: EnumProperty(name='Property', items=_property_items, update=_custom_property_update,
                           translation_context='AxisMeld Custom Property Data')
    name: StringProperty(name='Name', default='Property')
    value: StringProperty(name='Value', default='0')
    kind: EnumProperty(name='Type', items=[(key, key.title(), '') for key in ('FLOAT', 'INTEGER', 'BOOLEAN', 'STRING')])

    @classmethod
    def poll(cls, context):
        return _object_mode(context) and context.active_object is not None and context.active_object.is_editable

    def invoke(self, context, _event):
        source = _custom_source(context)
        if source is None:
            self.report({'WARNING'}, 'Custom property source context or object changed')
            return {'CANCELLED'}
        keys = _custom_keys(context, extra_only=self.extra_only)
        if self.action != 'ADD':
            if not keys:
                self.report({'WARNING'}, 'No supported custom property on the active object')
                return {'CANCELLED'}
            if self.extra_only and self.properties.is_property_set('property') and self.property not in keys:
                self.report({'WARNING'}, 'Selected custom property is missing or unsupported')
                return {'CANCELLED'}
        self._custom_dialog_source = source
        self._custom_dialog_extra = self.extra_only
        self._custom_dialog_keys = keys
        _custom_dialogs[self.properties.as_pointer()] = self
        if self.action != 'ADD':
            key = self.property if self.properties.is_property_set('property') and self.property in keys else keys[0]
            self.property = key
            if self.action == 'EDIT':
                _custom_load_draft(self, context)
        return context.window_manager.invoke_props_dialog(self)

    def cancel(self, _context):
        _custom_dialogs.pop(self.properties.as_pointer(), None)
        self._custom_dialog_source = None

    def draw(self, _context):
        if self.action != 'ADD':
            self.layout.prop(self, 'property', text='Property', text_ctxt='*')
        if self.action != 'DELETE':
            self.layout.prop(self, 'name')
            self.layout.prop(self, 'kind')
            self.layout.prop(self, 'value')

    def execute(self, context):
        # Confirmation ends the editable draft even on failure. Keep the first
        # identity on this operator until success, but never in a reused RNA slot.
        selected = self.property if self.action != 'ADD' else None
        _custom_dialogs.pop(self.properties.as_pointer(), None)
        source = getattr(self, '_custom_dialog_source', None)
        if source is not None and (source != _custom_source(context) or
                                   self._custom_dialog_extra != self.extra_only):
            self.report({'WARNING'}, 'Custom property source context or object changed')
            return {'CANCELLED'}
        obj = context.active_object
        if self.action != 'ADD' and selected not in _custom_keys(context, extra_only=self.extra_only):
            self.report({'WARNING'}, 'Selected custom property is missing or unsupported')
            return {'CANCELLED'}
        if self.action == 'DELETE':
            del obj[selected]
            self._custom_dialog_source = None
            return {'FINISHED'}
        if (not self.name.strip() or self.name.startswith('_') or
                (self.extra_only and obj.bl_rna.properties.get(self.name) is not None) or
                (self.name in obj and (self.action == 'ADD' or self.name != selected))):
            self.report({'ERROR'}, 'Choose a unique non-reserved property name')
            return {'CANCELLED'}
        try:
            if self.kind == 'BOOLEAN' and self.value.lower() not in {'true', 'false', '1', '0'}:
                raise ValueError('Boolean value must be true, false, 1 or 0')
            value = {'FLOAT': float, 'INTEGER': int, 'STRING': str,
                     'BOOLEAN': lambda item: item.lower() in {'true', '1'}}[self.kind](self.value)
        except ValueError:
            self.report({'ERROR'}, 'Custom property value is invalid for the selected type')
            return {'CANCELLED'}
        obj[self.name] = value
        if self.action == 'EDIT' and self.name != selected:
            del obj[selected]
        # Native Undo/F9 may rebuild IDs. Only the first dialog confirmation
        # requires the opening identity; subsequent native replays use RNA args.
        self._custom_dialog_source = None
        return {'FINISHED'}


def _bounds_poll(context):
    return bounds_options.direct_allowed(context)


class VIEW3D_OT_axismeld_m3_bounds(Operator):
    bl_idname = 'view3d.axismeld_m3_bounds'
    bl_label = 'Geometry to Bounding Box'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _bounds_poll(context)

    def execute(self, context):
        if not bounds_options.direct_ready(context):
            self.report({'WARNING'}, iface('Cannot replace protected or externally referenced geometry.'))
            return {'CANCELLED'}
        before = {obj: obj.data for obj in _selected(context)}
        created = []
        try:
            # Construct every replacement before mutating any object.
            for obj in before:
                mesh = bpy.data.meshes.new(obj.data.name + ' Bounds')
                created.append((obj, mesh))
                mesh.from_pydata(list(obj.bound_box), [], ((0, 1, 2, 3), (4, 7, 6, 5),
                    (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (4, 0, 3, 7)))
                mesh.update()
            for obj, mesh in created:
                obj.data = mesh
        except Exception as error:
            for obj, data in before.items():
                obj.data = data
            for _obj, mesh in created:
                bpy.data.meshes.remove(mesh)
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


# Source: source/blender/modifiers/intern/MOD_*.cc ModifierTypeType::OnlyDeform.
# Mesh-compatible entries only. Shape keys are rejected separately, because
# applying topology before them cannot preserve indexed key coordinates.
ONLY_DEFORM = frozenset({'ARMATURE', 'CAST', 'CLOTH', 'COLLISION', 'CORRECTIVE_SMOOTH', 'CURVE',
    'DISPLACE', 'HOOK', 'LAPLACIANDEFORM', 'LAPLACIANSMOOTH', 'LATTICE', 'MESH_CACHE', 'MESH_DEFORM',
    'PARTICLE_SYSTEM', 'SHRINKWRAP', 'SIMPLE_DEFORM', 'SMOOTH', 'SOFT_BODY', 'SURFACE', 'SURFACE_DEFORM',
    'WARP', 'WAVE'})


_BAKE_OPTIONS = 'SELECTED_NON_DEFORM_OPTIONS'


def _bake_targets(context, action):
    objects = context.scene.objects if action.startswith('ALL') else _selected(context)
    return tuple(obj for obj in objects if obj.type == 'MESH' and obj.modifiers)


def _bake_names(obj, action):
    if action == _BAKE_OPTIONS:
        names = []
        for modifier in obj.modifiers:
            if modifier.type in ONLY_DEFORM:
                break
            names.append(modifier.name)
        return tuple(names)
    return tuple(modifier.name for modifier in obj.modifiers
                 if not action.endswith('NON_DEFORM') or modifier.type not in ONLY_DEFORM)


def _bake_index_dependency(mod):
    kind = mod.type
    if kind in {'MESH_DEFORM', 'SURFACE_DEFORM'}:
        return mod.is_bound
    if kind == 'CORRECTIVE_SMOOTH':
        return mod.rest_source == 'BIND' or mod.is_bind
    if kind == 'LAPLACIANDEFORM':
        return mod.is_bind
    if kind == 'HOOK':
        return len(mod.vertex_indices) != 0
    return kind in {'MESH_CACHE', 'MESH_SEQUENCE_CACHE', 'CLOTH', 'SOFT_BODY', 'PARTICLE_SYSTEM',
                    'PARTICLE_INSTANCE', 'DYNAMIC_PAINT', 'FLUID', 'SURFACE', 'NODES', 'MULTIRES'}


def _bake_poll(context, action):
    if not _object_mode(context) or not context.scene.collection.is_editable:
        return False
    objects = _bake_targets(context, action)
    if not _editable(objects):
        return False
    has_target = False
    for obj in objects:
        if (not obj.data.is_editable or obj.data.users > 1 or obj.data.shape_keys or obj.override_library or
                _has_animation(obj)):
            return False
        if action == _BAKE_OPTIONS:
            # Skip wholly retained stacks. For a changed mesh inspect even
            # disabled and downstream bindings before making a temporary copy.
            if obj.modifiers[0].type in ONLY_DEFORM:
                continue
            if any(_bake_index_dependency(mod) for mod in obj.modifiers):
                return False
        deform_seen = False
        for modifier in obj.modifiers:
            is_deform = modifier.type in ONLY_DEFORM
            if action == _BAKE_OPTIONS and is_deform:
                break
            if action.endswith('NON_DEFORM') and is_deform:
                deform_seen = True
                continue
            if deform_seen or not modifier.show_viewport or modifier.type == 'COLLISION':
                return False
            has_target = True
    return has_target


def _bake_snapshot(context):
    from .context_history import _identity
    active = context.view_layer.objects.active
    stacks = []
    for obj in _bake_targets(context, _BAKE_OPTIONS):
        # The shared signature excludes viewport enablement. Also keep modifier
        # target identities so swapping a cage or controller invalidates this dialog.
        refs = tuple((mod.show_viewport, tuple(
            (prop.identifier, value.as_pointer() if value else 0)
            for prop in mod.bl_rna.properties if prop.type == 'POINTER' and not prop.is_readonly
            for value in (getattr(mod, prop.identifier),))) for mod in obj.modifiers)
        stacks.append((node_evaluation._signature(obj), refs))
    return (context.scene.frame_current_final, _identity(active) if active else None,
            tuple(_identity(obj) for obj in _selected(context)), tuple(stacks))


def _apply_modifier(context, obj, name):
    with context.temp_override(object=obj, active_object=obj, selected_objects=[obj], selected_editable_objects=[obj]):
        return bpy.ops.object.modifier_apply('EXEC_DEFAULT', False, modifier=name)


def _restore_modifier_stack(context, obj, backup):
    with context.temp_override(object=backup, active_object=backup,
            selected_objects=[backup, obj], selected_editable_objects=[backup, obj]):
        for modifier in backup.modifiers:
            # Commit only removes modifiers. Preserve every surviving instance,
            # including bound deformer caches and unsupported native-copy types.
            if obj.modifiers.get(modifier.name) is not None:
                continue
            if modifier.type == 'HOOK':
                restored = obj.modifiers.new(modifier.name, 'HOOK')
                _restore_hook(modifier, restored)
            else:
                result = bpy.ops.object.modifier_copy_to_selected('EXEC_DEFAULT', False, modifier=modifier.name)
                if result != {'FINISHED'} or obj.modifiers.get(modifier.name) is None:
                    raise RuntimeError('Could not restore modifier: ' + modifier.name)
    with context.temp_override(object=obj, active_object=obj,
            selected_objects=[obj], selected_editable_objects=[obj]):
        for index, modifier in enumerate(backup.modifiers):
            if obj.modifiers.find(modifier.name) != index:
                result = bpy.ops.object.modifier_move_to_index('EXEC_DEFAULT', False,
                    modifier=modifier.name, index=index)
                if result != {'FINISHED'}:
                    raise RuntimeError('Could not restore modifier order: ' + modifier.name)


def _restore_hook(source, target):
    # Fixed Hook RNA only; native copy-to-selected explicitly excludes Hook.
    # Set target/bone before inverse, because their setters recalculate inverse.
    for name in ('object', 'subtarget', 'strength', 'falloff_type', 'falloff_radius',
                 'use_falloff_uniform', 'vertex_group', 'invert_vertex_group',
                 'show_viewport', 'show_render', 'show_in_editmode', 'show_on_cage', 'show_expanded'):
        setattr(target, name, getattr(source, name))
    target.center = source.center.copy()
    target.matrix_inverse = source.matrix_inverse.copy()
    target.vertex_indices_set(tuple(source.vertex_indices))
    source_mapping, target_mapping = source.falloff_curve, target.falloff_curve
    for name in ('use_clip', 'clip_min_x', 'clip_min_y', 'clip_max_x', 'clip_max_y', 'extend'):
        setattr(target_mapping, name, getattr(source_mapping, name))
    target_mapping.initialize()
    for old_curve, new_curve in zip(source_mapping.curves, target_mapping.curves):
        while len(new_curve.points) > 2:
            new_curve.points.remove(new_curve.points[-2])
        new_curve.points[0].location = old_curve.points[0].location
        new_curve.points[-1].location = old_curve.points[-1].location
        for point in list(old_curve.points)[1:-1]:
            new_curve.points.new(*point.location)
        for old_point, new_point in zip(old_curve.points, new_curve.points):
            new_point.handle_type = old_point.handle_type
    target_mapping.update()


def _remove_modifier(obj, modifier):
    obj.modifiers.remove(modifier)


class OBJECT_OT_axismeld_m3_bake_history(Operator):
    bl_idname = 'object.axismeld_m3_bake_history'
    bl_label = 'Bake Mesh Modifier History'
    bl_options = {'REGISTER', 'UNDO'}
    action: EnumProperty(items=[(key, key.replace('_', ' ').title(), '') for key in (
        'SELECTED', 'ALL', 'SELECTED_NON_DEFORM', 'ALL_NON_DEFORM', _BAKE_OPTIONS)])
    before_only: bpy.props.BoolProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _object_mode(context)

    def invoke(self, context, event):
        if self.action != _BAKE_OPTIONS:
            return self.execute(context)
        from . import menubar_runtime
        from .context_history import _text
        self._token = menubar_runtime.source_token(context)
        if not self._token or not _bake_poll(context, _BAKE_OPTIONS):
            return {'CANCELLED'}
        try:
            self._snapshot = _bake_snapshot(context)
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
            return {'CANCELLED'}
        targets = _bake_targets(context, _BAKE_OPTIONS)
        counts = [len(_bake_names(obj, _BAKE_OPTIONS)) for obj in targets]
        self._counts = (len(targets) - counts.count(0), sum(counts),
                        sum(len(obj.modifiers) for obj in targets) - sum(counts), counts.count(0))
        self._strict_available = _bake_poll(context, 'SELECTED_NON_DEFORM')
        self.before_only = not self._strict_available
        return context.window_manager.invoke_props_dialog(
            self, width=470, translate=False,
            title=_text(context, 'Non-Deformer History', '非变形器历史'),
            confirm_text=_text(context, 'Bake', '烘焙'))

    def draw(self, context):
        if self.action != _BAKE_OPTIONS:
            self.layout.prop(self, 'action')
            return
        if not hasattr(self, '_counts'):
            return
        from .context_history import _text
        ui = self.layout
        row = ui.row()
        row.enabled = self._strict_available
        row.prop(self, 'before_only', translate=False,
                 text=_text(context, 'Only before the first deformer', '仅首个变形器之前'))
        if not self._strict_available:
            ui.label(text=_text(context, 'Later modeling modifiers must remain in the stack.',
                                '变形器之后还有建模修改器，只能保留后续堆栈。'), icon='INFO', translate=False)
        ui.label(text=_text(context, 'Without deformers the entire stack is baked.',
                            '没有变形器时烘焙整个堆栈。'), translate=False)
        ui.label(text=_text(context, 'Meshes: {}    Apply: {}    Keep: {}    No prefix: {}',
                            '处理网格 {}    应用修改器 {}    保留修改器 {}    无前缀跳过 {}').format(*self._counts),
                 translate=False)
        ui.label(text=_text(context, 'Topology changes can invalidate existing binds and caches.',
                            '拓扑变化可能使现有绑定和缓存失效。'), icon='ERROR', translate=False)

    def execute(self, context):
        if self.action != _BAKE_OPTIONS:
            if hasattr(self, '_snapshot'):
                return {'CANCELLED'}
            return self._apply(context, self.action)
        from . import menubar_runtime
        from .context_history import _text
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        if not source or not hasattr(self, '_snapshot'):
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            action = _BAKE_OPTIONS if self.before_only else 'SELECTED_NON_DEFORM'
            try:
                unchanged = (_bake_poll(context, _BAKE_OPTIONS) and _bake_poll(context, action) and
                             self._snapshot == _bake_snapshot(context))
            except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
                unchanged = False
            if not unchanged:
                self.report({'WARNING'}, _text(context, 'Selection or modifier stack changed. Reopen options.',
                                               '选区或修改器堆栈已变化，请重新打开选项。'))
                return {'CANCELLED'}
            return self._apply(context, action)

    def _apply(self, context, action):
        if not _bake_poll(context, action):
            return {'CANCELLED'}
        selected = set(_selected_flags(context))
        active = context.view_layer.objects.active
        prepared = []
        backups = []
        committed = []
        try:
            # Every native application happens on an isolated copy first. A
            # cancelled/failed Apply leaves all original objects and stacks intact.
            for obj in _bake_targets(context, action):
                names = _bake_names(obj, action)
                if not names:
                    continue
                duplicate = obj.copy()
                duplicate.data = obj.data.copy()
                prepared.append((obj, duplicate, names, obj.data))
                backup = obj.copy()
                backups.append((obj, backup))
                context.scene.collection.objects.link(duplicate)
                context.scene.collection.objects.link(backup)
                context.view_layer.update()
                for name in names:
                    if self.action == _BAKE_OPTIONS and (
                            not duplicate.modifiers or duplicate.modifiers[0].name != name or
                            duplicate.modifiers[0].type in ONLY_DEFORM):
                        raise RuntimeError('Unexpected modifier order: ' + name)
                    if _apply_modifier(context, duplicate, name) != {'FINISHED'}:
                        raise RuntimeError('Native modifier Apply cancelled: ' + name)
                    if duplicate.modifiers.get(name) is not None:
                        raise RuntimeError('Native modifier Apply did not bake: ' + name)
            # All linked/read-only/shape-key and operator checks have succeeded.
            for obj, duplicate, names, _original_data in prepared:
                committed.append(obj)
                obj.data = duplicate.data
                for name in names:
                    _remove_modifier(obj, obj.modifiers[name])
        except Exception as error:
            # Preparation failure occurs before originals are changed. The commit
            # consists only of assignments/removals on prevalidated local IDs.
            for obj, _duplicate, _names, original_data in prepared:
                if obj.data != original_data:
                    obj.data = original_data
            for obj, backup in backups:
                if obj not in committed:
                    continue
                _restore_modifier_stack(context, obj, backup)
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        finally:
            for _obj, backup in backups:
                bpy.data.objects.remove(backup, do_unlink=True)
            for _obj, duplicate, _names, _original_data in prepared:
                data = duplicate.data
                bpy.data.objects.remove(duplicate, do_unlink=True)
                if data.users == 0:
                    bpy.data.meshes.remove(data)
            _restore_selection(context, selected, active)
        return {'FINISHED'}


DELETE_FAMILIES = {'DELETE_HOOK': frozenset({'HOOK'}), 'DELETE_LATTICE': frozenset({'LATTICE'}),
                   'DELETE_NONLINEAR': frozenset({'SIMPLE_DEFORM', 'WAVE'}), 'DELETE_CURVE': frozenset({'CURVE'})}


def _family_targets(context, action):
    kinds = DELETE_FAMILIES[action]
    return tuple(obj for obj in context.scene.objects if any(modifier.type in kinds for modifier in obj.modifiers))


def _path_source_supported(source):
    # A static standalone curve has no dependency back into a future follower.
    # Reject parent/constraint/modifier, bevel/taper-object and animation networks
    # instead of trying to infer arbitrary dependency-graph paths in Python.
    data = source.data
    return (source.parent is None and not source.constraints and not source.modifiers and
            not _has_animation(source) and not _has_animation(data) and
            data.bevel_object is None and data.taper_object is None)


def _relationship_poll(context, action):
    if not _object_mode(context):
        return False
    if action in DELETE_FAMILIES:
        objects = _family_targets(context, action)
        return (context.scene.collection.is_editable and _editable(objects) and
                all(not obj.override_library and not _has_animation(obj)
                    for obj in objects))
    source = context.active_object
    selected = _selected(context)
    if not source or source not in selected or len(selected) < 2 or not _editable(selected):
        return False
    targets = tuple(obj for obj in selected if obj != source)
    if action == 'PATH':
        return (source.type == 'CURVE' and source.data.is_editable and len(source.data.splines) == 1 and
                _path_source_supported(source) and _path_has_length(source) and
                all(not obj.parent and not obj.constraints and
                    not any(abs(value) > 1e-8 for value in obj.delta_location) and
                    not _has_animation(obj) for obj in targets))
    if action == 'REPLACE':
        return replace_options.allowed(context, direct=True)
    keys = _custom_keys(context)
    return bool(keys) and all(not obj.override_library and all(key not in obj or
        isinstance(obj[key], (str, float, int, bool)) for key in keys) for obj in targets)


def _path_has_length(source):
    spline = source.data.splines[0]
    points = spline.bezier_points if spline.type == 'BEZIER' else spline.points
    positions = [Vector(point.co[:3]) for point in points]
    return len(positions) > 1 and any((point - positions[0]).length > 1e-8 for point in positions[1:])


class OBJECT_OT_axismeld_m3_relationship(Operator):
    bl_idname = 'object.axismeld_m3_relationship'
    bl_label = 'Modeling Object Relationship'
    bl_options = {'REGISTER', 'UNDO'}
    action: EnumProperty(items=[(key, key.replace('_', ' ').title(), '')
                               for key in ('PATH', 'REPLACE', 'TRANSFER', *DELETE_FAMILIES)])

    @classmethod
    def poll(cls, context):
        return _object_mode(context)

    def execute(self, context):
        if not _relationship_poll(context, self.action):
            return {'CANCELLED'}
        if self.action in DELETE_FAMILIES:
            return self._delete_family(context)
        source = context.active_object
        targets = tuple(sorted((obj for obj in _selected(context) if obj != source), key=lambda obj: obj.name))
        if self.action == 'REPLACE':
            if not replace_options.ready(context, direct=True):
                self.report({'WARNING'}, iface('Cannot replace protected or externally referenced geometry.'))
                return {'CANCELLED'}
            original = {obj: obj.data for obj in targets}
            try:
                result = bpy.ops.object.make_links_data('EXEC_DEFAULT', False, type='OBDATA')
                if result != {'FINISHED'}:
                    raise RuntimeError('Native Link Object Data cancelled')
                return result
            except Exception as error:
                for obj, data in original.items():
                    obj.data = data
                self.report({'ERROR'}, str(error))
                return {'CANCELLED'}
        if self.action == 'TRANSFER':
            keys = _custom_keys(context)
            values = {key: source[key] for key in keys}
            original = {obj: {key: (key in obj, obj.get(key)) for key in keys} for obj in targets}
            try:
                for obj in targets:
                    for key, value in values.items():
                        obj[key] = value
            except Exception as error:
                for obj, properties in original.items():
                    for key, (existed, value) in properties.items():
                        if existed:
                            obj[key] = value
                        elif key in obj:
                            del obj[key]
                self.report({'ERROR'}, str(error))
                return {'CANCELLED'}
            return {'FINISHED'}
        original = {obj: obj.matrix_basis.copy() for obj in targets}
        original_path = source.data.use_path
        created = []
        try:
            source.data.use_path = True
            for index, obj in enumerate(targets):
                constraint = obj.constraints.new('FOLLOW_PATH')
                created.append((obj, constraint))
                constraint.name = 'AxisMeld Curve Placement'
                constraint.target = source
                constraint.use_fixed_location = True
                denominator = len(targets) if source.data.splines[0].use_cyclic_u else max(1, len(targets) - 1)
                constraint.offset_factor = index / denominator
                constraint.use_curve_follow = True
                constraint.forward_axis = 'FORWARD_X'
                constraint.up_axis = 'UP_Z'
                obj.location = (0.0, 0.0, 0.0)
            context.view_layer.update()
        except Exception as error:
            for obj, constraint in created:
                obj.constraints.remove(constraint)
            for obj, matrix in original.items():
                obj.matrix_basis = matrix
            source.data.use_path = original_path
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}

    def _delete_family(self, context):
        selected, active = set(_selected_flags(context)), context.active_object
        backups = []
        try:
            for obj in _family_targets(context, self.action):
                backup = obj.copy()
                backups.append((obj, backup))
                context.scene.collection.objects.link(backup)
            for obj, _backup in backups:
                for modifier in tuple(obj.modifiers):
                    if modifier.type in DELETE_FAMILIES[self.action]:
                        _remove_modifier(obj, modifier)
        except Exception as error:
            for obj, backup in backups:
                _restore_modifier_stack(context, obj, backup)
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        finally:
            for _obj, backup in backups:
                bpy.data.objects.remove(backup, do_unlink=True)
            _restore_selection(context, selected, active)
        return {'FINISHED'}


def _frame_targets(context):
    """Native use_all_regions is scoped to an area and can move locked scene cameras."""
    if not context.window or context.screen != context.window.screen:
        return
    for area in context.screen.areas:
        if area.type != 'VIEW_3D':
            continue
        view = area.spaces.active
        if view.lock_object or view.lock_cursor:
            continue
        regions = [region for region in area.regions if region.type == 'WINDOW']
        free = [region for region in regions if region.width > 1 and region.height > 1 and
                region.data and region.data.view_perspective != 'CAMERA']
        if len(free) == len(regions) > 1:
            yield area, free[0], True
        else:
            for region in free:
                yield area, region, False


class VIEW3D_OT_axismeld_m3_frame_all(Operator):
    bl_idname = 'view3d.axismeld_m3_frame_all'
    bl_label = 'Frame All in All Panes'
    bl_options = {'INTERNAL'}

    target: EnumProperty(items=(('ALL', 'All', ''), ('SELECTED', 'Selection', ''),
                                ('CHILDREN', 'Selection with Children', '')),
                         default='ALL', options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(context.area and context.area.type == 'VIEW_3D' and
                    next(_frame_targets(context), None))

    def execute(self, context):
        operation = bpy.ops.view3d.view_all if self.target == 'ALL' else bpy.ops.view3d.view_selected
        kwargs = ({'center': False} if self.target == 'ALL' else
                  {'use_axismeld_children': self.target == 'CHILDREN', 'use_axismeld_center': False})
        finished = False
        for area, region, all_regions in _frame_targets(context):
            with context.temp_override(area=area, region=region):
                if (not context.region_data or context.region_data.view_perspective == 'CAMERA' or
                        not operation.poll()):
                    continue
                result = operation('EXEC_DEFAULT', False, use_all_regions=all_regions, **kwargs)
                finished |= 'FINISHED' in result
        return {'FINISHED'} if finished else {'CANCELLED'}


def _prefix_writable(obj):
    return (obj.is_editable and not obj.library and not obj.override_library and
            not obj.is_property_readonly('name'))


def _prefix_targets(context):
    # Object.children scans all objects. Build the reverse index only at invoke and confirm.
    roots = _selected(context)
    if not roots or not _object_mode(context):
        return (), None
    children = {}
    for obj in context.blend_data.objects:
        if obj.parent:
            children.setdefault(obj.parent, []).append(obj)
    targets = {}
    pending = list(roots)
    while pending:
        obj = pending.pop()
        if obj in targets:
            continue
        if not _prefix_writable(obj):
            return (), None
        targets[obj] = (obj.session_uid, obj.name, obj.parent.session_uid if obj.parent else 0)
        pending.extend(children.get(obj, ()))
    if (not targets.keys() <= set(context.scene.objects) or
            any(obj in targets for scene in context.blend_data.scenes if scene != context.scene
                for obj in scene.objects)):
        return (), None
    return tuple(targets), (frozenset(obj.session_uid for obj in roots), frozenset(targets.values()))


class OBJECT_OT_axismeld_m3_prefix_hierarchy_names(Operator):
    bl_idname = 'object.axismeld_m3_prefix_hierarchy_names'
    bl_label = 'Prefix Hierarchy Names...'
    bl_options = {'UNDO', 'INTERNAL'}

    prefix: StringProperty(name='Prefix', default='prefix_', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        if bpy.app.background or not _object_mode(context):
            return False
        roots = _selected(context)
        return bool(roots) and all(_prefix_writable(obj) for obj in roots)

    def invoke(self, context, _event):
        from . import menubar_runtime
        from bl_ui.space_axismeld_layout import _t
        self._source = menubar_runtime.source_token(context)
        objects, self._snapshot = _prefix_targets(context)
        if not objects or not self._source:
            self.report({'WARNING'}, _t(context, 'All objects must be local, editable and unique to this scene',
                                        '层级中的所有物体必须可编辑、来自本地且仅属于当前场景'))
            return {'CANCELLED'}
        self._count = len(objects)
        return context.window_manager.invoke_props_dialog(
            self, width=350, title=_t(context, 'Prefix Hierarchy Names', '为层级名称添加前缀'),
            confirm_text=_t(context, 'Rename', '重命名'))

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        row = self.layout.row()
        row.activate_init = True
        row.prop(self, 'prefix', text=_t(context, 'Prefix', '前缀'), translate=False)
        self.layout.label(text=_t(context, f'{self._count} objects, including hidden descendants',
                                  f'共 {self._count} 个物体，包含隐藏的后代'), translate=False)

    def execute(self, context):
        from . import menubar_runtime, quick_names
        from bl_ui.space_axismeld_layout import _t
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        prefix = self.prefix
        if not prefix or prefix.strip() != prefix or not prefix.isprintable():
            self.report({'WARNING'}, _t(context, 'Enter a prefix without surrounding spaces',
                                        '请输入前缀，首尾不能有空格'))
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            objects, snapshot = _prefix_targets(bpy.context)
            if not objects or snapshot != self._snapshot:
                self.report({'WARNING'}, _t(context, 'Selection or hierarchy changed. Open the dialog again.',
                                            '选择或层级已变化，请重新打开对话框'))
                return {'CANCELLED'}
            if any(len((prefix + obj.name).encode('utf8')) > 255 for obj in objects):
                self.report({'WARNING'}, _t(context, 'An object name exceeds 255 UTF-8 bytes',
                                            '物体名称超过 255 个 UTF-8 字节'))
                return {'CANCELLED'}
            changes = [(obj, obj.name, prefix + obj.name) for obj in objects]
            outcome = quick_names.rename_batch(bpy.context, changes)
        changed, english, chinese = outcome
        level = 'INFO' if changed and outcome != quick_names._INCOMPLETE else 'WARNING'
        self.report({level}, _t(context, english, chinese))
        return {'FINISHED'} if changed else {'CANCELLED'}


def _frame_hierarchy(context):
    if context.mode != 'OBJECT' or context.selected_objects:
        return True
    # Source isolation can hide a valid selection in another area of the same screen.
    for area, region, _ in _frame_targets(context):
        if area != context.area:
            with context.temp_override(area=area, region=region):
                if context.selected_objects:
                    return True
    return False


COMMAND_POLLS = {
    **curve_create_options.COMMAND_POLLS, **volume_primitives.COMMAND_POLLS,
    **attribute_sample_options.COMMAND_POLLS, **display_gizmos.COMMAND_POLLS,
    **visibility_families.COMMAND_POLLS, **select_bones.COMMAND_POLLS,
    **convert_type_displace.COMMAND_POLLS, **pixel_move.COMMAND_POLLS,
    **constraint_mute.COMMAND_POLLS,
    **asset_controls.COMMAND_POLLS,
    **asset_nodes.COMMAND_POLLS,
    **asset_fields.COMMAND_POLLS,
    **asset_locks.COMMAND_POLLS,
    **asset_templates.COMMAND_POLLS,
    **prune_groups.COMMAND_POLLS,
    **simulation_view.COMMAND_POLLS,
    **expression_view.COMMAND_POLLS,
    **muscle_keepout.COMMAND_POLLS,
    **muscle_bind.COMMAND_POLLS,
    **muscle_selection.COMMAND_POLLS,
    **muscle_stretch.COMMAND_POLLS,
    **muscle_history.COMMAND_POLLS,
    **muscle_displace.COMMAND_POLLS,
    **muscle_direction.COMMAND_POLLS,
    **muscle_cache.COMMAND_POLLS,
    **muscle_collision.COMMAND_POLLS,
    **muscle_shader.COMMAND_POLLS,
    **muscle_smooth_attach.COMMAND_POLLS,
    **muscle_master.COMMAND_POLLS,
    **muscle_rest.COMMAND_POLLS,
    **muscle_shapes.COMMAND_POLLS,
    **muscle_multi.COMMAND_POLLS,
    **muscle_skin.COMMAND_POLLS,
    **muscle_relative.COMMAND_POLLS,
    **muscle_fat.COMMAND_POLLS,
    **muscle_unlink.COMMAND_POLLS,
    **muscle_repair.COMMAND_POLLS,
    **muscle_creator.COMMAND_POLLS,
    **muscle_attach.COMMAND_POLLS,
    **muscle_capsule.COMMAND_POLLS,
    **muscle_spline.COMMAND_POLLS,
    **muscle_weight.COMMAND_POLLS,
    **stroke_path.COMMAND_POLLS,
    **rigid_view.COMMAND_POLLS,
    **stroke_preview.COMMAND_POLLS,
    **ink_tubes.COMMAND_POLLS,
    **script_paint.COMMAND_POLLS,
    **ml_deformer.COMMAND_POLLS,
    **animation_snapshots.COMMAND_POLLS,
    **sculpt_cast.COMMAND_POLLS,
    **wrinkle.COMMAND_POLLS,
    **hair_mesh.COMMAND_POLLS,
    **point_mesh.COMMAND_POLLS,
    **liquid_mesh.COMMAND_POLLS,
    **stroke_convert.COMMAND_POLLS,
    **stroke_nurbs.COMMAND_POLLS, **texture_to_geometry.COMMAND_POLLS, **illustrator_create.COMMAND_POLLS,
    **create_camera.COMMAND_POLLS, **create_light.COMMAND_POLLS, **world_light.COMMAND_POLLS,
    **asset_members.COMMAND_POLLS, **create_set.COMMAND_POLLS, **create_asset.COMMAND_POLLS, **free_image_plane.COMMAND_POLLS,
    **nurbs_display_options.COMMAND_POLLS, **visibility_options.COMMAND_POLLS,
    'modify.pause_modifiers': lambda c: node_evaluation.available(c, False),
    'modify.resume_modifiers': lambda c: node_evaluation.available(c, True),
    **match_options.COMMAND_POLLS, **selection_by_type_ui.COMMAND_POLLS,
    **bounds_options.COMMAND_POLLS, **convert_preview.COMMAND_POLLS, **display_options.COMMAND_POLLS,
    **edges_to_curve.COMMAND_POLLS, **pivot_options.COMMAND_POLLS,
    **align_objects_options.COMMAND_POLLS, **align_tool.COMMAND_POLLS, **normal_move_options.COMMAND_POLLS,
    **point_to_point.COMMAND_POLLS, **replace_options.COMMAND_POLLS, **universal_options.COMMAND_POLLS,
    **type_tool.COMMAND_POLLS,
    **position_markers.COMMAND_POLLS,
    **group_options.COMMAND_POLLS, **parent_options.COMMAND_POLLS, **transfer_attribute_options.COMMAND_POLLS,
    **face_corners.COMMAND_POLLS,
    **parameter_pick.COMMAND_POLLS,
    **euler_order.COMMAND_POLLS,
    'selection.component_boundary': _component_boundary_poll,
    **{'display.viewport_' + action.lower(): plugin_vr_shapes.can_toggle for action in plugin_vr_shapes.FILTERS},
    'display.viewport_image_planes': image_filter_available,
    'display.viewport_dimensions': measurement_filter_available,
    'display.joint_size': joint_size.available,
    'display.ik_joint_size': joint_size.chain_available,
    'display.ik_handle_size': joint_size.handle_available,
    **jiggle_cache.COMMAND_POLLS,
    **jiggle.COMMAND_POLLS,
    **pose_interpolator.COMMAND_POLLS,
    pose_correction.KEY: lambda context: pose_correction.available(context)[0],
    **{'display.viewport_' + action.lower(): view_target_filters.editable for action in view_target_filters.ROWS},
    **{'display.viewport_' + action.lower(): lambda context, action=action: role_filter_available(context, action)
       for action in VIEWPORT_ROLES},
    **scene_assembly.COMMAND_POLLS,
    'object.group_lods': manual_lods.can_create,
    'object.group_lods.options': manual_lods.has_groups,
    'object.ungroup_lods': manual_lods.has_groups,
    **{key: (lambda context, preset=preset: object_picking.available(context, preset))
       for key, preset in object_picking.COMMANDS.items()},
    nurbs_primitives.EXIT_AFTER: lambda context: nurbs_primitives.SETTINGS[nurbs_primitives.INTERACTIVE],
    'display.frame_children_all': _frame_hierarchy,
    **dict.fromkeys(WINDOW_UI_COMMANDS, _workspace_bars_editable),
    camera_cuts.KEY: camera_cuts.available,
    'display.restore_ui': lambda context: _workspace_bars_editable(context) and window_elements.can_restore(context),
    'edit.group': lambda context: OBJECT_OT_axismeld_m3_group.poll(context),
    'edit.ungroup': _ungroupable,
    'edit.cut_objects': lambda context: MESH_OT_axismeld_m3_cut.poll(context),
    'edit.duplicate_repeat_transform': _last_duplicate,
    'selection.hierarchy': lambda context: bool(_selected(context)),
    'modify.search_replace_names': lambda context: not bpy.app.background and any(
        obj.is_editable and not obj.override_library for obj in context.selected_editable_objects),
    # Native Select Similar tests mesh hide flags, not per-viewport face masks.
    'selection.similar': lambda context: context.mode == 'OBJECT' or (
        context.mode == 'EDIT_MESH' and (context.space_data.local_view is None or
                                         not context.space_data.axismeld_isolate_counts())),
    'selection.control_points': lambda context: context.active_object is not None and
        context.active_object.type in {'CURVE', 'SURFACE', 'LATTICE'} and context.active_object.data.is_editable,
    'selection.face_path': lambda context: context.mode == 'EDIT_MESH' and
        tuple(context.tool_settings.mesh_select_mode) == (False, False, True),
    'object.geometry_to_bounds': _bounds_poll,
    'object.property_edit': lambda context: bool(_custom_keys(context)),
    'object.property_delete': lambda context: bool(_custom_keys(context)),
    'transform.reset_all': lambda context: _match_poll(context, 'RESET'),
    'transform.reset_all.options': lambda context: transform_options.allowed(context, False),
    'transform.apply_all.options': lambda context: transform_options.allowed(context, True),
}
for identifier in (*SETTINGS, 'display.xray'):
    COMMAND_POLLS[identifier] = lambda context, identifier=identifier: _setting_available(context, identifier)
for identifier in ('display.nurbs_hull', 'display.nurbs_rough', 'display.nurbs_medium', 'display.nurbs_fine'):
    COMMAND_POLLS[identifier] = lambda context: (context.mode == 'OBJECT' and context.active_object is not None
        and context.active_object.type in {'CURVE', 'SURFACE'} and context.active_object.data.is_editable)
for spec in SPECS:
    call = spec.calls[0]
    values = dict(call.kwargs)
    if call.operator == 'curve.axismeld_nurbs_primitive':
        COMMAND_POLLS[spec.id] = lambda context, kind=values['kind']: nurbs_primitives.available(context, kind)
    elif call.operator == 'object.axismeld_m3_create':
        COMMAND_POLLS[spec.id] = lambda context, kind=values['kind']: _creation_poll(context, kind)
    elif spec.id == 'display.toggle_visibility':
        COMMAND_POLLS[spec.id] = lambda context: (
            component_visibility.allowed(context) if context.mode == 'EDIT_MESH'
            else visibility_options.available(context))
    elif spec.id == 'display.solid':
        COMMAND_POLLS[spec.id] = lambda context: (
            bpy.ops.view3d.axismeld_surface_cage_clear.poll() if context.mode == 'EDIT_SURFACE' else
            _display_poll(context, 'SOLID'))
    elif call.operator == 'view3d.axismeld_m3_object_display':
        COMMAND_POLLS[spec.id] = lambda context, action=values['action']: _display_poll(context, action)
    elif call.operator == 'transform.axismeld_m3_match' and values['action'] != 'RESET':
        COMMAND_POLLS[spec.id] = lambda context, action=values['action']: _match_poll(context, action)
    elif call.operator == 'object.axismeld_m3_bake_history':
        COMMAND_POLLS[spec.id] = lambda context, action=values['action']: _bake_poll(context, action)
    elif call.operator == 'object.axismeld_m3_relationship':
        COMMAND_POLLS[spec.id] = lambda context, action=values['action']: _relationship_poll(context, action)
    elif call.operator == 'mesh.select_similar':
        kind = values['type']
        domain = 0 if kind.startswith('VERT_') else (1 if kind.startswith('EDGE_') else 2)
        COMMAND_POLLS[spec.id] = lambda context, domain=domain: (context.mode == 'EDIT_MESH' and
                                                                context.tool_settings.mesh_select_mode[domain])


classes = (*asset_members.classes, *create_camera.classes, *create_light.classes, *world_light.classes, *create_set.classes, *create_asset.classes, *free_image_plane.classes,
           *curve_create_options.classes, *volume_primitives.classes, *display_gizmos.classes,
           *camera_cuts.classes,
           *attribute_sample_options.classes, *visibility_families.classes, *select_bones.classes,
           *convert_type_displace.classes, *pixel_move.classes, *mask_select.classes, *object_walk.classes,
           *asset_attach.classes, *asset_controls.classes, *asset_nodes.classes,
           *asset_fields.classes, *asset_locks.classes, *asset_templates.classes,
           *simulation_view.classes,
           *expression_view.classes,
           *muscle_keepout.classes,
           *muscle_bind.classes,
           *muscle_selection.classes,
           *muscle_stretch.classes,
           *muscle_history.classes,
           *muscle_displace.classes,
           *muscle_direction.classes,
           *muscle_cache.classes,
           *muscle_collision.classes,
           *muscle_shader.classes,
           *muscle_smooth_attach.classes,
           *muscle_master.classes,
           *muscle_rest.classes,
           *muscle_shapes.classes,
           *muscle_multi.classes,
           *muscle_skin.classes,
           *muscle_relative.classes,
           *muscle_fat.classes,
           *muscle_unlink.classes,
           *muscle_repair.classes,
           *muscle_creator.classes,
           *muscle_attach.classes,
           *muscle_capsule.classes,
           *muscle_spline.classes,
           *muscle_weight.classes,
           *stroke_path.classes,
           *rigid_view.classes,
           *stroke_preview.classes,
           *ink_tubes.classes,
           *script_paint.classes,
           *ml_deformer.classes,
           *animation_snapshots.classes,
           *constraint_mute.classes, *prune_groups.classes, *sculpt_cast.classes, *wrinkle.classes,
           *hair_mesh.classes, *point_mesh.classes, *liquid_mesh.classes,
           *joint_mask.classes, *mask_return.classes, *particle_mask.classes,
           *stroke_convert.classes, *stroke_nurbs.classes, *texture_to_geometry.classes, *illustrator_create.classes,
           TRANSFORM_OT_axismeld_proportional_options,
           *component_visibility.classes, *nurbs_display_options.classes, *visibility_options.classes,
           *node_evaluation.classes, *cluster_curve.classes, *contiguous_options.classes,
           *face_corners.classes, *similar_options.classes, *transform_options.classes,
           *match_options.classes, *selection_by_type_ui.classes, *joint_size.classes,
           *bounds_options.classes, *convert_preview.classes, *display_options.classes,
           *edges_to_curve.classes, *pivot_options.classes,
           *align_objects_options.classes, *align_tool.classes, *normal_move_options.classes,
           *point_to_point.classes, *replace_options.classes, *snap_together_options.classes, *universal_options.classes,
           *type_tool.classes,
           *parameter_pick.classes, *group_options.classes, *parent_options.classes, *transfer_attribute_options.classes,
           *jiggle_cache.classes, *jiggle.classes, *pose_correction.classes, *pose_interpolator.classes, *scene_assembly.classes, *manual_lods.classes, *model_lods.classes, *surface_border.classes, *surface_hull.classes,
           *surface_cv_visibility.classes,
           position_markers.VIEW3D_OT_axismeld_position_markers,
           VIEW3D_OT_axismeld_m3_construction_visibility,
           VIEW3D_OT_axismeld_m3_control_visibility, VIEW3D_OT_axismeld_m3_wrap_visibility, *custom_axis_ops.classes, window_elements.SCREEN_OT_axismeld_ui_elements, TRANSFORM_OT_axismeld_m3_point_to_point,
           VIEW3D_OT_axismeld_m3_object_annotation,
           object_picking.VIEW3D_OT_axismeld_m3_object_picking,
           nurbs_primitives.CURVE_OT_axismeld_nurbs_workflow,
           default_manipulator.VIEW3D_OT_axismeld_m3_default_manipulator,
           MESH_OT_axismeld_m3_polygon_extra, nurbs_primitives.CURVE_OT_axismeld_nurbs_primitive,
           TRANSFORM_OT_axismeld_m3_two_points, TRANSFORM_OT_axismeld_m3_three_points,
           OBJECT_OT_axismeld_m3_group, OBJECT_OT_axismeld_m3_ungroup, TRANSFORM_OT_axismeld_m3_match, TRANSFORM_OT_axismeld_m3_match_pivots,
           TRANSFORM_OT_axismeld_m3_bake_pivot, MESH_OT_axismeld_m3_cut,
           OBJECT_OT_axismeld_m3_duplicate_special, OBJECT_OT_axismeld_m3_duplicate_repeat, MESH_OT_axismeld_m3_delete_components, OBJECT_OT_axismeld_m3_select,
           VIEW3D_OT_axismeld_viewport_filter, OBJECT_OT_axismeld_m3_setting, OBJECT_OT_axismeld_m3_create, VIEW3D_OT_axismeld_m3_object_display, VIEW3D_OT_axismeld_m3_frame_all,
           MESH_OT_axismeld_m3_selection_convert, OBJECT_OT_axismeld_m3_rotation_order, OBJECT_OT_axismeld_m3_reorder_rotation,
           OBJECT_OT_axismeld_m3_custom_property,
           VIEW3D_OT_axismeld_m3_bounds, VIEW3D_OT_axismeld_m3_wire_color, OBJECT_OT_axismeld_m3_bake_history,
           OBJECT_OT_axismeld_m3_prefix_hierarchy_names, OBJECT_OT_axismeld_m3_relationship)
