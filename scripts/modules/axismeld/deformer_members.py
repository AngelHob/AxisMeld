# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Change explicit hook indices or an existing deformation mask, once per confirmation."""
import bmesh
import bpy
from bpy.props import EnumProperty, StringProperty

_MASKS = frozenset({'SIMPLE_DEFORM', 'SMOOTH', 'LAPLACIANSMOOTH', 'DISPLACE', 'CAST',
                    'CORRECTIVE_SMOOTH', 'SHRINKWRAP', 'WARP', 'WAVE', 'LATTICE', 'CURVE',
                    'MESH_DEFORM', 'SURFACE_DEFORM'})
_LIMIT = 250000
_FAILURES = (ReferenceError, AttributeError, TypeError, RuntimeError, IndexError, KeyError, ValueError)


def _t(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _target(obj, mod):
    if not mod.show_viewport:
        return None
    if mod.type == 'HOOK':
        if mod.object and not mod.vertex_group and 0 < len(mod.vertex_indices) <= _LIMIT:
            return 'HOOK', mod.object.session_uid, mod.subtarget
    elif mod.type in _MASKS and getattr(mod, 'vertex_group', '') and not getattr(mod, 'invert_vertex_group', False):
        group = obj.vertex_groups.get(mod.vertex_group)
        if group and not group.lock_weight:
            return 'GROUP', group.index, group.name
    return None


def _available(context):
    obj = context.edit_object
    view = context.space_data
    if (context.mode != 'EDIT_MESH' or not obj or context.active_object != obj or
            obj.type != 'MESH' or tuple(context.objects_in_mode) != (obj,) or
            getattr(view, 'type', None) != 'VIEW_3D' or view.local_view or
            view.axismeld_isolate_session or context.screen.is_animation_playing or
            obj.data.users != 1 or obj.data.shape_keys or obj.animation_data or obj.data.animation_data or
            not obj.data.total_vert_sel or not bpy.ops.object.mode_set.poll() or
            any(not x.is_editable or x.library or x.override_library for x in (context.scene, obj, obj.data)) or
            any(m.type in {'ARMATURE', 'CLOTH', 'SOFT_BODY', 'DYNAMIC_PAINT', 'FLUID', 'MULTIRES'}
                for m in obj.modifiers)):
        return False
    return any(_target(obj, m) for m in obj.modifiers)


def _flags(verts):
    return bytes(2 if v.hide else int(v.select) for v in verts)


def _snapshot(context):
    if not _available(context):
        raise ValueError
    obj = context.edit_object
    bm = bmesh.from_edit_mesh(obj.data)
    if not 0 < len(bm.verts) <= _LIMIT or len(obj.users_scene) != 1:
        raise ValueError
    flags = _flags(bm.verts)
    if 1 not in flags:
        raise ValueError
    layer = bm.verts.layers.deform.active
    targets = {}
    # Bound both the stored arrays and the cost of re-reading them on acceptance.
    budget = 4 * _LIMIT
    for m in obj.modifiers:
        target = _target(obj, m)
        if not target:
            continue
        hook = target[0] == 'HOOK'
        budget -= len(m.vertex_indices) if hook else len(flags)
        if budget < 0:
            raise ValueError
        if hook:
            values = tuple(m.vertex_indices)
            if len(set(values)) != len(values) or min(values) < 0 or max(values) >= len(flags):
                continue
        else:
            group = target[1]
            values = tuple(v[layer].get(group) if layer else None for v in bm.verts
                           if v.select and not v.hide)
        targets[m.name] = (m.as_pointer(), m.persistent_uid, m.type, target, values)
    if not targets:
        raise ValueError
    source = (context.window.as_pointer(), context.area.as_pointer(), context.space_data.as_pointer(),
              context.scene.session_uid, context.view_layer.as_pointer(), obj.session_uid, obj.data.session_uid)
    return source, flags, targets


def _apply_group(obj, group, add, old):
    bm = bmesh.from_edit_mesh(obj.data)
    selected = [v for v in bm.verts if v.select and not v.hide]
    if len(selected) != len(old):
        raise ValueError
    missing = bm.verts.layers.deform.active is None
    layer = bm.verts.layers.deform.verify()
    try:
        for v, weight in zip(selected, old):
            if add and weight is None:
                v[layer][group] = 1.0
            elif not add and weight is not None:
                del v[layer][group]
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
    except _FAILURES:
        if missing:
            bm.verts.layers.deform.remove(layer)
        else:
            for v, weight in zip(selected, old):
                if weight is not None:
                    v[layer][group] = weight
                elif v[layer].get(group) is not None:
                    del v[layer][group]
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
        raise


def _apply_hook(obj, name, record, flags, add):
    token, uid, _type, target, old = record
    selected = {i for i, flag in enumerate(flags) if flag == 1}
    indices = sorted(set(old) | selected if add else set(old) - selected)
    if not indices:
        raise ValueError
    # Mesh exit remaps Hook indices from original vertices. Never use stale edit-mode indices.
    if bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='OBJECT') != {'FINISHED'}:
        raise RuntimeError
    try:
        mod = obj.modifiers.get(name)
        if (obj.mode != 'OBJECT' or not mod or mod.as_pointer() != token or mod.persistent_uid != uid or
                _target(obj, mod) != target or tuple(mod.vertex_indices) != old or
                _flags(obj.data.vertices) != flags):
            raise ValueError
        try:
            mod.vertex_indices_set(indices)
            obj.update_tag(refresh={'DATA'})
        except _FAILURES:
            mod.vertex_indices_set(old)
            obj.update_tag(refresh={'DATA'})
            raise
    except _FAILURES:
        if obj.mode == 'OBJECT':
            bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='EDIT')
        raise


def _changed_count(record, flags, add):
    target, old = record[-2:]
    if target[0] == 'HOOK':
        inside = sum(flags[i] == 1 for i in old)
        return flags.count(1) - inside if add else inside
    return old.count(None) if add else len(old) - old.count(None)


class OBJECT_OT_axismeld_deformer_members(bpy.types.Operator):
    bl_idname = 'object.axismeld_deformer_members'
    bl_label = 'Edit Deformer Members'
    bl_options = {'INTERNAL', 'UNDO'}

    modifier_name: StringProperty(options={'SKIP_SAVE'})
    action: EnumProperty(items=(('ADD', 'Add Selected', ''), ('REMOVE', 'Remove Selected', '')),
                         options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _available(context)

    def invoke(self, context, event):
        try:
            self._state = _snapshot(context)
        except _FAILURES:
            self.report({'WARNING'}, _t(context, 'Select visible vertices on one local mesh with an eligible deformer.',
                                        '请在单个本地网格上选择可见顶点，并确认存在适用的变形器。'))
            return {'CANCELLED'}
        targets = self._state[2]
        active = context.edit_object.modifiers.active
        self.modifier_name = active.name if active and active.name in targets else next(iter(targets))
        self.action = 'ADD'
        return context.window_manager.invoke_props_dialog(
            self, title=_t(context, self.bl_label, '编辑变形器成员'), width=430, translate=False)

    def draw(self, context):
        layout = self.layout
        obj = context.edit_object
        if not obj:
            return
        layout.prop_search(self, 'modifier_name', obj, 'modifiers',
                           text=_t(context, 'Deformer', '变形器'), translate=False)
        _, flags, targets = self._state
        record = targets.get(self.modifier_name)
        if not record:
            layout.label(text=_t(context, 'Choose an indexed Hook or an unlocked positive mask.',
                                 '请选择按点绑定的钩挂或未锁定的正向顶点组。'), icon='INFO', translate=False)
            return
        row = layout.row(align=True)
        row.prop_enum(self, 'action', 'ADD', text=_t(context, 'Add Selected', '添加所选'), translate=False)
        row.prop_enum(self, 'action', 'REMOVE', text=_t(context, 'Remove Selected', '移除所选'), translate=False)
        count = _changed_count(record, flags, self.action == 'ADD')
        layout.label(text=_t(context, 'Selected vertices {}   Changing {}', '选中 {} 点   本次改变 {} 点').format(
            flags.count(1), count), translate=False)
        target, old = record[-2:]
        if target[0] == 'HOOK':
            layout.label(text=_t(context, 'Applies the Hook list in Object Mode and stays there.',
                                 '确认后在物体模式写入钩挂成员，并停留在物体模式。'), translate=False)
            if self.action == 'REMOVE' and len(old) == count:
                layout.label(text=_t(context, 'Keep at least one Hook member.', '钩挂至少保留一个成员。'),
                             translate=False, icon='ERROR')
        else:
            layout.label(text=_t(context, 'Mask group   ', '遮罩顶点组   ') + target[2], translate=False)
            layout.label(text=_t(context, 'All users of this vertex group share the change.',
                                 '所有引用此顶点组的功能都会受影响。'), icon='INFO', translate=False)
            layout.label(text=(_t(context, 'New members get 1. Existing weights are kept.',
                                  '新增成员权重为 1，保留已有权重。') if self.action == 'ADD' else
                               _t(context, 'Remove the selected weights from this group.',
                                  '从此组删除所选顶点的权重。')), translate=False)

    def execute(self, context):
        try:
            snapshot = getattr(self, '_state', None)
            if not snapshot or _snapshot(context) != snapshot:
                raise ValueError
            _, flags, targets = snapshot
            record = targets[self.modifier_name]
            add = self.action == 'ADD'
            if not _changed_count(record, flags, add):
                self.report({'INFO'}, _t(context, 'No membership changes.', '成员没有变化。'))
                return {'CANCELLED'}
            target, old = record[-2:]
            if target[0] == 'HOOK':
                if not add and all(flags[i] == 1 for i in old):
                    self.report({'WARNING'}, _t(context, 'Keep at least one Hook member.', '钩挂至少保留一个成员。'))
                    return {'CANCELLED'}
                _apply_hook(context.edit_object, self.modifier_name, record, flags, add)
            else:
                _apply_group(context.edit_object, target[1], add, old)
        except _FAILURES:
            self.report({'WARNING'}, _t(context, 'Reopen Edit Deformer Members after checking the selection and modifier.',
                                        '请检查选区与修改器，再重新打开“编辑变形器成员”。'))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {'deform.edit_members': _available}
classes = (OBJECT_OT_axismeld_deformer_members,)
