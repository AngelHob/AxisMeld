# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Stable viewport button slots. Serialized values are differences from the compact preset."""

# Keep the bit for each slot stable across workspace exchanges.
GROUPS = (
    ('Camera', '相机', ('camera', 'projection', 'select_camera', 'sequence', 'lock_camera',
                     'camera_properties', 'views', 'pan_zoom', 'image')),
    ('Guides', '构图辅助', ('grid', 'overlays', 'gizmos', 'film', 'resolution', 'mask',
                         'chart', 'origin', 'roll_pivot', 'thirds', 'center', 'safe')),
    ('Shading', '着色', ('shading', 'bounds', 'default_material', 'wire', 'textures', 'lights', 'two_sided', 'shadows')),
    ('Effects', '显示效果', ('cavity', 'fog', 'dof')),
    ('Isolate Select', '独立显示', ('isolate',)),
    ('X-Ray', '透显', ('xray', 'components')),
    ('Color Management', '色彩管理', ('exposure', 'gamma', 'transform')),
)

BUTTONS = {
    'camera': (0, 'Camera View', '相机视图'),
    'projection': (1, 'Perspective / Orthographic', '透视／正交'),
    'select_camera': (2, 'Select Camera', '选择相机'),
    'lock_camera': (3, 'Lock Camera', '锁定相机'),
    'camera_properties': (4, 'Camera Attributes', '相机属性'),
    'views': (5, 'View Bookmarks', '视图书签'),
    'pan_zoom': (6, '2D Pan/Zoom', '二维平移和缩放'),
    'image': (7, 'Import Image Plane', '导入图像平面'),
    'grid': (8, 'Grid', '栅格'),
    'overlays': (9, 'Overlays', '叠加层'),
    'gizmos': (10, 'Show Manipulators', '显示操纵器'),
    'film': (11, 'Film Gate', '胶片门'),
    'resolution': (12, 'Resolution Gate', '分辨率门'),
    'mask': (13, 'Gate Mask', '门遮罩'),
    'thirds': (14, 'Rule of Thirds', '三分线'),
    'center': (15, 'Frame Center', '画框中心'),
    'safe': (16, 'Safe Action and Title', '动作与标题安全框'),
    'shading': (17, 'Viewport Shading Modes', '视窗着色模式'),
    'default_material': (18, 'Use Default Material', '使用默认材质'),
    'wire': (19, 'Wireframe on Shaded', '着色时显示线框'),
    'textures': (20, 'Hardware Texturing', '硬件纹理'),
    'lights': (21, 'Scene Lights', '场景灯光'),
    'shadows': (22, 'Shadows', '阴影'),
    'cavity': (23, 'Cavity', '凹凸阴影'),
    'dof': (24, 'Depth of Field', '景深'),
    'isolate': (25, 'Isolate Select', '独立显示'),
    'xray': (26, 'X-Ray', '透显'),
    'components': (27, 'X-Ray Active Components', '活动组件透显'),
    'exposure': (28, 'Exposure', '曝光'),
    'gamma': (29, 'Gamma', '伽马'),
    'transform': (30, 'View Transform', '视图变换'),
    'chart': (31, 'Field Chart (12 Fields)', '区域图（12 档）'),
    'origin': (32, 'Film Origin (Optical Axis)', '胶片原点（光轴）'),
    'roll_pivot': (33, 'Film Pivot (Viewport Center)', '胶片轴心（视区中心）'),
    'sequence': (34, 'Follow Scene Camera (Sequence Time)', '跟随场景摄影机（序列时间）'),
    'two_sided': (35, 'Two Sided Lighting', '双面照明'),
    'fog': (36, 'Hardware Fog', '硬件雾'),
    'bounds': (37, 'Bounding Box (Meshes)', '包围盒（网格）'),
}

COLLAPSED = 'axismeld_panel_collapsed'
CUSTOM = 'axismeld_panel_buttons'
# Older files already use all 31 positive bits of the first ID property.
EXTRA = 'axismeld_panel_buttons_extra'
_SPLIT = 31
_ALL = (1 << len(BUTTONS)) - 1
# Reserve the highest positive EXTRA bit for explicit opt-in. Button IDs grow from bit 0.
_CAMERA_OVERRIDE = 1 << 30
_EXTRA_SLOTS = _ALL >> _SPLIT
MASKS = {COLLAPSED: (1 << len(GROUPS)) - 1, CUSTOM: (1 << _SPLIT) - 1,
         EXTRA: _EXTRA_SLOTS | _CAMERA_OVERRIDE}
_DEFAULT_CLOSED = 1 << 3


def bit(slot):
    return 1 << BUTTONS[slot][0]


_CAMERA_GROUP = sum(map(bit, GROUPS[0][2]))
_CAMERA_VIEWS = bit('camera') | bit('projection')
_DEFAULT = sum(bit(name) for name in (
    'grid', 'overlays', 'gizmos', 'shading', 'wire', 'cavity', 'dof',
    'isolate', 'xray', 'exposure', 'gamma', 'transform'))


def has_camera_group(mask):
    return bool(mask & _CAMERA_GROUP)


def _value(values, key):
    value = values.get(key, 0)
    return value if type(value) is int and (value & ~MASKS[key]) == 0 else 0


def capture(workspace):
    return {key: value for key in MASKS if (value := _value(workspace, key))}


def restore(workspace, settings):
    for key in MASKS:
        value = _value(settings, key)
        if value:
            workspace[key] = value
        elif key in workspace:
            del workspace[key]


def state(workspace):
    extra = _value(workspace, EXTRA)
    changes = _value(workspace, CUSTOM) | ((extra & _EXTRA_SLOTS) << _SPLIT)
    # Former XOR bits meant "hide". Do not reinterpret them as an explicit opt-in.
    if not (extra & _CAMERA_OVERRIDE):
        changes &= ~_CAMERA_VIEWS
    return _DEFAULT_CLOSED ^ _value(workspace, COLLAPSED), _DEFAULT ^ changes


def change(workspace, action, index, slot=''):
    if not 0 <= index < len(GROUPS):
        return False
    fold, visible = state(workspace)
    items = GROUPS[index][2]
    group = sum(map(bit, items))
    if action == 'FOLD':
        if not visible & group:
            visible |= _DEFAULT & group
            fold &= ~(1 << index)
        else:
            fold ^= 1 << index
    elif action == 'SLOT' and slot in items:
        visible ^= bit(slot)
        if visible & group:
            fold &= ~(1 << index)
        else:
            fold |= 1 << index
    elif action == 'GROUP':
        visible |= group
        fold &= ~(1 << index)
    elif action == 'RESET_GROUP':
        visible = (visible & ~group) | (_DEFAULT & group)
        fold &= ~(1 << index)
    elif action == 'ALL':
        fold, visible = 0, _ALL
    elif action == 'RESET':
        fold, visible = _DEFAULT_CLOSED, _DEFAULT
    else:
        return False
    changes = visible ^ _DEFAULT
    extra = changes >> _SPLIT
    if visible & _CAMERA_VIEWS:
        extra |= _CAMERA_OVERRIDE
    restore(workspace, {COLLAPSED: fold ^ _DEFAULT_CLOSED,
                        CUSTOM: changes & MASKS[CUSTOM], EXTRA: extra})
    return True
