# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Per-command edit options. Never store a Blender context, selection or undo step."""
from math import isfinite


class Settings:
    """One independent set of scalar choices for a command and component domain."""

    def __init__(self):
        self._values = None
        self._revision = 0

    @property
    def values(self):
        return None if self._values is None else self._values.copy()

    def begin(self, dialog):
        # A second window can change the options while this dialog is open.
        dialog._edit_revision = self._revision
        if self._values is not None:
            for field, value in self._values.items():
                if not dialog.properties.is_property_set(field):
                    setattr(dialog, field, value)

    def current(self, dialog):
        return getattr(dialog, '_edit_revision', None) == self._revision

    def remember(self, **values):
        # Callers provide a fixed list of RNA properties, never user-specified paths.
        if not values or any(type(v) not in (bool, int, float, str) or
                             (type(v) is float and not isfinite(v)) for v in values.values()):
            raise ValueError('Expected finite scalar edit options')
        self._values = values
        self._revision += 1

    def reset(self):
        self._values = None
        self._revision += 1


def protection(context, *, target=None, affected=None):
    """Check participating edit owners, including non-active owners of shared geometry."""
    import bmesh
    from .custom_axis import text

    for obj in context.objects_in_mode:
        if obj.type != 'MESH' or obj.data.total_vert_sel < 2 or (target is not None and obj.data != target):
            continue
        mesh = obj.data
        if any(not item.is_editable or item.library or item.override_library for item in (obj, mesh)):
            return text(context, 'Use an editable local mesh.', '请使用可编辑的本地网格。')
        keys = mesh.shape_keys
        if keys and (not keys.is_editable or any(key.lock_shape for key in keys.key_blocks)):
            return text(context, 'A shape key is locked. Mesh unchanged.', '形态键已锁定，网格未修改。')
        locked = {group.index for group in obj.vertex_groups if group.lock_weight}
        if locked:
            bm = bmesh.from_edit_mesh(mesh)
            layer = bm.verts.layers.deform.active
            vertices = affected if affected is not None else (v for v in bm.verts if v.select)
            if layer and any(locked.intersection(v[layer].keys()) for v in vertices):
                return text(context, 'Affected vertices have locked weights.', '受影响的顶点包含已锁定的权重。')
    return ''


def safe_indices(context, *, merge=False):
    """Use the native RNA path check only when a participant has animation data."""
    # Merge checks only actual target-map members in merge_options.problem.
    if not merge and protection(context):
        return False
    for obj in context.objects_in_mode:
        if obj.type != 'MESH' or obj.data.total_vert_sel < 2:
            continue
        if any(owner and owner.animation_data for owner in (obj, obj.data, obj.data.shape_keys)):
            import bpy
            check = bpy.ops.mesh.axismeld_check_point_data
            return check('EXEC_DEFAULT', False, selected_indices_only=True) == {'FINISHED'}
    return True


def operation_property():
    from bpy.props import EnumProperty
    return EnumProperty(name='Action', items=(
        ('APPLY', 'Apply and Remember', ''),
        ('SAVE', 'Remember Only', ''),
        ('RESET', 'Reset', ''),
    ), default='APPLY', options={'SKIP_SAVE'})


def draw_actions(context, layout, dialog):
    from .custom_axis import text

    choices = layout.row(align=True)
    for value, en, zh in (('APPLY', 'Apply and Remember', '执行并记住'),
                          ('SAVE', 'Remember Only', '仅记住'), ('RESET', 'Reset', '重置')):
        choices.prop_enum(dialog, 'operation', value, text=text(context, en, zh), translate=False)
    reset = dialog.operation == 'RESET'
    if reset:
        hint = text(context, 'Restore defaults for this selection type. No mesh changes.',
                    '恢复当前选择类型的默认选项，不修改网格。')
    else:
        hint = text(context, 'Remember for this command until reset or exit.',
                    '仅此命令使用，重置或退出程序后失效。')
    layout.label(text=hint, translate=False, icon='INFO')
    return reset
