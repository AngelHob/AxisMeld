# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Shared sidebar and application menu labels. Importable without Blender."""

GROUPS = (
    ('selection', 'Selection Tools', '选择工具'),
    ('vertex_face', 'Vertex Face Normals', '顶点面法线'),
    ('edge', 'Edge Normals', '边法线'),
    ('face', 'Face Normals', '面法线'),
    ('hard_edge', 'Hard Edge Normals', '硬边法线'),
    ('transfer', 'Normal Transfer', '法线传递'),
    ('fixed', 'Fixed Direction', '固定方向'),
    ('display', 'Vertex Normal Display', '顶点法线显示'),
)

ACTIONS = {
    'selection': (
        ('LONG', 'Vertex Faces · Long Side', '边转顶点面 · 长侧'),
        ('SHORT', 'Vertex Faces · Short Side', '边转顶点面 · 短侧'),
        ('FACE_LOOP', 'Face Loop', '循环面'), ('FACE_RING', 'Face Ring', '环状面'),
        ('SOFT', 'Select Soft Edges', '选软边'), ('HARD', 'Select Hard Edges', '选硬边')),
    'vertex_face': (
        ('AWAY', 'Lock Away from Face', '远离顶点面锁定法线'),
        ('TOWARD', 'Lock Toward Face', '靠近顶点面锁定法线'),
        ('AVERAGE', 'Average Selected Normals', '平均所选顶点面法线'),
        ('UNLOCK', 'Unlock Normals', '解锁法线')),
    'edge': (('SMALL_FACE', 'Lock to Smaller Face', '朝较小面锁定法线'),
             ('LARGE_FACE', 'Lock to Larger Face', '朝较大面锁定法线')),
    'face': (('BEVEL', 'Smooth Bevel Faces', '平滑倒角面'),
             ('SMOOTH', 'Smooth Normals', '平滑法线'), ('FLAT', 'Flatten Normals', '拍平法线'),
             ('INFLATE', 'Inflate Face Normals', '膨胀所选面的法线')),
    'hard_edge': (('REMEMBER', '1. Store Target Corners', '1. 记住要锁定的顶点面'),
                  ('APPLY', '2. Use Source Normals', '2. 使用目标方向顶点面')),
    'fixed': tuple((prefix + axis, sign + axis, sign + axis)
                   for axis in 'XYZ' for prefix, sign in (('POS_', '+'), ('NEG_', '−'))),
    'display': (('OFF', 'Off', '关'), ('SMALL', 'Small', '小'), ('MEDIUM', 'Medium', '中'),
                ('LARGE', 'Large', '大')),
}

TRANSFER_ACTIONS = (
    ('MIRROR', 'Mirror Locked Normals', '镜像锁定的法线'),
    ('UV', 'Transfer Normals by UV', '根据 UV 传递顶点法线'),
    ('WORLD', 'Transfer Normals in World Space', '根据世界空间传递顶点法线'),
    ('CLEAR', 'Delete Transfer History', '删除传递历史'),
)



def rows():
    for group, en, zh in GROUPS:
        transfer = group == 'transfer'
        items = TRANSFER_ACTIONS if transfer else ACTIONS[group]
        kind = 'normal_transfer' if transfer else 'normal_toolkit'
        yield dict(id='application.normals.' + group, label=en, label_zh=zh, kind='menu',
                   children=[dict(id=f'application.normals.{group}.{key.lower()}', label=label,
                                  label_zh=localized, kind=kind, command=key)
                             for key, label, localized in items])
