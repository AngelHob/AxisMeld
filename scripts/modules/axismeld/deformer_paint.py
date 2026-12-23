# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Enter native Weight Paint for one existing, explicitly assigned deformer mask."""

import bpy
from bpy.props import BoolProperty, EnumProperty

from . import paint_reduce_weights as paint
from .cleanup_selection import _text
from .deformer_paint_entries import SPECS, TARGETS
from .transfer_attributes import _topology
from .translations import iface


_MESH = 'Select one visible, unshared local mesh without parenting, constraints or animation'
_MASK = 'Assign an unlocked vertex group and disable painting masks, mirroring and relative locks'
_KEY = 'Use an active relative shape key with its own vertex group and no modifiers'
_MOD = 'Use one enabled modifier of the requested type without shape keys'
_CONTROL = 'The modifier needs a valid control object, binding or texture'
_GEOMETRY = 'Show all mesh components and use a mesh in only one scene'
_CALLS = {spec.id: dict(spec.calls[0].kwargs) for spec in SPECS}


def _local(item):
    return item.is_editable and not item.library and not item.override_library


def _shape(obj):
    keys = obj.data.shape_keys
    key = obj.active_shape_key
    if (obj.modifiers or not keys or not _local(keys) or not keys.use_relative or keys.animation_data or
            not key or key == keys.reference_key or key.mute or obj.show_only_shape_key or
            key.relative_key != keys.reference_key or not key.vertex_group or
            any(other != key and other.vertex_group == key.vertex_group for other in keys.key_blocks)):
        raise ValueError(_KEY)
    return key, (keys.session_uid, key.as_pointer(), obj.active_shape_key_index,
                 key.relative_key.as_pointer(), key.value)


def _control(context, obj, control, kind):
    if (not control or control == obj or control.type != kind or control.mode != 'OBJECT' or
            context.view_layer.objects.get(control.name) != control or
            (kind == 'MESH' and (not control.data.polygons or control.data == obj.data)) or
            (kind == 'CURVE' and not control.data.splines)):
        raise ValueError(_CONTROL)
    return control.session_uid, control.data.session_uid if control.data else None


def _modifier(context, obj, types):
    if obj.data.shape_keys or len(obj.modifiers) != 1:
        raise ValueError(_MOD)
    return _binding(context, obj, types, obj.modifiers[0])


def _binding(context, obj, types, mod):
    kind = mod.type
    if kind not in types or not mod.show_viewport:
        raise ValueError(_MOD)
    binding = ()
    if kind == 'HOOK':
        # Hook can restrict even a valid group to a separate index array.
        if mod.subtarget or len(mod.vertex_indices) or not mod.strength:
            raise ValueError('Use an Empty Hook with nonzero strength and no fixed vertex indices')
        binding = _control(context, obj, mod.object, 'EMPTY'), mod.strength
    elif kind in {'LATTICE', 'MESH_DEFORM', 'CURVE'}:
        if (kind == 'MESH_DEFORM' and not mod.is_bound) or (kind == 'LATTICE' and not mod.strength):
            raise ValueError(_CONTROL)
        binding = _control(context, obj, mod.object, 'MESH' if kind == 'MESH_DEFORM' else kind)
    elif kind == 'SHRINKWRAP':
        if mod.auxiliary_target:
            raise ValueError('Use a single Shrinkwrap target without an auxiliary target')
        binding = _control(context, obj, mod.target, 'MESH'), mod.wrap_method
    elif kind == 'CORRECTIVE_SMOOTH':
        if not mod.factor or not mod.iterations or (mod.rest_source == 'BIND' and not mod.is_bind):
            raise ValueError(_CONTROL)
        binding = mod.rest_source, mod.is_bind, mod.use_only_smooth, mod.factor, mod.iterations
    elif kind == 'DISPLACE':
        if not mod.texture or mod.texture.type == 'NONE' or not mod.strength:
            raise ValueError(_CONTROL)
        binding = mod.texture.session_uid, mod.strength
    elif kind == 'SIMPLE_DEFORM':
        if not mod.factor:
            raise ValueError(_CONTROL)
        binding = mod.deform_method, mod.factor, mod.origin.session_uid if mod.origin else None
    elif kind == 'WAVE':
        if not mod.height:
            raise ValueError(_CONTROL)
        binding = mod.height, mod.start_position_object.session_uid if mod.start_position_object else None
    return mod, (kind, mod.persistent_uid, mod.as_pointer(), binding)


def _mesh(context):
    obj = context.active_object
    view = context.space_data
    if (context.mode != 'OBJECT' or not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or
            not view or view.type != 'VIEW_3D' or view.local_view or obj.hide_select or
            context.window_manager.is_interface_locked or context.screen.is_animation_playing or
            not context.preferences.edit.use_global_undo or not context.preferences.edit.undo_steps or
            tuple(context.selected_objects) != (obj,) or tuple(context.selected_editable_objects) != (obj,) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            obj.display_type not in {'SOLID', 'TEXTURED'} or obj.instance_type != 'NONE' or
            obj.parent or obj.constraints or obj.animation_data):
        raise ValueError(_MESH)
    mesh = obj.data
    if (not all(_local(item) for item in (context.scene, obj, mesh)) or mesh.users != 1 or
            mesh.is_editmode or mesh.animation_data or not mesh.polygons):
        raise ValueError(_MESH)
    return obj


def _checked_group(context, obj, owner, show_options):
    mesh = obj.data
    group = obj.vertex_groups.get(owner.vertex_group)
    ts = context.tool_settings
    # No armature modifier or parent: no selected pose bones or deform groups to normalize.
    if (not group or group.lock_weight or not obj.vertex_groups.active or
            mesh.use_paint_mask or mesh.use_paint_mask_vertex or mesh.use_mirror_x or
            mesh.use_mirror_y or mesh.use_mirror_z or ts.use_lock_relative or
            (ts.weight_paint and ts.weight_paint.use_group_restrict)):
        raise ValueError(_MASK)
    if show_options and not paint._panel(context, False):
        raise ValueError('Tool Settings unavailable in this view')
    return group


def _target(context, target, show_options):
    obj = _mesh(context)
    types = TARGETS[target][2]
    if target == 'tension':
        from . import paint_tension
        paint_tension.require(obj)
    owner, identity = _modifier(context, obj, types) if types else _shape(obj)
    return obj, owner, _checked_group(context, obj, owner, show_options), identity


def available(context, command):
    try:
        _target(context, **_CALLS[command])
    except ValueError as exc:
        return False, str(exc)
    except paint._ERRORS:
        return False, _MESH
    return True, ''


def _snapshot(context, target, show_options):
    obj, owner, group, identity = _target(context, target, show_options)
    if obj.users_scene != (context.scene,) or not bpy.ops.paint.weight_paint_toggle.poll():
        raise ValueError(_GEOMETRY)
    topology = _topology(obj.data)
    if topology is None:
        raise ValueError(_GEOMETRY)
    if target == 'tension':
        from . import paint_tension
        paint_tension.require(obj, topology)
    # Preserve paint._enter's desired group / previous group / settings contract.
    return (obj.name, owner.name, group.name, getattr(owner, 'invert_vertex_group', False),
            target, identity, context.scene.session_uid, context.view_layer.as_pointer(),
            context.workspace.session_uid, obj.session_uid, obj.data.session_uid, topology,
            paint._group_id(group), paint._group_id(obj.vertex_groups.active), show_options)


class OBJECT_OT_axismeld_deformer_paint(bpy.types.Operator):
    bl_idname = 'object.axismeld_deformer_paint'
    bl_label = 'Paint Deformer Weights'
    bl_options = {'INTERNAL', 'UNDO'}

    target: EnumProperty(items=[(key, label, '') for key, (_, label, _) in TARGETS.items()],
                         options={'HIDDEN', 'SKIP_SAVE'})
    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        from . import menubar_runtime
        self._source = menubar_runtime.source_token(context)
        if not self._source or not self.properties.is_property_set('target'):
            return {'CANCELLED'}
        try:
            self._target = _snapshot(context, self.target, self.show_options)
        except paint._ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _MESH))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=450, title=_text(context, self.bl_label, '绘制变形器权重'),
            confirm_text=_text(context, 'Enter Weight Paint', '进入权重绘制'), translate=False)

    def draw(self, context):
        obj, owner, group, inverted, target = self._target[:5]
        label = ('Shape Key', '形态键') if not TARGETS[target][2] else ('Modifier', '修改器')
        for en, zh, name in (('Object', '物体', obj), (*label, owner), ('Vertex Group', '顶点组', group)):
            self.layout.label(text=f"{_text(context, en, zh)} · {name}", translate=False)
        if inverted:
            self.layout.label(text=_text(context, 'The modifier inverts this group.',
                                         '修改器使用该组的反相权重。'), translate=False)
        if target == 'tension':
            self.layout.label(text=_text(context, 'Correction blend: 0 = Simple Deform, 1 = full correction',
                                         '校正混合权重，0 为简单形变，1 为完整校正'), translate=False)
        if target == 'blend_shape' and not self._target[5][-1]:
            self.layout.label(text=_text(context, 'Shape key value is zero. Painting changes the mask only.',
                                         '形态键值为零，绘制只会改变遮罩。'), translate=False)
        self.layout.label(text=_text(context, 'Brush strokes affect all uses of this group.',
                                     '笔触会影响其他使用该组的功能。'), icon='INFO', translate=False)

    def execute(self, context):
        from . import menubar_runtime
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if source:
            try:
                with menubar_runtime._override(source):
                    snapshot = _snapshot(bpy.context, self.target, self.show_options)
                    if snapshot == self._target:
                        return paint._enter(bpy.context, self, snapshot)
            except paint._ERRORS:
                pass
        self.report({'WARNING'}, _text(context, 'View, deformer or paint settings changed',
                                       '来源视图、变形器或绘制设置已改变'))
        return {'CANCELLED'}


COMMAND_POLLS = {
    key: (lambda context, command=key: available(context, command)[0]) for key in _CALLS
}
classes = (OBJECT_OT_axismeld_deformer_paint,)
