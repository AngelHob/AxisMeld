# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed options for the four live, two-object mesh Boolean commands."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty

from .custom_axis import text


_ACTIONS = {
    ('UNION', False): ('Union (A + B)', '并集（A + B）'),
    ('DIFFERENCE', False): ('Difference (A − B)', '差集（A − B）'),
    ('DIFFERENCE', True): ('Difference (B − A)', '差集（B − A）'),
    ('INTERSECT', False): ('Intersection', '交集'),
}


def _exact():
    return bool(getattr(bpy.app, 'axismeld_exact_boolean', False))


def _pair(context):
    from .modeling_mesh_ops import _boolean_targets

    undo = context.preferences.edit
    if (getattr(context.space_data, 'type', '') != 'VIEW_3D' or
            not undo.use_global_undo or not undo.undo_steps or context.screen.is_animation_playing):
        return None
    pair = _boolean_targets(context)
    if not pair or any(obj.mode != 'OBJECT' or obj.data.is_editmode or obj.instance_type != 'NONE' or
                       obj.hide_select or not obj.visible_get(view_layer=context.view_layer,
                                                             viewport=context.space_data) or
                       any(block.library or block.override_library for block in (obj, obj.data)) or
                       not all(isfinite(x) for row in obj.matrix_world for x in row) for obj in pair):
        return None
    return pair


def allowed(context):
    return _pair(context) is not None


def _snapshot(context, operation, reverse):
    from .menubar_runtime import source_token
    from .modeling_mesh_ops import _depends_on

    pair = _pair(context)
    token = source_token(context)
    if not pair or not token or (operation, reverse) not in _ACTIONS:
        return None
    target, operand = pair[::-1] if reverse else pair
    if (tuple(target.users_scene) != (context.scene,) or _depends_on(operand, target) or
            any(mod.type == 'NODES' for mod in operand.modifiers) or
            any(block.animation_data and block.animation_data.drivers
                for block in (operand, operand.data, operand.data.shape_keys) if block)):
        return None
    rows = []
    for obj in pair:
        mesh = obj.data
        rows.append((obj.name, obj.session_uid, mesh.session_uid, len(mesh.vertices), len(mesh.edges),
                     len(mesh.polygons), tuple(map(tuple, obj.matrix_world)),
                     tuple((mod.persistent_uid, mod.type, mod.name, mod.show_viewport) for mod in obj.modifiers),
                     tuple((slot.link, slot.material.session_uid if slot.material else 0)
                           for slot in obj.material_slots)))
    return (token, operation, reverse, tuple(rows)), target, operand


class OBJECT_OT_axismeld_boolean_options(bpy.types.Operator):
    bl_idname = 'object.axismeld_boolean_options'
    bl_label = 'Mesh Boolean Options'
    bl_options = {'INTERNAL', 'UNDO'}

    operation: EnumProperty(items=(('UNION', 'Union', ''), ('DIFFERENCE', 'Difference', ''),
                                   ('INTERSECT', 'Intersection', '')), options={'HIDDEN', 'SKIP_SAVE'})
    reverse: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    solver: EnumProperty(items=(('EXACT', 'Exact', ''), ('FLOAT', 'Float', '')),
                         default='EXACT', options={'SKIP_SAVE'})
    material_mode: EnumProperty(items=(('INDEX', 'Index Based', ''), ('TRANSFER', 'Transfer', '')),
                                default='INDEX', options={'SKIP_SAVE'})
    use_self: BoolProperty(options={'SKIP_SAVE'})
    use_hole_tolerant: BoolProperty(options={'SKIP_SAVE'})
    double_threshold: FloatProperty(default=1e-6, min=0.0, max=1.0, precision=6,
                                   subtype='DISTANCE', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return allowed(context)

    def invoke(self, context, _event):
        state = _snapshot(context, self.operation, self.reverse)
        if not state:
            self.report({'WARNING'}, text(context, 'Select two local meshes. Check operand dependencies, '
                                          'drivers, Geometry Nodes and shared scenes.',
                                          '请选择两个本地网格，检查操作数依赖、驱动、几何节点和跨场景共享。'))
            return {'CANCELLED'}
        self._stamp = state[0]
        self.solver = 'EXACT' if _exact() else 'FLOAT'
        return context.window_manager.invoke_props_dialog(
            self, width=470, title=text(context, *_ACTIONS[self.operation, self.reverse]),
            translate=False, confirm_text=text(context, 'Add Modifier', '添加修改器'))

    def draw(self, context):
        layout = self.layout
        _, _, reverse, rows = self._stamp
        for i, item in enumerate(rows):
            role = text(context, 'Result', '结果') if i == int(reverse) else text(context, 'Operand', '操作数')
            layout.label(text=f"{'AB'[i]}   {role}   {item[0]}", translate=False)
        layout.label(text=text(context, 'Both objects stay visible. The modifier remains editable.',
                               '两物体均保持可见，修改器可继续编辑。'), translate=False)
        if _exact():
            row = layout.row(align=True)
            row.prop_enum(self, 'solver', 'EXACT', text=text(context, 'Exact', '精确'), translate=False)
            row.prop_enum(self, 'solver', 'FLOAT', text=text(context, 'Float', '浮点'), translate=False)
        else:
            layout.label(text=text(context, 'Only the Float solver is available', '当前仅支持浮点求解器'),
                         translate=False, icon='INFO')
        if self.solver == 'EXACT':
            row = layout.row(align=True)
            row.prop_enum(self, 'material_mode', 'INDEX',
                          text=text(context, 'Match Material Slots', '按材质槽序号'), translate=False)
            row.prop_enum(self, 'material_mode', 'TRANSFER',
                          text=text(context, 'Transfer Materials', '传递材质'), translate=False)
            layout.prop(self, 'use_self', text=text(context, 'Self Intersection', '自相交'), translate=False)
            layout.prop(self, 'use_hole_tolerant', text=text(context, 'Hole Tolerant', '孔洞容错'), translate=False)
        else:
            layout.prop(self, 'double_threshold', text=text(context, 'Overlap Threshold', '重叠阈值'),
                        translate=False)
            layout.label(text=text(context, 'Avoid coplanar or overlapping faces with Float.',
                                   '浮点求解请避开共面或重叠面。'), translate=False, icon='INFO')

    def execute(self, context):
        from . import menubar_runtime

        stamp = getattr(self, '_stamp', None)
        source = menubar_runtime._from_token(context, stamp[0], True) if stamp else None
        if source:
            with menubar_runtime._override(source):
                state = _snapshot(bpy.context, self.operation, self.reverse)
                if state and state[0] == stamp:
                    return self._apply(bpy.context, *state[1:])
        self.report({'WARNING'}, text(context, 'Boolean targets changed. Confirm again.',
                                      '布尔操作目标已变化，请重新确认。'))
        return {'CANCELLED'}

    def _apply(self, context, target, operand):
        from .modeling_mesh_ops import _evaluated_mesh

        if (self.solver == 'EXACT' and not _exact()) or not isfinite(self.double_threshold):
            self.report({'WARNING'}, text(context, 'Invalid Boolean settings', '布尔设置不可用'))
            return {'CANCELLED'}
        previous = target.modifiers.active
        modifier = None
        try:
            for obj in (target, operand):
                _evaluated_mesh(context, obj)
            modifier = target.modifiers.new('AxisMeld Boolean', 'BOOLEAN')
            modifier.operation = self.operation
            modifier.object = operand
            modifier.solver = self.solver
            if self.solver == 'EXACT':
                modifier.material_mode = self.material_mode
                modifier.use_self = self.use_self
                modifier.use_hole_tolerant = self.use_hole_tolerant
            else:
                modifier.double_threshold = self.double_threshold
            _evaluated_mesh(context, target, allow_empty=self.operation != 'UNION')
            if (modifier.object != operand or modifier.operation != self.operation or
                    modifier.solver != self.solver or not modifier.show_viewport):
                raise RuntimeError('Boolean modifier settings changed')
        except Exception as error:
            if modifier is not None:
                try:
                    target.modifiers.remove(modifier)
                    if previous is not None:
                        target.modifiers.active = previous
                    context.view_layer.update()
                except Exception:
                    self.report({'ERROR'}, text(context, 'Incomplete rollback. Undo this operation.',
                                                '回滚未完成，请撤销本次操作。'))
                    return {'FINISHED'}
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {'mesh.boolean_' + key + '.options': allowed
                 for key in ('union', 'difference', 'difference_reverse', 'intersection')}
classes = (OBJECT_OT_axismeld_boolean_options,)
