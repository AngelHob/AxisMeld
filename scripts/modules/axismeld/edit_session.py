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


def safe_indices(context):
    """Use the native RNA path check only when a participant has animation data."""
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
