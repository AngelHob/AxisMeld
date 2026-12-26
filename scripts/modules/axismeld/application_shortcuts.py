# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bound editor commands that the native operator directory cannot infer from an idname."""
from dataclasses import dataclass

from .editor_keys import NODE_OPS
from .maya_shortcuts import _additional_keys


@dataclass(frozen=True)
class Entry:
    topic: str
    operator: str
    properties: tuple
    label: str
    zh: str


_GRAPH = {
    'INSERT': ('Insert Key', '插入关键帧'),
    'TRANSLATE': ('Insert Key on Translate', '插入位移关键帧'),
    'ROTATE': ('Insert Key on Rotate', '插入旋转关键帧'),
    'SCALE': ('Insert Key on Scale', '插入缩放关键帧'),
    'FORWARD': ('Nudge Keys Forward', '关键帧向后移一帧'),
    'BACKWARD': ('Nudge Keys Backward', '关键帧向前移一帧'),
}
_UV = {
    'context.components.uv.uv': ('UV', 'UV'),
    'context.components.uv.shell': ('UV Shell', 'UV 壳'),
    'context.convert.uv.uv': ('To UVs', '转换为 UV'),
}
_SCULPT = {
    'U': ('Clear Mask', '清除遮罩'), 'I': ('Invert Mask', '反转遮罩'),
    'ZERO': ('Mask', '遮罩'), 'ONE': ('Draw', '绘制'), 'TWO': ('Smooth', '平滑'),
    'THREE': ('Relax Slide', '松弛滑动'), 'FOUR': ('Grab', '抓取'),
    'FIVE': ('Pinch/Magnify', '夹捏/放大'), 'SIX': ('Flatten/Contrast', '压平/增强对比'),
}
_NODE = {
    'COLLAPSE': ('Hide Attributes', '隐藏属性'), 'CONNECTED': ('Show Connected Attributes', '显示已连接属性'),
    'ALL': ('Show All Attributes', '显示全部属性'), 'UPSTREAM': ('Select Upstream', '选择上游'),
    'DOWNSTREAM': ('Select Downstream', '选择下游'), 'BOTH': ('Select Connected', '选择相连节点'),
    'ZOOM_IN': ('Zoom In', '放大'), 'ZOOM_OUT': ('Zoom Out', '缩小'), 'LINK': ('Connect Selected', '连接所选节点'),
}


def _entries():
    for scope, topic, prop, labels in (('Graph Editor', 'graph', 'action', _GRAPH),
                                       ('Mesh', 'viewport', 'row', _UV),
                                       ('Sculpt', 'sculpt', None, _SCULPT)):
        for op, event, data in _additional_keys(scope):
            args = tuple(data['properties'])
            key = dict(args)[prop] if prop else event['type']
            yield topic + '.' + key, Entry(topic, op, args, *labels[key])
    for topic in ('nodes', 'shader', 'compositor'):
        for action, labels in _NODE.items():
            yield topic + '.' + action, Entry(topic, NODE_OPS[action], (), *labels)


ENTRIES = dict(_entries())
_REUSE = {
    'InsertKey': 'graph.INSERT', 'InsertKeyTranslate': 'graph.TRANSLATE',
    'InsertKeyRotate': 'graph.ROTATE', 'InsertKeyScale': 'graph.SCALE',
    'SelectUVMask': 'viewport.context.components.uv.uv',
    'SelectMeshUVShell': 'viewport.context.components.uv.shell',
    'ConvertSelectionToUVs': 'viewport.context.convert.uv.uv',
}


# These operations require the original hit or viewport on release. Group the
# directions rather than exposing disabled copies of twenty commands.
PANE_GUIDE = (
    ('hotbox.open', 'Current Pane → View', '当前视窗 → 视图', (
        (('view.camera_attribute_editor',), 'Camera Attribute Editor', '摄像机属性编辑器'),
        (('view.import_image', 'view.import_movie', 'view.image_plane_attributes'),
         'Image Plane → Import Image, Import Movie, Attributes', '图像平面 → 导入图像、导入影片、属性'),
        (('view.tumble', 'view.track', 'view.zoom_box', 'view.fly'),
         'Camera Tools → Tumble, Track, Zoom, Fly', '摄像机工具 → 旋转、平移、缩放、飞行'),
        (('view.roll', 'view.azimuth_elevation', 'view.yaw_pitch'),
         'Camera Tools → Roll, Azimuth Elevation, Yaw-Pitch', '摄像机工具 → 滚转、方位角与仰角、偏航与俯仰'),
    )),
    ('hotbox.open', 'Current Pane → Panels', '当前视窗 → 面板', (
        (('panel.tear_off', 'panel.tear_off_copy'), 'Tear Off, Tear Off Copy', '分离、分离副本'),
        (('panel.two_panes_side_by_side', 'panel.two_panes_stacked'),
         'Layouts → Two Panes Side by Side or Stacked', '布局 → 双视窗左右或上下排列'),
        (('panel.three_panes_split_top', 'panel.three_panes_split_bottom',
          'panel.three_panes_split_left', 'panel.three_panes_split_right'),
         'Layouts → Three Panes, Split Top, Bottom, Left or Right', '布局 → 三视窗，上、下、左或右分割'),
    )),
    ('context.component_hotbox', 'Over an Object', '指向物体', (
        (('context.select_target',), 'Object Context → Select', '物体上下文菜单 → 选择'),
    )),
)


def attach(roots):
    from .application_menu import TOPICS
    from .context_face_mapping import AXES
    gestures = next(item for item in roots['common.edit']['children'] if item['id'] == 'application.gestures')
    gestures['children'].append(dict(
        id='application.pane_guide', kind='menu', label='Where to Use Viewport Gestures',
        label_zh='视窗手势操作位置', children=[dict(
            id='application.pane_guide.paths', kind='pane_guide', label='Viewport Gesture Paths')]))
    axes = [dict(id='application.uv.' + key, kind='application_axis', command=key,
                 label='Planar Map ' + key[-1].upper(), label_zh='平面投影 ' + key[-1].upper())
            for key in sorted(AXES)]
    roots['modeling.uv']['children'].append(dict(
        kind='menu', id='application.uv.axes', label='Planar by Axis', label_zh='按轴平面投影', children=axes))
    seen = set()

    def row(key, node=None):
        entry = ENTRIES[key]
        result = dict(node or {'id': 'application.shortcut.' + key})
        result.update(kind='application_shortcut', command=key, label=entry.label, label_zh=entry.zh, reason='')
        seen.add(key)
        return result

    def project(node):
        key = _REUSE.get(node.get('maya_command'))
        if key and node['kind'] == 'disabled':
            return row(key, node)
        if node.get('children'):
            return dict(node, children=[project(child) for child in node['children']])
        return node

    for name in ('common.select', 'menubar.animation.key'):
        roots[name] = project(roots[name])
    assert seen == set(_REUSE.values())
    for action in ('FORWARD', 'BACKWARD'):
        roots['menubar.animation.key']['children'].append(row('graph.' + action))
    for topic in ('sculpt', 'nodes', 'shader', 'compositor'):
        label, zh = (('Brushes and Masks', '笔刷与遮罩') if topic == 'sculpt'
                     else ('Node Commands', '节点操作'))
        children = [row(k) for k, entry in ENTRIES.items() if entry.topic == topic]
        roots[TOPICS[topic].owner]['children'].append(dict(
            kind='menu', id='application.bound.' + topic, label=label, label_zh=zh, children=children))
    assert seen == ENTRIES.keys()
