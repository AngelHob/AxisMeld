# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Semantic supplement to axismeld_preset_review. Never execute the Maya source."""
import csv
import json
import runpy

# Source indices refer to the hash-locked Maya facts, not to generated preset rows.
# Each interval below has one shared semantic boundary; the report keeps the
# original command, phase, condition, source line and competing entries per row.
EMPTY = {
    (21, 22): 'Cut Slider 无镜头条展开/收缩层，切镜不会改变条高',
    (25, 28): '无 Motion Maker 编辑器；曲线框显不控制 Motion Maker',
    (29, 66): '无 Maya Time Editor 片段编辑上下文；NLA 条带、摄影表和镜头帧均不共享其片段与轨道状态',
    (78, 78): '曲线图仅提供绝对/归一化显示，无分轨堆叠',
    (83, 83): '无 Maya 逐键水平值线开关；显示游标和显示键值不是同一操作',
    (84, 87): '无曲线雕刻画笔；不可调用网格雕刻半径或强度',
    (88, 89): '没有 Retime 标记工具，不能用切镜、选前后键或挪动关键帧代替',
    (93, 93): '无 Select All 标记菜单实例可收起，A 已在按下时框显',
    (177, 179): '无 HumanIK 固定器与全身打键角色集，姿势或普通打键不等价',
    (186, 186): '缺少按几何类型重置默认显示细分的功能；现有 1/2/3 是指定级别',
    (217, 218): '没有 Maya 层级内外 Pick Walk 导航，父子及环形步进含义不同',
    (235, 235): '对象层无 IntermediateObject 同级中间形体序列',
    (239, 240): 'hasTraversalMM 条件不成立，没有对应遍历标记菜单',
    (241, 246): '没有 Blue Pencil 绘制层与专属帧；蜡笔图层不共享该时间线',
    (247, 248): '无 Artisan 笔刷操作标记菜单',
    (249, 252): '无 Artisan 双半径滑条，网格雕刻 B 只调整单半径',
    (253, 254): '无按住临时切换的 Artisan 采色模式，单次吸管不等价',
    (255, 258): '无 Artisan 屏幕滑条控制绘画值或 UV 向量',
    (259, 261): '无 Artisan 整面灌注或颜色反馈状态，不调用普通图像填充',
    (262, 263): '无顶点蒙皮权重专用剪贴板，物体间传递权重没有等效粘贴语义',
    (264, 265): '没有蒙皮绘制操作循环表，不循环任意画笔',
    (266, 267): '无 Poly Brush 专属标记菜单',
    (268, 269): '无绘制位移通道滑条，雕刻强度不等价',
    (277, 278): '无节点自定义属性专显或节点标题模式',
    (279, 279): '无逐节点布局固定，固定编辑器不会固定选中节点',
    (280, 280): '无节点色样缩放档位',
    (283, 284): '无场景节点同步选择或专属属性过滤开关',
    (285, 286): '原生 use_snap_node 控制所有节点吸附目标，无独立按住反转网格状态',
    (287, 287): '无内建全图自动布局；对齐节点和整理框不等价',
    (290, 290): '无创建节点时自动连接开关；已有 C 连接现有节点',
    (293, 299): '节点树直接表示计算关系，没有可增删的显示子图，禁止用删除实际节点替代',
    (300, 303): '没有按方向逐节点游走；上游/下游批选不等价',
    (332, 333): '切缝工具没有当前或相邻空瓦片内一键展开打包，不跨瓦片挪 UV',
    (334, 336): '无 Shape Editor 目标及分组选择上下文',
    (337, 337): '无 Pose Interpolator 分组上下文',
    (341, 343): '着色树无自定义属性专显、标题模式或逐节点固定',
    (349, 355): '着色节点没有单独增删的显示子图；不改写真实着色连接',
    (356, 359): '着色树没有按布局方向逐节点游走',
    (360, 362): '没有可恢复的材质输出独显栈，不临时重连材质',
    (363, 371): '无 XGen Interactive Groom 笔刷上下文，不能覆盖网格雕刻工具',
    (372, 372): '无 Artisan 反射参数组，不强制改场景或某个指定对称轴',
    (382, 384): '无同义 Foamy、Spray 或印章 Repeat 雕刻资产，颜色喷枪不能代替几何笔刷',
    (390, 393): '无 texSculptCacheContext 纹理雕刻双滑条；3D UV 抓取仅提供选项',
    (394, 397): '无 Unfold3D 画笔的压力与尺寸双滑条',
    (398, 399): '无对称化 UV 画笔',
    (400, 401): '无纹理缝合笔刷大小手势，3D 切缝使用边拾取容差',
    (402, 403): 'SubdivUIExists 条件不成立，细分预览不是分区编辑器',
    (404, 405): '没有流体中心逐级调整器',
    (420, 421): '无 Hypergraph 可调上游展开深度',
    (422, 422): 'steeringWheel 条件不成立；Ctrl+Shift+W 在曲线图按插入平移键处理',
    (427, 434): 'Maya 调 renderView 专用显示字段；本地 Render Result 无独立字段，不修改场景色彩管理或三维预览',
    (435, 435): '仅有名称，无独立全局颜色编辑器；弹出当前属性取色器缺少目标',
    (436, 439): '无 Maya Profiler 面板与录制/分类视图',
    (445, 445): '无持续跟随曲线选择的时间开关，单次 graph.frame_jump 不等价',
}

ROUTES = {
    (92, 92): '仅轻点适配：3D View 的 view.frame_all，未提供 Select All 专用标记菜单',
    (129, 132): 'transform_axismeld_snap.cc：网格临时目标，释放弹出；保留 X 轻点轴约束',
    (138, 141): 'transform_axismeld_snap.cc：曲线目标压栈/释放，排除数值输入及用户自定义',
    (142, 145): 'transform_axismeld_snap.cc：点目标压栈/释放，支持 Shift，排除数值输入及自定义',
    (146, 147): 'tool.select 与工具菜单：按 Q 选择，组合左键打开，原手势负责松键退出',
    (148, 149): 'tool.component_mask：组件遮罩菜单，由工具手势负责结束',
    (150, 151): 'tool.polygon_mask：多边形遮罩菜单，由工具手势负责结束',
    (156, 157): 'transform_axismeld_snap.cc：仅显式配置独立步进时反转参考方式，释放恢复',
    (158, 159): 'transform_axismeld_snap.cc：步进状态临时反转；UV 独立 hold_step 与 precision',
    (160, 165): '工具操作与左键组合菜单由同一手势处理，松键走已打开菜单的状态机',
    (169, 170): '已有对象入口及网格工具；仅按名称与本地工具对应，未推断缺失的 Maya 运行时正文',
    (183, 183): 'virtual_time.py / editor_scrub.py 结束 K 拖动，释放不补切刀',
    (185, 185): 'graph_insert.py 的 _step 结束 I 导引；只有中键确认才插入',
    (200, 200): 'hotbox.open 原生模态结束，UV 区使用自身 space 标记菜单',
    (201, 202): '仅在运行中的操作支持 CONFIRM/APPLY 或 CANCEL 时处理，不给空闲回车或 Esc 指派工具',
    (204, 204): '对象和组件轴心操作内部结束 D 会话；空选不启动标注',
    (237, 238): '对象与曲线图 anim.axismeld_key_mark_menu 交给原生 key_mark 处理松开',
    (322, 322): 'Image 的 image.view_selected，限编辑器内选中目标',
    (323, 323): 'UV view_all 为专用入口；Image 原生 image.view_all 独立保留',
    (330, 331): 'uv_editor/surface.py _edge_key，3D 切缝笔画开始前取悬停边或所选边',
    (338, 340): '仅 ShaderNodeTree：与节点图共用折叠、显示已连接、显示全部插槽',
    (344, 348): '仅 ShaderNodeTree：与节点图共用缩放及连接关系选择，未提供独立 Hypershade',
    (385, 385): 'view.focus_selected → view3d.view_selected → stroke_get_average，居中最后笔画，不重置缩放',
    (387, 389): 'wm_operators.cc radial_control 的 axismeld_hold 和 release_confirm 接收原按键释放',
    (417, 417): 'transform.axismeld_tweak_hold 的临时调整会话结束',
    (419, 419): 'transform.axismeld_hold_hull_length 的临时曲线长度锁结束',
    (424, 424): 'anim.axismeld_camera_frame_drag 按反斜杠进入，释放退出临时相机平移缩放',
}

UV = {116: 'uv', 118: 'island', 123: 'to_uv', 307: 'unmap', 310: 'layout', 311: 'unfold',
      312: 'split', 313: 'sew', 314: 'create_shell', 315: 'wire', 316: 'shade', 317: 'distortion',
      318: 'shell_border', 319: 'border', 320: 'show_image', 321: 'isolate', 323: 'view_all',
      328: 'checker_more', 329: 'checker_less'}

# Semantic reason for maintaining each modal map. The action names below are
# read directly from the data, including inverse transitions on release.
MODAL = {
    'Knife Tool Modal Map': '切刀路径、穿透与几何约束',
    'Eyedropper Modal Map': '取样及重置',
    'Eyedropper ColorRamp PointSampling Map': '渐变多点采样',
    'Transform Modal Map': '变换轴、平面、吸附、精度与目标；X/C/V/J 由临时吸附处理器先检查',
    'View3D Placement Modal': '放置时的中心、比例及吸附',
    'View3D Gesture Circle': '圈选范围、增减与半径',
    'Gesture Box': '框选范围与加减选',
    'Gesture Zoom Border': '框选缩放方向',
    'Gesture Straight Line': '直线手势定位、翻转与吸附',
    'Gesture Lasso': '套索位置',
    'Gesture Polyline': '折线选取',
    'Standard Modal Map': '当前操作应用、撤销或临时吸附',
    'Custom Normals Modal Map': '自定义法线方向与参考点',
    'Bevel Modal Map': '倒角宽度、段数、轮廓与接合',
    'Transform Axis Target Modal Map': '变换轴目标的平移临时态',
    'View3D Fly Modal': '飞行方向及速度',
    'View3D Walk Modal': '漫游运动、速度与重力',
    'View3D Rotate Modal': '视角旋转轴吸附',
    'View3D Move Modal': '视图平移',
    'View3D Zoom Modal': '视图缩放',
    'View3D Dolly Modal': '视图推进',
    'View3D VR Location Scouting Capture Review Modal': 'VR 回看与标记',
    'Paint Stroke Modal': '活动笔画',
    'Sculpt Expand Modal': '雕刻扩张的衰减、范围与反转',
    'Mesh Filter Modal Map': '网格滤镜预览',
    'Curve Pen Modal Map': '曲线画笔切线、手柄与邻点',
    'Pen Tool Modal Map': '钢笔手柄与角度',
    'Node Link Modal Map': '连线与交换',
    'Node Resize Modal Map': '节点缩放吸附',
    'Primitive Tool Modal Map': '基本体创建预览与细分调整',
    'Fill Tool Modal Map': '填充边界与延伸',
    'Interpolate Tool Modal Map': '插值比例',
    'Slip Modal': '片段滑移与精度',
    'Generic Gizmo Tweak Modal Map': '操作器精调与临时吸附',
}


def modal_rows(base, preset, chord, dump):
    originals = [m for m in base if m[1].get('modal')]
    modal = [m for m in preset if m[1].get('modal')]
    assert originals == modal and {n for n, _, _ in modal} == MODAL.keys()
    for name, meta, group in modal:
        for index, (action, event, data) in enumerate(group['items'], 1):
            if action in {'CANCEL', 'CONFIRM', 'APPLY', 'EXIT', 'SAMPLE_CONFIRM'}:
                reason = '结束当前操作或回滚预览'
            elif action.endswith(('_ON', '_OFF', '_STOP', '_ENABLE', '_DISABLE')):
                reason = '有方向的状态转换，需与进入或退出事件配套'
            elif event['value'] == 'RELEASE':
                reason = '释放当前操作捕获，不另起命令'
            else:
                reason = '仅在操作已启动时改变当前工具状态，无独立空闲命令'
            yield dict(scope=name, index=index, action=action, event=chord(event), phase=event['value'],
                       event_json=dump(event), data_json=dump(data), area=dump(meta),
                       purpose=MODAL[name], decision='保留', reason=reason)


def audit(root, maya, active, base, preset, chord, dump, save):
    with (root / 'docs/compatibility/keyboard-maya-pending-017.csv').open(encoding='utf-8-sig') as fp:
        ids = [int(row['ref'][1:]) for row in csv.DictReader(fp)]
    assert len(set(ids)) == len(ids) == 271
    shortcuts = runpy.run_path(str(root / 'scripts/modules/axismeld/workflows/uv.py'))['SHORTCUTS']
    assert ('D', 'A', 'none') in shortcuts
    notes = {}
    for entries, kind in ((EMPTY, '留空'), (ROUTES, '已有路径')):
        for (start, stop), reason in entries.items():
            for i in range(start, stop + 1):
                if i in ids:
                    assert i not in notes
                    notes[i] = kind, reason
    rows = []
    for i in ids:
        m = maya[i - 1]
        competitors = active[m['event'], m['phase']]
        matched = [r['id'] for r in competitors if m['ref'] + ':' in r['maya']]
        state, text = notes.get(i, ('', ''))
        if i in UV:
            key = m['event'].split('+')[-1]
            mods = ''.join(code for name, code in [('ctrl', 'C'), ('shift', 'S'), ('alt', 'A')]
                           if name + '+' in m['event'])
            assert [a for k, v, a in shortcuts if k == key and v == mods] == [UV[i]]
            assert m['phase'] == 'PRESS'
            owner = 'Screen Editing' if i == 118 else 'UV Editor'
            state = '另行注册' if i not in (116, 118, 123) else '补预设及核对独立注册'
            text = f'{owner} uv.axismeld_uv_shortcut(action={UV[i]})；仅 UV 编辑上下文。' + text
        if 373 <= i <= 381:
            state, text = '补预设', '雕刻模式遮罩或 Essentials 原生资产；不宣称刷头算法完全相同'
        if i in (441, 442, 443, 444, 450, 451):
            state = '补预设'
            text = ('曲线图选中通道，当前帧保形插入，W/E/R 按变换分量限制，视窗普通打键不代替'
                    if i < 450 else '曲线图选中变换键及手柄整体移动一帧，碰撞、共享或受保护时拒绝')
        if i in (330, 331):
            state = '补工具内按键'
        if state.startswith('补预设') or i in (169, 170, 237):
            assert matched, (m, competitors)
        if state == '留空':
            assert not matched, (m, matched)
        assert text and state, m
        rows.append(dict(m, decision=state, reason=text, factory_matches=' | '.join(matched),
                         same_phase=' | '.join(r['id'] + ':' + r['operator'] for r in competitors)))
    modals = list(modal_rows(base, preset, chord, dump))
    assert len(modals) == 429
    save('phase-review.csv', rows)
    save('modal-review.csv', modals)
    print('Reviewed stages:', len(rows), 'modal transitions:', len(modals))
