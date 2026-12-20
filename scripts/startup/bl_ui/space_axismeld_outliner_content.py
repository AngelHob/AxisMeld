# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Open object content branches directly from the Maya Outliner Display menu."""

from bpy.props import EnumProperty
from bpy.types import Operator



_OBJECTS = 'use_filter_object'
_CONTENT = 'use_filter_object_content'
_DATA = 'use_filter_object_data'
_BRANCHES = {
    'SHAPES': ('Shapes (Object Data)', '形状（对象数据）', _DATA),
    'MATERIALS': ('Assigned Materials', '已分配材质', 'use_filter_object_materials'),
    'ANIMATION': ('Animation Data', '动画数据', 'use_filter_object_animation'),
}


def _parents(branch):
    # Data-linked materials live below the mesh or curve ID. Object animation
    # lives directly below the object, so it does not require the data branch.
    return (_OBJECTS, _CONTENT, _DATA) if branch == 'MATERIALS' else (_OBJECTS, _CONTENT)


def _supported(context):
    from .space_outliner import _maya_outliner
    return _maya_outliner(context)


class OUTLINER_OT_axismeld_show_content(Operator):
    bl_idname = 'outliner.axismeld_show_content'
    bl_label = 'Show Object Contents'
    bl_options = {'INTERNAL'}

    branch: EnumProperty(
        items=tuple((key, label, '') for key, (label, _, _) in _BRANCHES.items()),
        options={'SKIP_SAVE'},
    )

    @classmethod
    def poll(cls, context):
        return _supported(context)

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        if properties.branch == 'MATERIALS':
            return _t(context, 'Show assigned materials, including slots under object data',
                      '显示已分配材质，同时打开对象数据以显示数据关联的材质槽')
        return _t(context, 'Show this branch and its parents, keeping other content filters',
                  '显示此分支及其父项，保留其他内容筛选')

    def execute(self, context):
        space = context.space_data
        for prop in (*_parents(self.branch), _BRANCHES[self.branch][2]):
            if not getattr(space, prop):
                setattr(space, prop, True)
        return {'FINISHED'}


def draw(layout, context):
    from .space_axismeld_layout import _t
    if not _supported(context):
        return
    space = context.space_data
    row = layout.row()
    row.enabled = space.use_filter_object
    row.prop(space, _CONTENT, text=_t(context, 'Object Contents', '对象内容'), translate=False)

    for key, (label, chinese, prop) in _BRANCHES.items():
        text = _t(context, label, chinese)
        if all(getattr(space, parent) for parent in _parents(key)):
            layout.prop(space, prop, text=text, translate=False)
        else:
            # A stored child bit can already be true behind a closed parent.
            # Opening that branch must never toggle the stored bit off.
            layout.operator('outliner.axismeld_show_content', text=text, translate=False,
                            icon='CHECKBOX_DEHLT').branch = key


classes = (OUTLINER_OT_axismeld_show_content,)
