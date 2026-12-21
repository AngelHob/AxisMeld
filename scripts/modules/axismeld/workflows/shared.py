# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Shared contributions to the Maya workspace. No bpy or registration side effects."""

TOOLBOX = 'select_box select_lasso select_circle move rotate scale | transform toggle | quad focus | fit'

SHELVES = {
    100: ('Custom', '自定义', '@FILE_BROWSER @PROJECT | @TEXT_EDITOR @PREFERENCES'),
}

PRIMITIVES = {
    'fit': ('Frame Selected', '框显所选对象', 'ZOOM_SELECTED', 'view3d.view_selected'),
    'quad': ('Four View', '四视图', 'AREA_DOCK', 'screen.region_quadview'),
    'toggle': ('Search Tools in Current Mode', '查找当前模式工具', 'VIEW_ZOOM', None),
    'focus': ('Maximize Area', '最大化区域', 'FULLSCREEN_ENTER', 'screen.screen_full_area'),
    'mode': ('Object / Component', '对象 / 组件', 'EDITMODE_HLT', 'object.editmode_toggle'),
}

TOOLS = {
    'select_box': ('Select', '选择', 'RESTRICT_SELECT_OFF'),
    'select_lasso': ('Lasso Tool', '套索工具', 'SELECT_EXTEND'),
    'select_circle': ('Paint Selection Tool', '绘制选择工具', 'BRUSH_DATA'),
    'move': ('Move', '移动', 'ORIENTATION_GLOBAL'),
    'rotate': ('Rotate', '旋转', 'ORIENTATION_GIMBAL'),
    'scale': ('Scale', '缩放', 'ORIENTATION_LOCAL'),
    'transform': ('Transform', '变换', 'ORIENTATION_NORMAL'),
}

EDITORS = {
    10: ('outliner', 'Outliner', 'OUTLINER', None, 'OUTLINER'),
    80: ('text', 'Text Editor', 'TEXT_EDITOR', None, 'TEXT'),
    90: ('console', 'Python Console', 'CONSOLE', None, 'CONSOLE'),
}
