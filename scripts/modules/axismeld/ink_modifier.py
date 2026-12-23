# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bind a native Grease Pencil Hook to a new or explicitly selected Empty."""

from array import array
from hashlib import blake2b
from math import isfinite, sqrt

import bpy
from bpy.props import FloatProperty
from mathutils import Matrix, Vector

from . import context_view, layer_cleanup, menubar_runtime, parent_options, set_management
from .custom_axis import text


SUPPORTED = frozenset({'create_modifier'})
_ERRORS = (ValueError, ReferenceError, RuntimeError, TypeError, AttributeError, LookupError, ArithmeticError)
_PICK = 'Select an active Grease Pencil object alone or with one plain Empty'
_LAYER = 'Use a visible unlocked active layer with strokes and no layer transform or mask'
_STATIC = 'Use independent local objects without parents, constraints, modifiers or animation'
_VIEW = 'Use an idle Maya viewport with selectable visible Empties and Extras'


def _plain(obj):
    return (obj.mode == 'OBJECT' and not obj.hide_select and not obj.parent and not obj.is_instancer and
            not obj.instance_collection and not obj.modifiers and not obj.constraints and
            not obj.animation_data and not obj.rigid_body and not obj.rigid_body_constraint and
            not obj.asset_data and not obj.is_evaluated and set_management.writable(obj) and
            parent_options._representable(obj.matrix_world))


def _source(context, suffix):
    from .hotbox_generate import _view

    view, obj = context.space_data, context.active_object
    if (suffix not in SUPPORTED or not _view(context) or context.mode != 'OBJECT' or
            layer_cleanup._reason(context, layer_cleanup.PATHS) or not view.show_object_viewport_empty or
            not view.show_object_select_empty or not view.overlay.show_overlays or not view.overlay.show_extras):
        raise ValueError(_VIEW)
    selected = tuple(context.selected_objects)
    if (not obj or obj.type != 'GREASEPENCIL' or obj not in selected or len(selected) not in (1, 2)):
        raise ValueError(_PICK)
    control = next((o for o in selected if o != obj), None)
    if control and (control.type != 'EMPTY' or control.data or control.empty_display_type == 'IMAGE'):
        raise ValueError(_PICK)
    data = obj.data
    if (not data or data.users - int(data.use_fake_user) != 1 or not set_management.writable(data) or
            data.animation_data or obj.shader_effects or
            any(not _plain(o) or not o.visible_get(view_layer=context.view_layer, viewport=view) or
                context_view.camera_hidden(context, o) for o in selected)):
        raise ValueError(_STATIC)
    layer = data.layers.active
    if (not layer or layer.hide or layer.lock or layer.lock_frame or layer.parent_group or layer.parent or
            layer.opacity <= 0 or layer.viewlayer_render or (layer.use_masks and layer.mask_layers) or
            not layer.matrix_local.is_identity or not layer.name or
            sum(other.name == layer.name for other in data.layers) != 1):
        raise ValueError(_LAYER)
    frame = layer.current_frame()
    drawing = frame.drawing if frame else None
    if not drawing or len(drawing.curve_offsets) < 2:
        raise ValueError(_LAYER)
    return obj, control, layer, frame, drawing


def available(context, suffix, *, cache=None):
    try:
        _source(context, suffix)
        return True, ''
    except ValueError as error:
        return False, str(error) or _PICK
    except _ERRORS:
        return False, _PICK


def _stamp(context, source):
    obj, control, layer, frame, drawing = source
    return (menubar_runtime.source_token(context), context.workspace.session_uid, context.scene.session_uid,
            context.view_layer.as_pointer(), context.space_data.as_pointer(), context.scene.frame_current,
            context.scene.frame_subframe, layer_cleanup._id(obj), layer_cleanup._id(obj.data),
            parent_options._rows(obj.matrix_world), layer_cleanup._id(control),
            parent_options._rows(control.matrix_world) if control else (), layer.name, layer.as_pointer(),
            frame.frame_number, drawing.as_pointer(), len(drawing.curve_offsets))


def target(context, suffix, *, cache=None):
    try:
        return _stamp(context, _source(context, suffix))
    except _ERRORS:
        return None


def _capture(context):
    source = _source(context, 'create_modifier')
    obj, control, layer, _, drawing = source
    selected = set(context.selected_objects)
    if (not selected.issubset(context_view.selectable(context)) or
            {o for o in context.view_layer.objects if o.select_get(view_layer=context.view_layer)} != selected or
            layer_cleanup._shared(context, selected)):
        raise ValueError(_STATIC)
    attr = drawing.attributes.get('position')
    if not attr or attr.domain != 'POINT' or attr.data_type != 'FLOAT_VECTOR' or not 1 <= len(attr.data) <= 1_000_000:
        raise ValueError(_LAYER)
    coords = array('f', [0]) * (3 * len(attr.data))
    attr.data.foreach_get('vector', coords)
    if not all(map(isfinite, coords)):
        raise ValueError(_LAYER)
    lo = Vector(tuple(min(coords[i::3]) for i in range(3)))
    hi = Vector(tuple(max(coords[i::3]) for i in range(3)))
    center = (obj.matrix_world.inverted() @ control.matrix_world.translation if control else (lo + hi) * 0.5)
    extent = (hi - lo).length * 0.5 + (center - (lo + hi) * 0.5).length
    if not isfinite(extent):
        raise ValueError(_LAYER)
    stamp = _stamp(context, source), blake2b(coords, digest_size=24).digest()
    return stamp, obj, control, layer.name, center, extent


def _bind(op, context, obj, control, layer, center):
    created = modifier = None
    try:
        if control is None:
            created = control = bpy.data.objects.new('Stroke Hook', None)
            control.empty_display_type = 'SPHERE'
            control.empty_display_size = op._icon_size
            control.matrix_world = Matrix.Translation(obj.matrix_world @ center)
            context.scene.collection.objects.link(control)
        world = obj.matrix_world.copy()
        target_world = control.matrix_world.copy()
        inverse = target_world.inverted() @ world
        modifier = obj.modifiers.new('Stroke Hook', 'GREASE_PENCIL_HOOK')
        modifier.object = control
        modifier.tree_node_filter = layer
        modifier.matrix_inverse = inverse
        modifier.center = center
        modifier.strength = op.strength
        modifier.falloff_type = 'SMOOTH'
        modifier.falloff_radius = op.radius
        if (modifier.object != control or modifier.tree_node_filter != layer or
                not parent_options._same(world.inverted() @ target_world @ modifier.matrix_inverse,
                                         Matrix.Identity(4))):
            raise ValueError
    except Exception:
        try:
            if modifier is not None:
                obj.modifiers.remove(modifier)
            if created is not None:
                bpy.data.objects.remove(created, do_unlink=True)
        except Exception:
            op.report({'ERROR'}, text(context, 'Incomplete rollback. Undo now.', '恢复不完整，请立即撤销。'))
            return {'FINISHED'}
        raise
    return {'FINISHED'}


class GREASE_PENCIL_OT_axismeld_ink_modifier(bpy.types.Operator):
    bl_idname = 'grease_pencil.axismeld_ink_modifier'
    bl_label = 'Create Grease Pencil Hook'
    bl_options = {'INTERNAL', 'UNDO'}

    strength: FloatProperty(default=1.0, min=0.001, max=1.0, subtype='FACTOR', options={'SKIP_SAVE'})
    radius: FloatProperty(default=1.0, min=0.0001, max=1000000, subtype='DISTANCE', options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._stamp, obj, control, layer, _, extent = _capture(context)
            self._label = obj.name + ' · ' + layer
            self._control = control.name if control else ''
            self._icon_size = max(0.01, extent * 0.15)
            self.radius = max(0.01, 1.25 * max(extent, sqrt(extent)))
            return context.window_manager.invoke_props_dialog(
                self, title=text(context, self.bl_label, '创建蜡笔钩挂修改器'), width=450,
                confirm_text=text(context, 'Bind Hook', '绑定钩挂'), translate=False)
        except _ERRORS:
            self.report({'WARNING'}, text(context, 'Unavailable drawing or control', '图画或控制物体不可用'))
            return {'CANCELLED'}

    def draw(self, context):
        ui = self.layout
        ui.label(text=self._label, translate=False)
        ui.label(text=(text(context, 'Use Empty · ', '使用空物体 · ') + self._control if self._control else
                       text(context, 'New sphere Empty at drawing center in scene root',
                            '在图画中心新建球形空物体，放入场景根集合')), translate=False)
        ui.prop(self, 'strength', text=text(context, 'Strength', '强度'), translate=False)
        ui.prop(self, 'radius', text=text(context, 'Hook Falloff Radius', '钩挂衰减半径'), translate=False)
        ui.label(text=text(context, 'Move the Empty to deform this layer across frames, including renders.',
                           '移动空物体可变形该层的各帧，渲染也会受影响。'), translate=False, icon='INFO')
        ui.label(text=text(context, 'The original strokes stay editable.', '原笔画保持可编辑。'), translate=False)

    def execute(self, context):
        try:
            stamp = getattr(self, '_stamp', None)
            if not stamp or not isfinite(self.strength) or not isfinite(self.radius):
                return {'CANCELLED'}
            source = menubar_runtime._from_token(context, stamp[0][0], True)
            if not source:
                raise ValueError
            with menubar_runtime._override(source):
                ctx = bpy.context
                current, obj, control, layer, center, _ = _capture(ctx)
                if stamp != current:
                    raise ValueError
                return _bind(self, ctx, obj, control, layer, center)
        except _ERRORS:
            self.report({'WARNING'}, text(context, 'Drawing or control changed, or binding failed.',
                                         '图画或控制物体已变化，或绑定失败。'))
            return {'CANCELLED'}


def run(context, suffix, *, cache=None):
    from bl_ui.space_axismeld_dock import _after_hotbox_release

    stamp = target(context, suffix)
    if not stamp:
        return {'CANCELLED'}

    def open_dialog(ctx, _token):
        if target(ctx, suffix) != stamp:
            return {'CANCELLED'}
        return bpy.ops.grease_pencil.axismeld_ink_modifier('INVOKE_DEFAULT')

    return _after_hotbox_release(context, open_dialog, defer=True)


classes = (GREASE_PENCIL_OT_axismeld_ink_modifier,)
