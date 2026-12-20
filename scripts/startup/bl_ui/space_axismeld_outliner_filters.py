# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object type filters shared by the Maya Outliner header and context menu."""

from bpy.props import EnumProperty
from bpy.types import Menu, Operator


# These are Blender's actual buckets, including a single catch-all for curves,
# text, lattices, etc. No dependence on which data-blocks currently exist.
_TYPES = (
    ('MESH', 'Meshes', '网格', 'MESH_DATA'),
    ('ARMATURE', 'Armatures', '骨架', 'ARMATURE_DATA'),
    ('LIGHT', 'Lights', '灯光', 'LIGHT_DATA'),
    ('CAMERA', 'Cameras', '摄影机', 'CAMERA_DATA'),
    ('GREASE_PENCIL', 'Grease Pencil', '蜡笔', 'STROKE'),
    ('EMPTY', 'Empties', '空物体', 'EMPTY_DATA'),
    ('OTHERS', 'Others (Curves, Text, etc.)', '其他（曲线、文字等）', 'OBJECT_DATAMODE'),
)
_PROPS = {key: 'use_filter_object_' + key.lower() for key, *_ in _TYPES}


def _supported(context):
    from .space_outliner import _maya_outliner
    return _maya_outliner(context)


class OUTLINER_OT_axismeld_filter_types(Operator):
    bl_idname = 'outliner.axismeld_filter_types'
    bl_label = 'Filter Object Types'
    bl_options = {'INTERNAL'}

    choice: EnumProperty(
        items=(('ALL', 'All Object Types', ''), ('INVERT', 'Invert Object Types', '')) +
              tuple((key, name, '') for key, name, _, _ in _TYPES),
        options={'SKIP_SAVE'},
    )

    @classmethod
    def poll(cls, context):
        return _supported(context)

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        if properties.choice == 'INVERT':
            return _t(context, 'Invert only the object type filters in this Outliner',
                      '仅反转当前大纲的对象类型筛选')
        return _t(context, 'Show objects with this type filter, keeping text and state filters',
                  '按此类型筛选显示对象，保留文字与状态筛选')

    def execute(self, context):
        space = context.space_data
        choice = self.choice
        if choice == 'INVERT' and not space.use_filter_object:
            return {'CANCELLED'}
        for key, prop in _PROPS.items():
            current = getattr(space, prop)
            enabled = not current if choice == 'INVERT' else choice in {'ALL', key}
            if current != enabled:
                setattr(space, prop, enabled)
        if not space.use_filter_object:
            space.use_filter_object = True
        return {'FINISHED'}


class OUTLINER_MT_axismeld_only_type(Menu):
    bl_label = 'Show Only Type'

    @classmethod
    def poll(cls, context):
        return _supported(context)

    def draw(self, context):
        from .space_axismeld_layout import _t
        for key, name, chinese, icon in _TYPES:
            self.layout.operator('outliner.axismeld_filter_types', text=_t(context, name, chinese),
                                 translate=False, icon=icon).choice = key


def draw_types(layout, context):
    if not _supported(context):
        return
    from .space_axismeld_layout import _t
    space = context.space_data
    layout.prop(space, 'use_filter_object', text=_t(context, 'Objects', '对象'), translate=False)
    layout.operator('outliner.axismeld_filter_types', text=_t(context, 'All Object Types', '全部对象类型'),
                    translate=False).choice = 'ALL'
    layout.menu('OUTLINER_MT_axismeld_only_type', text=_t(context, 'Show Only Type', '仅显示此类型'),
                translate=False)
    row = layout.row()
    row.enabled = space.use_filter_object
    row.operator('outliner.axismeld_filter_types', text=_t(context, 'Invert Object Types', '反转对象类型'),
                 translate=False).choice = 'INVERT'
    layout.separator()
    for key, name, chinese, _ in _TYPES:
        row = layout.row()
        row.enabled = space.use_filter_object
        row.context_string_set('axismeld_outliner_show', '1')
        row.prop(space, _PROPS[key], text=_t(context, name, chinese), translate=False)


class OUTLINER_MT_axismeld_show(Menu):
    bl_label = 'Show'

    @classmethod
    def poll(cls, context):
        return _supported(context)

    def draw(self, context):
        from .space_outliner import _draw_tree_presets
        from .space_axismeld_layout import _t
        draw_types(self.layout, context)
        self.layout.separator()
        _draw_tree_presets(self.layout, context, ('SELECTED', 'ALL'))
        self.layout.separator()
        self.layout.prop(context.space_data, 'use_filter_complete',
                         text=_t(context, 'Exact Match', '完全匹配'), translate=False)
        self.layout.prop(context.space_data, 'use_filter_case_sensitive',
                         text=_t(context, 'Case Sensitive', '区分大小写'), translate=False)


classes = (
    OUTLINER_OT_axismeld_filter_types,
    OUTLINER_MT_axismeld_only_type,
    OUTLINER_MT_axismeld_show,
)
