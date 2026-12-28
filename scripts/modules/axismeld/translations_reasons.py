# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Simplified Chinese menu explanations and native hotbox context diagnostics.

Full source strings are keys, including plan IDs and native confirmation suffixes.
Translations preserve selection, topology, data, cancellation and Undo boundaries.
"""

ZH_HANS = {
    'Activate the registered Blender tool; subsequent viewport strokes perform edits.':
        '启用已注册的 Blender 工具，随后在视区拖动进行编辑。',
    'Copy current-frame Grease Pencil polylines to a 3D Poly curve. Keep the source. '
    'No materials, animation or Maya brush conversion. The copy is excluded from renders.':
        '将当前帧的蜡笔折线复制为三维多段线曲线。保留原件，不转换材质、动画或 Maya 笔刷。副本不参与渲染。',
    'Copy current-frame Grease Pencil polylines to a constant-radius tube mesh. Keep the source. '
    'No materials, animation or Maya brush conversion. The copy is excluded from renders.':
        '将当前帧的蜡笔折线复制为等半径管状网格。保留原件，不转换材质、动画或 Maya 笔刷。副本不参与渲染。',
    'Copy one visible open polyline on the active layer at the current frame to an editable constant-radius NURBS tube. '
    'No brush conversion or history. Keep the source and exclude the copy from renders.':
        '将活动层当前帧的一条可见开放折线复制为可编辑的等半径 NURBS 管面。'
        '保留原件，不转换笔刷或建立构建历史。副本不参与渲染。',
    'Join two copied open splines at selected endpoints with a local offset.':
        '按局部偏移量，在选定端点连接两条开放样条线的副本。',
    'Join two copied patches along selected outer U columns with a local offset.':
        '按局部偏移量，沿选定的 U 向边界列连接两个曲面片的副本。',
    'Maya dynamic menu adapter not implemented': '尚未适配此 Maya 动态菜单。',
    'Object Mode: paint the assigned vertex group. Zero hides the deformation. Show Tool Settings.':
        '在物体模式下绘制指定顶点组的权重。权重为零时不变形。打开工具设置。',
    'Sculpt Mode: activate Smooth for the isolated active shape key. Show Tool Settings.':
        '在雕刻模式下为单独显示的活动形态键启用平滑笔刷，并打开工具设置。',
    'Set local fit tolerance and U resolution of a new cubic NURBS curve. Keep the source.':
        '设置新建三次 NURBS 曲线的局部拟合容差和 U 向分辨率，保留原曲线。',
    'Set the radius and U resolution of a new Bézier arc. Keep both segments.':
        '设置新建贝塞尔弧的半径和 U 向分辨率，保留两条原线段。',
    'Transient parameters on one open static NURBS object. Preview points and distances while editing. '
    'Create independent results in Object Mode.':
        '在单个静态开放 NURBS 物体上临时选取参数。编辑时预览点和距离，在物体模式下创建独立结果。',
    'Select direct parents or children of the active and selected objects, respecting selectable objects in this 3D View.': '选取活动物体及所选物体的直接父级或子级，仅限当前三维视区中可选的物体。',
    'Blender has no separate per-point skin jiggle cache. Clearing the bake would affect other frames.': 'Blender 没有独立的逐点蒙皮抖动缓存。清除整份烘焙会影响其他帧。',
    'Blender has no separate muscle jiggle cache. The full simulation cache is preserved.': 'Blender 没有可单独删除的肌肉抖动缓存，整份模拟缓存将保留。',
    'Surface Deform cannot repair individual bind points without rebinding the entire mesh.': '表面形变无法单独修复无效绑定点，重新绑定会影响整个网格。',
    'Blender Surface Deform has no muscle smoothing or relaxation data to reinitialize.': 'Blender 表面形变没有可重新初始化的肌肉平滑和松弛数据。',
    'MotionMaker needs the Maya plug-in and its local motion model. Blender does not include them.': 'MotionMaker 依赖 Maya 专用插件和本地运动模型，Blender 未提供。',
    'Select loaded brush data-blocks in a dedicated Outliner without changing the active brush': '在独立大纲内选中已加载的笔刷数据块，保留当前笔刷和场景选区。',
    'Load at least one brush into the current file first': '请先在当前文件中载入至少一支笔刷。',
    'Enable the VR Scene Inspection add-on to use VR guides': '请先启用 VR 场景检查扩展。',
    'Enable the VR Scene Inspection add-on to group guides with annotations': '请先启用 VR 场景检查扩展。批注仍可单独开关。',
    'Toggle VR Scene Inspection guides and 3D annotations in this viewport.': '一起切换本视区的 VR 场景检查辅助图形与三维批注。',
    'Toggle VR viewer, controller, landmark and capture guides in this viewport.': '切换本视区的 VR 观察位置、控制器、地标与捕获辅助图形。',
    'Include static Custom Pose VR landmarks as foreground lines.': '拍屏时将自定义姿态的静态 VR 地标画在画面前方。',
    'Include static VR landmarks and allow 3D annotations in this Playblast.': '拍屏时加入静态 VR 地标并允许三维批注。',
    'Show Custom Pose VR landmarks, gizmos and overlays in Object Mode, Solid or Wireframe': '请在物体模式的实体或线框视图显示自定义姿态 VR 地标、操纵器和叠加层。',
    'Show VR landmarks, overlays and gizmos in the source 3D Viewport': '请在来源视区显示 VR 地标、叠加层和操纵器。',
    'Add a Custom Pose VR landmark without an object reference': '请添加不引用物体的自定义姿态 VR 地标。',
    'Animated VR landmarks cannot be captured as static lines': '无法将动画 VR 地标作为静态线条拍屏。',
    'At most 64 static VR landmarks can be captured': '一次最多可拍摄 64 个静态 VR 地标。',
    'Invalid VR landmark geometry or unavailable source view': 'VR 地标几何无效或来源视区不可用。',
    'Invalid playblast overlay lines or missing type override': '拍屏叠加线无效或尚未启用类型覆盖。',
    'Playblast lines require visible Object Mode overlays': '请在物体模式下启用叠加层再拍摄辅助线。',
    'Copy four current Bullet settings from another local scene to a new single-shell distribution scene': '从另一份本地场景复制四项当前 Bullet 参数，在新场景建立单壳分布刚体',
    'Create a rigid body world in another local scene first': '请先在另一个本地场景中创建刚体世界',
    'Review viewport switches on selectable meshes including unselected ones. Render switches stay unchanged': '逐项设置可拾取网格的视窗求值，包含未选物体。渲染开关不变',
    'No visible selectable cloth or SPH emitter mesh in this viewport': '本视区没有可见且可拾取的布料或 SPH 发射网格',
    'More than 32 visible solvers. Use the selected modifier commands instead': '可见求值项超过 32 个，请使用按选中网格设置的命令',
    'Attach a tapered mesh to two existing Empty origins with Copy Location and Stretch To': '通过复制位置和拉伸到约束，把收尖网格附着在两个已有的空物体原点之间',
    'Select two visible local non-image empties in Object Mode': '请在物体模式选择两个可见的本地非图像空物体',
    'Separate the empty origins by 0.001 to 1000 Blender units': '空物体原点间距须在 0.001 至 1000 个 Blender 单位之间',
    'The attachment points or frame changed. Reopen the command.': '附着点或帧已改变，请重新打开命令。',
    'Could not attach the muscle belly': '未能附着肌腹',
    'Make the skin with a missing target active and select a replacement driver. Bind a new base mesh copy and keep the original unchanged': '激活目标已丢失的蒙皮，另选替代驱动面。用底网生成新绑定副本并保留原件',
    'Make a skin copy with a missing target active and select one replacement surface driver': '激活缺失目标的蒙皮副本，并另选一个替代驱动面',
    'Use an independent unmasked skin copy and an editable local driver': '请选择独立无蒙版的蒙皮副本和可编辑的本地驱动面',
    'The broken binding, selection or replacement driver changed. Reopen the command.': '缺失绑定、选择或替代驱动面已变，请重新打开命令。',
    'Select only an unbound stretch copy at rest. Archive all five objects in a retained collection and unlink them from the scene': '仅选择处于初始状态的未绑定拉伸副本，将五个物体存入保留集合再解除场景链接',
    'Select only the mesh of an intact two-end stretch proxy at its original control positions': '只选完整双端拉伸代理的网格，并保持控制器在初始位置',
    'Bound, modified, duplicated, shared or externally referenced proxy groups are protected': '已绑定、已修改、重复、共享或被外部引用的代理组受保护',
    'The view, selection, proxy or its users changed. Reopen the command.': '视图、选择、代理或其引用已变，请重新打开命令。',
    'Record the current gap to the nearest driver face at each vertex. Keep the source binding. No collision prevention': '逐点记录到最近驱动面的间距并保留源绑定。穿过曲面时偏移可能反向，不能防穿透',
    'Use a bound skin with uniform scale and no additional managed data': '需要均匀缩放且不含其他受管数据的已绑定蒙皮',
    'The surface needs measurable gaps to the skin at the current pose': '当前姿态下驱动面到蒙皮需有可测间距',
    'Create a linked preview of a matching Armature mesh plus one local Surface Deform offset': '在独立联动副本上将一份局部表面变形偏移叠加到同底网的骨架结果',
    'Use both live inputs on the selected relative surface copy': '在所选相对变形副本上同时使用两路实时输入',
    'Use only the local surface positions on the selected copy. Keep the armature link': '在所选副本上只使用表面局部点位置，保留骨架连接',
    'Select a bound surface skin and a mesh with one Armature modifier and the same local base mesh': '选择已绑定的表面蒙皮，以及具有相同底网且仅有一个骨架修改器的网格',
    'Select one intact relative skin copy with the opposite setting': '选择一个处于相反设置的完整相对蒙皮副本',
    'The source objects, matching mesh data or modifier settings changed': '来源物体、匹配网格数据或修改器设置已改变',
    'Use visible independent local meshes and keep their vertex and face order unchanged': '需要可见且独立的本地网格，请保持点面顺序不变',
    'Keep all weights and switch a separate linear skin copy to dual quaternion deformation': '保留所有权重，仅将新建线性蒙皮副本改为双四元数变形',
    'Normalize rest bone envelope weights on a separate copy and keep uncovered vertices unchanged': '在独立副本按静置骨骼包络归一化赋权，未覆盖点保持原权重',
    'Select one local mesh bound only by vertex groups to a visible armature': '选择一个仅以顶点组绑定到可见骨架的本地网格',
    'Use linear armature skinning with weighted deform bone groups': '请选择有变形骨权重的线性骨架蒙皮',
    'Use unlocked deform groups and rest bones without envelope multiplication': '需要解锁变形组且静置骨骼未启用包络相乘',
    'Too many bone evaluations or weight edits for this operation': '骨骼求值或权重编辑数量过多',
    'No vertices covered or no change to the deform weights': '没有顶点被覆盖，或变形权重没有变化',
    'The mesh, weights or armature changed. Reopen this command.': '网格、权重或骨架已发生变化，请重新打开命令。',
    'Choose two or more existing mesh colliders. Only the new cloth copy responds': '选择至少两个原有网格碰撞体。只有新布料副本响应碰撞',
    'Choose one vertex group. Triangles with three positive weights are excluded from self-collision': '选择一个顶点组。三个顶点权重都为正的三角面将排除在自碰撞之外',
    'Use a visible static local mesh with faces and no modifiers as the active object': '请激活有面、无修改器、可见且静态的本地网格',
    'Also select two to 32 independent meshes with only an enabled Collision modifier': '同时选择 2 至 32 个仅有已启用碰撞修改器的独立网格',
    'Select one mesh with up to 32 vertex groups. One group must exclude some but not all triangles': '选择顶点组不超过 32 个的网格，至少一组能排除部分三角面',
    'Stop playback and return to the first scene frame with a non-empty simulation range': '请停止播放，设置有效模拟范围并返回场景起始帧',
    'Shared, hidden, instanced or degenerate inputs and protected simulations are unavailable': '不支持共享、隐藏、实例化、退化输入或受保护的模拟',
    'The selection, geometry, groups or simulation changed. Reopen the command.': '选择、几何、组或模拟状态已变，请重新打开命令。',
    'Could not create the cloth copy and its collision settings': '无法建立布料副本及碰撞设置',
    'Build a segmented spindle at the cursor and add an independent stretch lattice with two controls': '在游标处生成分段梭形肌腹，添加带两个端点控制器的独立拉伸晶格',
    'Copy one or two matching local shapes onto a new muscle copy and drive them by endpoint distance': '将一至两个同拓扑的局部形状复制到新肌腹副本，以端点距离驱动修形',
    'Select one or two static shape meshes and an active two-end stretch copy': '选择一至两个静态形状网格并激活一个双端拉伸副本',
    'Use matching indexed topology, visible components and different local coordinates': '须保持拓扑及点序一致、组件可见，局部坐标须有差异',
    'Could not create the muscle copy': '无法建立肌肉副本',
    'Save the current driver as a separate wire mesh. With its skin selected also bind a new skin at its current shape': '保留驱动面当前形状的独立线框网格。若同时选择关联蒙皮，则按当前外形绑定新副本',
    'Bind a new skin copy at its current deformed shape. Keep both the original skin and its binding': '按当前变形后的外形重新绑定新蒙皮，保留原蒙皮与旧绑定',
    'Create a fresh Surface Deform bind on a copy of the underlying skin mesh. The new skin starts undeformed': '使用原底网创建新表面变形绑定。新蒙皮从未变形的外形开始',
    'Mark the farthest current skin vertex distance from the driver center with a static Empty': '以球形空物体标记当前帧驱动面中心到最远蒙皮点的距离',
    'Select one bound skin copy and optionally its own visible surface driver': '选择一个已绑定蒙皮副本，可同时选中其可见驱动面',
    'Select one visible managed surface driver or its bound skin copy': '选择一个受管的可见驱动面或其已绑定蒙皮副本',
    'Use an intact, fully bound local skin with no group mask or tracked mesh selections': '需要完整绑定的本地蒙皮，不含组遮罩或追踪的网格选择集',
    'Use at most two million vertices and eight million corners per mesh': '每个网格最多 200 万个顶点和 800 万个面角',
    'Enable Empty visibility and selection and use a nonzero coverage radius': '请启用空物体显示和选择，且覆盖半径须大于零',
    'Create non-rendering copies of 2–128 selected capsule proxies at the current frame. Adjust Radius Scale on the new Empty to control their local radii together': '按当前帧为 2 至 128 个胶囊创建禁渲染副本，在新空物体上调节 Radius Scale 统一缩放半径',
    'Select two to 128 capsule proxies and enable Empty display and selection': '选择 2 至 128 个胶囊代理，并允许显示和选择空物体',
    'The selected capsules have no usable shared radius scale range': '所选胶囊没有可共用的半径缩放范围',
    'Use capsule transforms without shear and within the supported coordinate range': '请使用坐标在支持范围内且无切变的胶囊',
    'Could not create the capsule copies and radius control': '无法创建胶囊副本与半径主控',
    'The capsule selection or view changed. Reopen the command.': '胶囊选择或视图已改变，请重新打开命令。',
    'Keep original attachments. Copies follow object transforms only. Rebuild after editing the base mesh': '保留原挂点，副本仅跟随物体变换。编辑基础网格后需重建',
    'Select 1–64 unoffset three-vertex Empties on one visible mesh with only Subdivision Surface': '在仅有细分曲面修改器的可见网格上选择 1 至 64 个未偏移的三顶点挂点空物体',
    'Create a separate bump material from live displacement height and an optional loaded image': '使用实时位移高度和可选的已加载图像，为独立副本建立凹凸材质',
    'Use EEVEE or Cycles with a connected displacement copy': '使用 EEVEE 或 Cycles 并选中已连接的位移副本',
    'Use a loaded local still image with a render UV map': '需要已载入的本地静态图像和用于渲染的 UV 贴图',
    'Review enabled visible spring constraints between two selected rigid bodies. Remove checked components including limits, keep objects, and resimulate the world': '逐项确认两刚体之间可见且启用的弹簧约束。移除勾选的组件及其限位，保留物体，需重新模拟整个刚体世界',
    'Select exactly two visible selectable bodies in the current rigid body world': '在当前刚体世界中选择两个可见且可拾取的刚体',
    'No visible selectable enabled spring constraints connect the selected bodies': '所选两刚体之间没有可见、可拾取且启用的弹簧约束',
    'Stop scrubbing or rendering before unlinking armatures': '解除骨架链接前请停止拖帧或渲染',
    'Review visible independent static armatures including unselected ones. Unlink entire rigs from this scene and keep all bones with a fake user': '确认本层可见的独立静态骨架，包含未选项。解除整架与本场景的链接，使用伪用户保留全部骨骼',
    'Create a linked mesh copy. Match connected islands to distribution positions one to one, not to letters': '建立联动网格副本，按连通岛逐一对应分布位置。离散笔画分别占用位置',
    'Select one distribution and an active local text or filled curve in Object Mode': '请在物体模式选择一个分布物体并激活本地文字或填充曲线',
    'Use text or a curve with evaluated mesh faces and no modifiers': '需要没有修改器且求值后有网格面的文字或曲线',
    'Simplify the evaluated text or curve mesh': '请简化求值后的文字或曲线网格',
    'Paint weights on a separate mesh to control sphere sizes. Fixed preset only. No script execution': '在独立网格绘制权重控制球体大小。仅提供固定预设，不执行脚本',
    'Set radius and subdivisions for a new preview or resume an existing canvas with brush settings': '设置新预览的半径与细分，或打开笔刷设置继续绘制已有画布',
    'Select one static local mesh with faces or a sphere paint canvas in Object Mode': '请在物体模式选择一个有面的本地静态网格或球体绘制画布',
    'Use a fully visible mesh with up to 8192 vertices and 65536 face corners': '需全部可见的网格，最多 8192 个顶点和 65536 个面角',
    'Disable Multi-Paint, Lock Relative and Restrict to Group before painting spheres': '绘制前关闭多重绘制、相对锁定和限制到组',
    'Select the original paint canvas with its unlocked Sphere Size group and visible preview': '请选择原绘制画布，确保 Sphere Size 顶点组未锁定且预览可见',
    'The source, view or paint setup changed. Reopen the command.': '来源、视图或绘制设置已改变，请重新打开命令。',
    'Freeze linked mesh snapshots at their current pose or resume following their Action': '将联动网格快照固定在当前姿态，或恢复跟随其动作',
    'Select one local mesh with a direct Euler transform action': '选择一个有直接欧拉变换动作的本地网格',
    'Select unchanged local mesh snapshots with matching evaluation states': '选择求值状态相同且结构未改变的本地网格快照',
    'Use only direct location, Euler rotation or scale keys, with default unkeyed axes': '仅支持位置、欧拉旋转或缩放的直接关键帧，未打键轴须为默认值',
    'Use 2 to 32 samples, up to 2 million vertices and 4 million corners in total': '取 2 至 32 个样本，总量不超过 200 万个顶点及 400 万个面角',
    'Snapshot source or selection changed. Reopen the command.': '快照来源或选择已改变，请重新打开命令。',
    'The native Action constraint could not reproduce the sampled transform': '原生动作约束无法复现采样变换',
    'Create wire copies at sampled frames. Each copy adds a user of the original Action and follows key edits': '按采样帧创建线框副本。每份副本会引用原动作并跟随关键帧编辑',
    'Choose the start, end and frame step for 2 to 32 mesh snapshots before creating them': '选择起止帧与步长后创建 2 至 32 份网格快照',
    'Refresh selected mesh snapshots from their linked Action and keep evaluation paused': '按所引用的动作更新所选网格快照，保留暂停状态',
    'Select an active single-layer Grease Pencil and a closed mesh, or just the connected drawing': '选择一个闭合网格并激活单层蜡笔，或仅选已连接的蜡笔',
    'Use an unmodified drawing or its original interior grid modifier': '蜡笔须无修改器或仅有原内部点阵修改器',
    'Use visible unlocked local strokes on a single layer and frame': '请使用单层单帧、可见且未锁定的本地笔画',
    'Choose a closed outward-facing static mesh with no modifiers': '选择没有修改器、法线朝外的闭合静态网格',
    'Select only the connected drawing to disconnect first': '请先仅选择已连接的蜡笔并断开',
    'OpenVDB is required for interior grid attraction': '内部点阵吸引需要 OpenVDB 支持',
    'Select a closed mesh and active single-layer drawing to attract stroke points to the interior grid. Select only the connected drawing to disconnect. Viewport only': '选择闭合网格并激活单层蜡笔，让笔画吸向内部点阵。仅选已连接的蜡笔可断开，只影响视窗',
    'Use a single local SPH fluid emitter without targets or instances': '每个本地物体只能有一个无目标、无实例的 SPH 流体发射器',
    'Link two Empties or a connected pair of bones to measure endpoint distance': '用两个空物体或一对首尾连接的骨骼测量端点距离',
    'Offset points near the midpoint as the two ends approach. This does not perform collision detection': '端点靠近时沿法线偏移中点附近的顶点，不进行碰撞检测',
    'Disconnect one guide from the selected correction copy and preserve the other slots': '从所选修形副本断开一条引导线，保留其他槽',
    'Clear the proximity slots on this correction copy and keep the guides': '清空此修形副本的接近修形槽，保留全部引导线',
    'Use intact local proximity guides and independent correction copies': '使用完整的本地接近引导线和独立修形副本',
    'The pose, mesh, guide or slot assignment changed. Reopen the command.': '姿态、网格、引导线或槽分配已改变，请重新打开命令。',
    'Sample stable distribution points back from the current frame into a static world-space curve. Skip stationary points': '从当前帧回溯分布点的世界位置，生成静态曲线副本，跳过静止点并禁用副本渲染',
    'Select one local distribution with Instances or Points output and a visible curve type': '选择一个以实例或点输出的本地分布，并开启曲线显示',
    'Use an unshared distribution, node group and prototype in this scene': '请使用仅属于当前场景且不共享的分布、节点组和原型',
    'Use at most 128 frames sampled and 131072 total trail points': '最多采样 128 帧和 131072 个轨迹点',
    'Review slot links before clearing. Keep materials, slots and indices. Protect the last reference explicitly': '逐槽选择要清除的引用，保留材质、槽位和面索引。影响渲染，失去最后引用时需单独确认启用假用户',
    'Select visible independent local meshes with data-linked material slots': '请选择使用数据级材质槽的可见本地独立网格',
    'Animated, shared, linked, instanced or modified meshes are protected': '已保护含动画、共享、链接、实例化或带修改器的网格',
    'Use editable local materials with known mesh slot users and no animation or drivers': '请使用仅有已知网格槽用户、无动画和驱动的可编辑本地材质',
    'The selection, slot assignments or material users changed. Reopen the command.': '选区、槽位或材质引用已改变，请重新打开命令。',
    'Fit linear vertex deltas from one rig action. Review the error before creating a driven copy': '用一个骨架动作线性拟合顶点偏移，先查看误差再生成带驱动的副本',
    'Choose the training range, sample count and regularization for a linear shape key model': '设置线性形态键模型的训练区间、采样帧数与正则强度',
    'Select one local static mesh with one enabled Armature modifier and no shape keys': '请选择一个本地静态网格，只启用一个骨架修改器且无形态键',
    'Use a local pose armature without constraints, drivers or other animation dependencies': '请使用没有约束、驱动和其他动画依赖的本地姿态骨架',
    'Use a single local action and slot without NLA, drivers or blending': '请使用单个本地动作及动作槽，不含非线性动画、驱动或混合',
    'Use 1–16 distinct active pose channels for location, Euler or quaternion rotation, or scale': '请使用 1–16 个有效骨骼姿态分量，可含位置、欧拉角、四元数或缩放',
    'Stop playback, rendering, baking or other frame sampling first': '请先停止播放、渲染、烘焙或其他帧采样',
    'Frame callbacks, camera cuts, simulations, caches or time remapping prevent sampling': '帧回调、切镜、模拟、缓存或时间重映射会影响采样',
    'The source viewport, mesh, armature or animation changed. Reopen the command.': '原视图、网格、骨架或动画已改变，请重新打开命令。',
    'The evaluated mesh or pose is missing, non-finite or has changed topology': '求值网格或姿态缺失、数值无效或拓扑已改变',
    'Pick at least three different integer frames': '请选择至少三个不同的整数帧',
    'Reduce the sample count or mesh size to stay within the coordinate budget': '请减少采样帧数或网格顶点数，控制坐标表大小',
    'No bone component changed enough across the sampled frames': '采样期间没有变化幅度足够的骨骼分量',
    'These samples have no learnable vertex movement': '这些样本没有可拟合的顶点运动',
    'Vertex fitting failed. Check the controls and increase regularization': '顶点拟合失败，请检查控制通道并增大正则强度',
    'Toggle the selected tube copy between solid and wire display in Solid shading': '在实体着色模式下，将选中的笔画圆管副本在实体与线框之间切换',
    'Select an independent stroke tube copy in Solid shading': '在实体着色模式选择独立的笔画圆管副本',
    'Select one plain Grease Pencil object or its editable tube copy': '选择一个普通蜡笔物体或其可编辑的圆管副本',
    'Select one closed outward mesh and an active Grease Pencil with a visible unlocked layer': '选择一个法线朝外的封闭网格，并激活有可见未锁定图层的蜡笔物体',
    'Create or edit a non-rendering tube curve copy with per-point radii, profile resolution and caps': '为可见笔画创建或编辑不渲染的圆管曲线副本，保留逐点半径，可设截面分段和封盖',
    'Shrinkwrap the active layer outside a closed outward mesh across frames and renders. Points only, no dynamics': '将活动图层的笔画点收缩包裹到封闭且法线朝外的网格外侧，影响所有帧和渲染，仅处理点，不计算动力学',
    'Create a separate PC2 playback copy or change its file after confirming vertex order': '确认点序后新建独立 PC2 回放副本，或更改现有回放副本的文件路径',
    'Sample local vertex positions of one managed mesh copy to a new file and restore the current frame': '将一个受管网格副本的局部顶点位置采样到新文件，结束后恢复当前帧',
    'Clear the file on this playback copy only. Keep the file on disk and the original binding': '只清除回放副本的文件路径，保留磁盘文件和原件绑定',
    'Select one managed skin, spline, stretch, displacement or tangent slide copy': '选择一个受管蒙皮、样条、拉伸、位移或切向滑移副本',
    'Select one intact local PC2 playback copy': '选择一个完整的本地 PC2 回放副本',
    'Review selected IK constraints on a static armature and keep all Empty targets, poles and bones': '核对静态骨架上要移除的 IK 约束，保留空物体目标、极向控制器和骨骼',
    'Review bone Copy Location, Rotation, Scale and Transforms constraints with Empty targets. Keep the controllers': '逐项核对以空物体为目标的骨骼复制位置、旋转、缩放及变换约束，保留控制器',
    'Remove a managed Sphere Cast modifier on the selected mesh and keep its group and control object': '仅移除所选网格上由本工具创建的球形投射修改器，保留顶点组和控制物体',
    'Select one visible local static armature with active constraints targeting visible Empties': '选择一个可见本地静态骨架，启用的约束需指向可见空物体',
    'Select one static mesh with only a managed Sphere Cast and a visible controller': '选择一个仅含受管球形投射修改器且控制器可见的静态网格',
    'Shared, hidden, animated, linked or externally referenced controls and owners are protected': '已保护共享、隐藏、动画、链接或外部引用的控制器和所属物体',
    'Use visible selectable bones with one constraint each and independent Empty targets': '请使用可见可选的骨骼，每根骨骼一个约束，目标为独立空物体',
    'The source or control bindings changed. Reopen the command.': '来源或控制器绑定已改变，请重新打开命令。',
    'Copy up to 128 single-shell instances as active convex hull rigid bodies in a new scene without materials or ground': '将最多 128 个单闭壳实例以活动凸包刚体复制到新场景，副本不带材质，场景不含地面',
    'Add an empty rigid body world in the current scene. Keep existing objects unchanged': '为当前场景创建空刚体世界，不自动添加物体',
    'Use a scene without a rigid body world, rigid bodies or rigid body constraints': '请使用没有刚体世界、刚体和刚体约束的场景',
    'Use Instances output with one closed, connected mesh shell and positive scale': '请选择实例输出，原型需为单个封闭连通网格壳且缩放为正',
    'The source, frame or rigid body state changed. Reopen the command.': '源物体、当前帧或刚体状态已变化，请重新打开命令。',
    'Requires Bullet in an idle Maya 3D Viewport with Auto Keying off': '需启用 Bullet，请在空闲的 Maya 三维视图关闭自动插帧',
    'Activate a Grease Pencil Draw brush asset': '激活一个蜡笔绘制笔刷资产',
    'Load another Grease Pencil Draw asset using the same size unit first': '请先载入另一个使用相同尺寸单位的蜡笔绘制笔刷资产',
    'Preview a 50/50 mix with another loaded Draw asset. Create a local brush without switching. Cannot undo': '与另一个已加载的绘制笔刷等量混合，预览后新建本地笔刷，不切换笔刷，无法撤销',
    'Adjust size and smoothing separately from strength. Find the new asset in the current file': '分别调整尺寸与平滑、强度的混合比例，新资产位于资产浏览器的当前文件',
    'Create an arrow control whose local Z direction defines a tangent displacement': '创建方向箭头，以局部 Z 轴在切平面上的投影控制滑移',
    'Add one of up to four directional offsets evaluated on the original mesh tangent planes': '沿原网格切平面添加一个方向偏移，最多四个方向',
    'Disconnect the selected direction from this copy and keep the other controls': '只断开当前副本的所选方向，保留其他控制器',
    'Clear every direction slot on the active slide copy while keeping its controllers': '清空当前滑移副本的所有方向槽，保留控制器',
    'Select the visible tangent controls connected to the selected slide copies': '选择与所选滑移副本关联的可见切向控制器',
    'Select the visible slide copies connected to the selected direction controls': '选择与所选方向控制器关联的可见滑移副本',
    'Use intact local direction controls and independent tangent slide copies': '请使用完整的本地方向控制器和独立切向滑移副本',
    'The mesh, direction or slot assignment changed. Reopen the command.': '网格、方向或槽分配已改变，请重新打开命令。',
    'Review cloth on selected isolated meshes at the cache start or earlier. All views and rendering are affected': '在缓存起始帧或更早核对所选独立网格的布料修改器，影响所有视图与渲染',
    'Review Collision modifiers on selected meshes with no dependent simulations': '核对所选网格上的碰撞修改器，保护有关联模拟的物体',
    'Review independent emitter particle systems on selected meshes. Hair and baked caches are protected': '核对所选独立网格上的发射粒子系统，保护毛发和已烘焙缓存',
    'Review selected mesh flows and effectors only in scenes without a fluid domain': '仅在无流体域的场景内核对所选网格流体源和效应器',
    'Select up to 32 visible local meshes, each with only the requested modifier': '选择不超过 32 个可见本地网格，每个仅有目标类型的一个修改器',
    'Shared, linked, animated, instanced or externally referenced data is protected': '共享、链接、动画、实例或外部引用数据受保护',
    'Other simulations, fluid domains or external dependencies prevent safe removal': '存在其他模拟、流体域或外部依赖，无法安全移除',
    'Use one unbaked memory cache at or before the simulation start frame': '仅支持单个未烘焙内存缓存，当前帧需在模拟起始帧或更早',
    'Create a segment at the cursor to control local displacement along mesh normals': '在游标位置创建线段，按网格法线控制局部位移',
    'Create a separate mesh copy or attach a guide to one of four slots on an existing copy': '创建独立网格副本，或将引导线连接到已有位移副本的四个槽之一',
    'Remove the selected guide from this copy and leave its other slots unchanged': '只断开当前副本上选中的引导线，保留其他槽',
    'Replace the segment guide with an open NURBS curve and review the affected copies': '改用开放 NURBS 曲线引导位移，确认前列出会受影响的副本',
    'Disconnect the curve and restore the segment on all copies using this guide': '断开曲线，让使用此引导线的全部副本恢复线段引导',
    'Clear all displacement slots on one copy without removing guide objects': '清空当前位移副本的所有引导槽，保留引导物体',
    'Select a displacement guide and one static mesh or displacement copy': '选择一条位移引导线和一个静态网格或位移副本',
    'Select a displacement segment and one independent open 3D NURBS without thickness': '选择一条位移线段和一条独立、开放、无厚度的三维 NURBS 曲线',
    'Select a curve-driven displacement guide, optionally with its own curve': '选择曲线驱动的位移引导线，可同时选择它的曲线',
    'Select a displacement copy and one of its guides': '选择一个位移副本和它的一条引导线',
    'Select one displacement copy with connected guides': '选择一个已连接引导线的位移副本',
    'Use intact, independent local displacement guides and copies': '请使用完整、独立的本地位移引导线和副本',
    'All affected displacement copies must be visible, editable and in this scene only': '所有受影响的位移副本都必须可见、可编辑且仅属于当前场景',
    'The guide, geometry or connections changed. Reopen the command.': '引导线、几何或连接已变化，请重新打开命令。',
    'Map current distribution point positions by index to a static mesh copy with matching vertex count': '将当前帧分布点位置按索引映射到顶点数相同的网格副本上，不实时关联',
    'Blend the local vertex positions of two matching meshes on a copy of the active base': '以活动网格为基底，在副本上混合相同拓扑的两个网格的局部点位',
    'Select two visible local meshes with the static base mesh active': '选择两个本地可见网格并激活静态基底网格',
    'Select a matching instance or points-only distribution and make the static base mesh active': '选择数量相符的实例或仅点分布，并激活静态基底网格',
    'Select a single plain Grease Pencil with one visible open stroke on its active layer': '选择一个普通蜡笔物体，活动图层只含一条可见开放笔画',
    'Select the original Grease Pencil with an unshared elastic Hook and unchanged action': '选择原蜡笔物体，弹性钩挂需独立且原动作未被修改',
    'Animate a layer Hook with elastic interpolation for 24 frames from the current frame, including renders': '从当前帧开始，给图层钩挂添加 24 帧的弹性插值动画，影响渲染，不进行物理模拟',
    'Repeat the Hook motion indefinitely after its last key': '从最后一个关键帧起无限循环钩挂动画',
    'Sample every frame into a linear action and protect the original action with a fake user': '逐帧采样到线性插值动作，给原动作启用假用户以保留数据',
    'Choose start, duration, world axis, offset and rebound period': '设置起始帧、时长、世界轴、偏移和回弹周期',
    'Set the number of extra cycles. Zero repeats indefinitely': '设置额外循环次数，0 表示无限循环',
    'Choose a range and sample interval. Hold endpoint values outside the range': '设置区间和采样步长，区间外保持端点值',
    'Copy the current deformed viewport shape into a static mesh and keep the original binding': '将当前视图中变形后的形状复制为静态网格，保留原有绑定',
    'Remove dedicated Surface Deform modifiers with missing targets only on the selected skin copies': '仅清理所选蒙皮副本中已丢失目标的专属表面变形修改器',
    'Review all selected skin copies and remove their dedicated bindings in one step': '核对全部所选蒙皮副本并一次解除它们的专属绑定',
    'Select 2–12 independently bound skin copies without other objects': '请仅选择 2–12 个独立绑定的蒙皮副本',
    'Select 1–12 managed skin copies whose Surface Deform targets are missing': '选择 1–12 个表面变形目标已丢失的蒙皮副本',
    'Select one bound skin copy with an enabled Surface Deform modifier': '选择一个已绑定且启用表面变形的蒙皮副本',
    'Skin selection or bind data changed. Reopen the command.': '所选蒙皮或绑定数据已变化，请重新打开命令。',
    'Use two Empty controls and Stretch To to deform an independent lattice copy': '使用两个空物体控制器和拉伸至约束，驱动独立晶格副本',
    'Adjust the native rest length, cross-section volume compensation and bulge of the selected stretch copy': '调整所选拉伸副本的原生静止长度、截面体积补偿和鼓胀系数',
    'Select one intact local stretch lattice copy with independent static controls': '选择一个完整的本地拉伸晶格副本，控制器需独立且静态',
    'Choose a world axis span of 0.001 to 1000 Blender units': '世界轴跨度需在 0.001 到 1000 个 Blender 单位之间',
    'Enable mesh, empty and lattice display and selection': '请允许显示和选择网格、空物体及晶格',
    'The stretch copy or its controls changed. Reopen the command.': '拉伸副本或控制器已改变，请重新打开命令。',
    'Write local distribution point positions or realized mesh vertices to a new PC2. No rotation or scale channels. Cannot reconstruct the network': '将局部分布点位置或实化网格顶点另存到 PC2，不含旋转和缩放通道，不能重建网络',
    'Select one original local instance distribution with stable output in Object Mode': '请在物体模式下选择一个输出稳定的本地实例分布',
    'Use a fully realized mesh within the distribution budget and a point-order-preserving source': '请使用未超出分布上限的完整实化网格，并保持源物体的顶点顺序',
    'Keep only the endpoints of open strokes in viewport previews': '视图预览中只保留开放笔画的两个端点',
    'Resample open strokes at about 25% of their original segment count in all viewports': '所有视图中按原分段数的约 25% 重采样开放笔画',
    'Resample open strokes at about 50% of their original segment count in all viewports': '所有视图中按原分段数的约 50% 重采样开放笔画',
    'Resample open strokes at about 75% of their original segment count in all viewports': '所有视图中按原分段数的约 75% 重采样开放笔画',
    'Disable this stroke preview modifier without deleting it': '停用笔画预览修改器，保留修改器和原笔画',
    'Set the viewport segment percentage. 0 keeps endpoints, 100 disables the preview': '设置视图分段比例。0 仅保留端点，100 停用预览',
    'Select one local Grease Pencil object in Object Mode with Global Undo enabled': '在物体模式中选择一个本地蜡笔物体并启用全局撤销',
    'Use an unmodified Grease Pencil object or its unedited viewport segment preview': '请使用没有修改器的蜡笔物体，或仅带原有分段预览且未手改的物体',
    'No enabled stroke segment preview to turn off': '没有已启用的笔画分段预览可供关闭',
    'From selected bound skin copies select their visible Surface Deform targets': '从已选的蒙皮副本切换到当前可见的表面变形目标',
    'Select all visible managed skin copies bound to the selected drivers in this view': '选择当前视图内绑定到所选驱动面的全部可见蒙皮副本',
    'Select one or more visible muscle proxy surfaces': '选择一个或多个可见的肌肉驱动面',
    'Select one or more bound muscle skin copies': '选择一个或多个已绑定的蒙皮副本',
    'Copy a static mesh into an editable wireframe surface driver without modifying the source': '从静态网格创建可编辑的线框驱动面，保留源物体',
    'Prepare a separate static mesh copy to bind later to a surface driver': '准备一个独立的静态网格副本，供之后绑定到驱动面',
    'Select one driver and make the skin copy active to bind with Surface Deform': '选择一个驱动面并激活蒙皮副本，以表面变形修改器绑定',
    'Remove only the dedicated Surface Deform modifier on the selected skin copy': '仅移除所选蒙皮副本的专属表面变形修改器',
    'Select one local static mesh with faces, no modifiers and no shape keys': '选择一个带面的本地静态网格，不能有修改器或形态键',
    'Make an unbound skin copy active and select one independent surface driver': '激活未绑定的蒙皮副本，并另选一个独立驱动面',
    'Select the bound skin copy and optionally its own driver': '选择已绑定的蒙皮副本，可同时选中它的驱动面',
    'Use an independent local driver with stable topology and no driven controls': '请选择拓扑稳定、控制器无驱动的本地独立驱动面',
    'The surface or skin changed. Reopen the command.': '驱动面或蒙皮已改变，请重新打开命令。',
    'Surface binding failed. Use a driver without degenerate, overlapping or concave faces.': '表面绑定失败，请移除驱动面中退化、重叠或凹陷的面。',
    'Review the scene-wide evaluation switch including hidden bodies. Motion, rendering and temporary caches can change': '确认场景求值开关，包含隐藏刚体。运动、渲染及临时缓存可能改变',
    'Review up to 32 selected rigid body constraint switches. The entire world cache may need recalculation': '逐项确认最多 32 个所选刚体约束开关，可能需要重算整个刚体世界的缓存',
    'Select up to 32 visible rigid body constraints from the current world': '选择当前刚体世界中最多 32 个可见刚体约束',
    'Use an existing local rigid body world with rigid bodies': '请使用已有刚体的本地刚体世界',
    'Animated, driven or protected rigid body switches cannot be changed': '无法更改有动画、驱动或受保护的刚体开关',
    'Return to the rigid body cache start frame or earlier': '请返回刚体缓存的起始帧或更早的帧',
    'Other simulations, shared physics collections or invalid endpoints are protected': '已保护其他模拟、共享物理集合和无效端点',
    'Stop rendering, baking, scrubbing and Auto Keying first': '请先停止渲染、烘焙和时间轴拖动，并关闭自动插帧',
    'Create an Empty that follows the object origin while leaving the object and its hierarchy untouched': '创建跟随物体原点的空物体，保留原物体和层级',
    'Push the follower point out of one closed capsule without moving the original object': '将跟随点推出一个封闭胶囊，不移动原物体，也不检测整物体碰撞',
    'Remove only the capsule constraint on the follower and preserve its Copy Location constraint': '仅移除跟随点的胶囊约束，保留复制位置约束',
    'Select one visible local object to follow': '选择一个可见的本地跟随目标',
    'Select an unbound follower and one independent local capsule proxy': '选择一个尚未绑定的跟随点和一个独立的本地胶囊代理',
    'Select one bound follower, optionally with its own capsule': '选择一个已绑定的跟随点，可同时选中它关联的胶囊',
    'Use a closed, convex capsule with independent, undriven inputs': '请使用封闭凸胶囊，输入需独立且没有驱动',
    'The follower or capsule changed. Reopen the command.': '跟随点或胶囊已改变，请重新打开命令。',
    'Hide linked Grease Pencil control curves in this view layer after reviewing the list': '确认名单后，在当前视图层隐藏关联的蜡笔控制曲线',
    'Hide linked Grease Pencil path curves in this view layer after reviewing the list': '确认名单后，在当前视图层隐藏关联的蜡笔路径曲线',
    'Show linked Grease Pencil control curves in this view layer after reviewing the list': '确认名单后，在当前视图层显示关联的蜡笔控制曲线',
    'Show linked Grease Pencil path curves in this view layer after reviewing the list': '确认名单后，在当前视图层显示关联的蜡笔路径曲线',
    'Select one plain open curve and an active single-stroke Grease Pencil with a solid line material': '选择一条普通开放曲线，激活有实色线条材质的单笔画蜡笔',
    'Use Object Mode outside isolation with curves visible and Global Undo enabled': '请退出局部视图，在物体模式下显示曲线并启用全局撤销',
    'Link a single stroke to an open curve using a live Geometry Nodes modifier. Future strokes are affected': '用实时几何节点修改器将单条蜡笔笔画关联到开放曲线，之后新增的笔画也受影响',
    'Review visible independent objects including unselected ones. Unlink plain NLA clips, keeping tracks and Actions': '逐条确认可见独立物体（含未选）的普通片段，解除引用并保留轨道和动作',
    'Create a non-rendering capsule with adjustable radius and length at the cursor': '在游标位置创建可调半径和长度的胶囊代理，不参与渲染',
    'Control the capsule length and direction with an independent Empty': '用独立空物体控制胶囊的长度和方向',
    'Add an Empty to control the end of the selected capsule proxy': '为选中的胶囊代理添加控制末端的空物体',
    'Create non-rendering cylinder copies spanning the full height of the selected capsules': '按所选胶囊的整体高度创建不参与渲染的静态圆柱副本',
    'Create a NURBS curve with an independent Empty controlling each point': '创建 NURBS 曲线，各控制点分别由独立空物体控制',
    'Create a mesh copy with a lattice and a spline sharing the same controls': '生成网格副本，由同一组空物体控制晶格和样条',
    'Rebind only the lattice hooks of the generated copy to the current controls': '只按控制器的当前位置重绑所生成副本的晶格钩挂',
    'Follow three corners of each selected triangle or quad, or one quad defined by opposite edges': '跟随所选三角面或四边面的前三个角点，也支持由一对对边确定的四边面',
    'Enter Weight Paint on the unlocked active deform bone group only': '仅对未锁定的活动变形骨骼组进入权重绘制模式',
    'Read matching local .axweights.json or save a new file without overwriting': '读取匹配的本地 .axweights.json 或保存为新文件，不覆盖现有文件',
    'Swap paired weights within this group by local X or topology': '按局部 X 轴或拓扑互换本组内成对顶点的权重',
    'Replace the active group from another mesh with the same armature, group and indexed topology': '从骨架、组名和索引拓扑相同的另一个网格传入活动组权重',
    'Remove small weights in the active group, preserving the last positive bone influence': '移除活动组中的小权重，保留每个顶点最后一个有正权重的变形骨骼',
    'Select visible local capsule proxies with their original Geometry Nodes modifier': '选择可见的本地胶囊代理，保留原几何节点修改器',
    'Use Object Mode in a normal local scene viewport with Global Undo': '请在普通场景视图使用物体模式并启用全局撤销',
    'Select one editable capsule proxy without an end object or animated inputs': '请选择一个可编辑的胶囊代理，不能有末端物体或动画输入',
    'Invalid capsule dimensions, endpoint or transform': '胶囊尺寸、末端或变换无效',
    'The capsule source changed. Reopen the command.': '胶囊来源已变化，请重新打开命令。',
    'Select one local armature mesh with an unlocked active deform bone group': '选择一个本地骨架网格，激活未锁定的变形骨骼组',
    'Select two meshes on the same armature with matching topology and deform bone group': '选择骨架相同、拓扑和变形骨骼组相符的两个网格',
    'Disable mirroring, paint masks, Multi-Paint and Auto Normalize first': '请先关闭镜像、绘制遮罩、多组绘制和自动归一化',
    'Edit one visible local mesh outside isolation with global undo and visible Empties': '退出局部视图，启用全局撤销并显示空物体，编辑一个可见本地网格',
    'Select 1–64 triangles or quads in Face mode, or two opposite edges of one quad': '面模式选择 1–64 个三角面或四边面，或在边模式下选择一个四边面的一对对边',
    'Use a mesh with only vertex-order-preserving deformers': '仅支持修改器不改变顶点顺序的网格',
    'Select one local static mesh with faces and no modifiers or shape keys': '选择一个带面的本地静态网格，不能有修改器或形态键',
    'Select one intact, unshared spline lattice copy with editable static controls': '选择一个完整、独立的样条晶格副本，控制器需静态且可编辑',
    'Use a normal viewport with visible and selectable controls': '请在普通视图中显示控制器并允许选择',
    'The source or spline controls changed. Reopen the command.': '来源或样条控制器已改变，请重新打开命令。',
    'Draw grid lines clipped to the UV triangles of a selected static mesh': '沿选中静态网格的 UV 三角面绘制并裁剪网格线',
    'Set the number of grid lines and the surface offset': '设置横纵线数和表面偏移',
    'Draw seeded random strokes on the selected mesh using its active UV map': '按选中网格的活动 UV 贴图绘制可重复的随机笔画',
    'Adjust stroke density and random seed': '调整笔画密度和随机种子',
    'Select open static curves and an active Grease Pencil with a solid stroke material': '选择静态开放曲线，并激活带实色笔画材质的蜡笔物体',
    'Select one static Grease Pencil with a single open stroke on one layer and frame': '选择一个静态蜡笔物体，只包含单层单帧的一条开放笔画',
    'Choose the sample count for a Thickness modifier using the stored radii': '设置厚度修改器从已有半径中采样的数量',
    'Share the active material across the active slots on selected Grease Pencil objects': '将活动材质共享到选中蜡笔物体的活动槽，影响所有帧',
    'Copy shared Grease Pencil materials in the active slots without changing brushes': '复制活动槽中共用的蜡笔材质，保留笔刷设置',
    'Find visible Grease Pencil objects by object, layer or material name': '按物体、图层或材质名称查找可见的蜡笔物体',
    'Edit scene anti-aliasing and simplification for Grease Pencil': '调整场景中的蜡笔抗锯齿与简化设置',
    'Use the active slot on the stroke with the latest recorded start time in the current drawing': '对当前画稿中记录开始时间最晚的笔画应用活动材质',
    'Bind the active layer to a new or selected Empty for local deformation across frames': '将活动层绑定到新建或选中的空物体，在各帧中控制局部形变',
    'Select an active Grease Pencil object alone or with one plain Empty': '激活蜡笔物体，可另选一个普通空物体',
    'Use a visible unlocked active layer with strokes and no layer transform or mask': '活动图层需可见、未锁定且含笔画，不能有图层变换或遮罩',
    'Use independent local objects without parents, constraints, modifiers or animation': '请使用无父级、约束、修改器和动画的独立本地物体',
    'Use an idle Maya viewport with selectable visible Empties and Extras': '请在空闲的 Maya 视图中显示空物体和附加项，并允许选择空物体',
    'Use one editable Grease Pencil drawing keyframe in Draw or Object Mode': '请在绘制或物体模式下停在可编辑的蜡笔画稿关键帧',
    'The active drawing needs one stroke with a unique latest recorded start time': '当前画稿中没有起笔时间唯一且最晚的笔画',
    'Use a different visible unlocked stroke material and a single stroke without a shared fill': '请使用另一个可见、未锁定的笔画材质，目标笔画不能共用填充',
    'The active drawing or material changed. Reopen the command': '当前画稿或材质已改变，请重新打开命令',
    'The view, selection or Grease Pencil data changed. Reopen the search': '视图、选择或蜡笔数据已改变，请重新打开搜索',
    'Grease Pencil rendering settings unavailable': '无法使用蜡笔渲染设置',
    'Use Object Mode for object selection': '请在物体模式下选择物体',
    'Combine two PC2 timelines without gaps. Average positions at shared sample times': '合并两条无间断的 PC2 时间轴，重叠处默认取平均位置',
    'Choose the weight of the second cache at shared sample times': '设置第二份缓存在重叠采样点的权重',
    'Fold static modifiers before an Overwrite PC2 on a new mesh. Keep the original and file untouched': '在新网格上合并覆盖式 PC2 前的静态修改器，保留原件和缓存文件',
    'Use static Smooth, Cast or Simple Deform before one final Overwrite PC2 Mesh Cache': '末尾需有一个覆盖式 PC2 网格缓存，前面仅支持静态平滑、铸型或简易形变',
    'Select one local single-user static mesh without shape keys or external targets': '选择一个本地独立静态网格，不含形态键和外部目标',
    'Use an existing local PC2 matching the vertex count': '请使用顶点数相符的本地 PC2 文件',
    'Mesh, modifiers or cache changed. Reopen the command.': '网格、修改器或缓存已更改，请重新打开命令。',
    'Could not preserve the cached deformation on a separate copy': '无法在独立副本中保留缓存形变',
    'Pause valid simple expression drivers on selected objects or restore this session’s pauses': '暂停选中物体的有效简单表达式驱动，或还原本次会话的暂停项',
    'Select one visible local member of the current collection asset': '请在当前集合资产中只选一个可见的本地成员',
    'Incompatible published attribute records': '资产公开属性记录不兼容',
    'Source, field or publication changed. Reopen the dialog.': '来源、字段或公开项已变化，请重新打开。',
    'Use a unique printable name of up to 63 characters': '请使用唯一的可打印名称，最多 63 个字符',
    'No eligible member attributes': '没有可用的成员属性',
    'No direct single-property drivers crossing this asset': '没有跨资产的直接单属性驱动',
    'Select visible meshes with matching simulation modifiers': '请选择含相应模拟修改器的可见网格',
    'Select one static UV mesh and an active Grease Pencil object in Object Mode': '请在物体模式中选择一个带 UV 的静态网格，并激活一个蜡笔物体',
    'Use a visible unlocked stroke-only material on the active Grease Pencil object': '请在活动蜡笔物体上使用可见且未锁定的纯线条材质',
    'Review selected fluid modifiers. Replay and protected caches are read-only': '检查选中的流体修改器。回放和受保护缓存仅供查看',
    'Review viewport settings of cloth modifiers on selected meshes. Memory caches may recalculate': '调整选中网格的布料修改器视窗开关。内存缓存可能重新计算',
    'Review legacy particle modifiers on selected meshes without changing render visibility': '检查所选网格的传统粒子修改器，保留渲染可见性',
    'Save a named reference to one member on the current collection asset': '在当前集合资产上保存一个命名的成员引用',
    'Remove a public object reference without deleting the object': '移除公开引用，保留物体',
    'Expose a parent attachment point on the current collection asset': '公开当前集合资产上可接收外部子级的挂点',
    'Expose a child attachment point on the current collection asset': '公开当前集合资产上可接到外部父级的挂点',
    'Publish the selection target and a two-way anchor for this asset': '指定此资产的选择目标和双向挂点',
    'Remove a parent anchor entry without changing existing parent relationships': '移除父挂点记录，保留既有父子关系',
    'Remove a child anchor entry without changing existing parent relationships': '移除子挂点记录，保留既有父子关系',
    'Clear the selection target without altering object transforms': '清除选择目标，保留物体变换',
    'Expose a member transform channel or numeric custom property on the current collection asset': '在当前集合资产上公开成员变换通道或数值自定义属性',
    'Remove an exposed field without deleting the underlying property': '移除公开字段，保留成员原有属性',
    'Expose supported cross-boundary driver properties without changing connections': '公开支持的跨资产驱动属性，保留现有连接',
    'Review native transform locks on selected asset members. All views are affected': '确认所选资产成员的原生变换锁。影响所有视图',
    'Restore only transform locks recorded by this collection asset': '只还原此集合资产记录的变换锁',
    'Copy the names and roles from another local asset. Keep values and existing references': '从另一份本地资产复制名称和角色，保留数值及原有引用',
    'Locate a published node, use an anchor or edit an exposed property of the current asset': '定位当前资产公开的节点、使用挂点或编辑公开属性',
    'Choose a name for the selection transform': '为选择变换指定名称',
    'Choose a name for the parent anchor': '为父挂点指定名称',
    'Choose a name for the child anchor': '为子挂点指定名称',
    'Choose a member attribute and a public name': '选择成员属性及其公开名称',
    'Choose a connected property and a public name': '选择已连接属性及其公开名称',
    'Include nodes, attributes or both in the assigned layout': '在模板中包含节点、属性或两者',
    'Place a starter bone, edit an armature or open native armature binding tools': '放置初始骨骼、编辑骨架或打开原生骨架绑定工具',
    'Use Object Mode in an editable Maya viewport with Undo enabled': '请在可编辑的 Maya 视区中使用物体模式并启用撤销',
    'Rigging source or selection changed. Reopen Quick Rig.': '绑定来源或选择已变化，请重新打开快速绑定。',
    'Create a live wrinkle on a mesh copy using distance to an open 3D curve. May affect both sides': '按到开放三维曲线的距离在副本上生成实时褶皱。可能影响薄壳双面',
    'Set the width, depth and display offset of the wrinkle copy': '设置褶皱副本的宽度、深度和显示偏移',
    'Restore the recorded asset transform locks first': '请先还原已记录的资产变换锁',
    'Asset or published names changed. Reopen the command': '资产或公开名称已变化，请重新打开',
    'Incompatible collection template data': '集合模板数据不兼容',
    'Set an editable local collection asset in this view': '请先在当前视图指定可编辑的本地集合资产',
    'Select one visible local member of the current asset': '请仅选择当前资产中一个可见可选的本地成员',
    'Invalid or conflicting asset publication data': '资产公开记录损坏或属性同名',
    'No publication of this kind on the current asset': '当前资产还没有此类公开记录',
    'Already published in this role. Unpublish it first': '已公开此角色，请先取消对应记录',
    'Use a local collection asset without animation and enable Global Undo': '请使用无动画的本地集合资产并启用全局撤销',
    'Use a valid anchor of the current asset in this direction': '需要当前资产中有效且方向匹配的挂点',
    'Select only one active object outside this asset': '请仅选中一个当前资产外的活动物体',
    'Each selected member needs valid published fields': '每个所选成员都需要有效的公开字段',
    'Use Euler components, not quaternion or axis-angle rotation': '请选择欧拉旋转模式',
    'Transform locks are read-only, animated or under NLA control': '变换锁只读、受动画控制或处于条带编辑中',
    'Restore the recorded locks before locking again': '已有锁记录，请先还原',
    'No locks recorded by this asset for the selected members': '所选成员没有此资产保存的锁记录',
    'No unlocked unpublished transform axes': '没有可以锁定的未公开变换轴',
    'Review scripted drivers on selected object transforms and custom numbers. Keep other drivers': '确认选中物体的变换及自定义数值属性上的脚本驱动，保留其他驱动',
    'Review scene object expression drivers and skipped targets. Hidden and shared objects are protected': '列出场景物体的表达式驱动和跳过项。保护隐藏和共享的物体',
    'Remove rigid body components from selected objects. Keep the objects and recalculate physics': '移除选中物体的刚体组件，保留物体，物理模拟需重新计算',
    'Review all visible selectable rigid bodies in this layer. Keep objects and recalculate physics': '检查视图层中所有可见可选刚体。保留物体，物理模拟需重新计算',
    'Review all visible selectable rigid body constraints. Remove components and keep controller objects': '检查所有可见可选的刚体约束。移除约束组件，保留控制物体',
    'Review selected expression drivers or only the active object': '检查选中项的表达式驱动或仅检查活动物体',
    'Disable Auto Keying before removing drivers': '移除驱动前请关闭自动关键帧',
    'Select objects with scripted drivers': '请选择含脚本驱动的物体',
    'Use a local rigid body world with dedicated, unshared physics collections': '请使用具有独立物理集合的本地刚体世界',
    'Requires one unbaked in-memory rigid body cache. Disk and external caches are protected': '需要单个未烘焙的刚体内存缓存。磁盘和外部缓存受保护',
    'Remove rigid body constraints first. Compound shapes and dependent objects are protected': '请先移除刚体约束。复合形状和有依赖的物体受保护',
    'Shared, animated, instanced, linked or externally referenced targets are protected': '共享、动画、实例化、链接或有外部引用的目标受保护',
    'The source or rigid body list changed. Reopen the command.': '来源或刚体列表已变化，请重新打开命令。',
    'No matching visible selectable rigid body components in this scope': '当前范围内没有可见且可选的匹配刚体组件',
    'Native rigid body removal is unavailable': '原生移除刚体操作不可用',
    'Inspect IK and Spline IK on the active armature and locate the owner bone in Pose Mode': '查看活动骨架上的 IK 和样条 IK，在姿态模式中定位所属骨骼',
    'Choose a visible armature with IK or Spline IK in Object or Pose Mode': '请在物体或姿态模式下选择带 IK 或样条 IK 的可见骨架',
    'Armature or IK binding changed. Reopen the editor.': '骨架或 IK 绑定已变化，请重新打开编辑器。',
    'Paint the vertex group bound to the Mesh Cache modifier without changing the cache file': '绘制网格缓存绑定的顶点组，不改写缓存文件',
    'Choose or create the cache group and open Tool Settings before painting': '绘制前选择或新建缓存组，打开工具设置',
    'Start a row of five live mesh instances. Keep the prototype and its selection': '沿 X 轴创建 5 个实时网格实例，保留原型及其选择',
    'Choose rows, columns, spacing and an output type for the new node group': '选择新节点组的行列数、间距和输出类型',
    'Edit the layout directly on the selected distribution modifier': '直接调整所选分布修改器的布局',
    'Switch between instances, realized mesh and loose mesh vertices': '在实例、实体网格和散点顶点之间切换',
    'Parent a free distribution root to a new Empty at the grid center or 3D cursor': '在分布中心或 3D 游标处新建空物体作为分布根的父级',
    'Copy the current instances to separate mesh objects without changing the distribution': '将当前实例复制为独立网格物体，保留原分布',
    'Copy the current layout to loose vertices in a new mesh': '将当前布局复制为新网格中的散点顶点',
    'Copy the current layout into a point cloud without a simulation': '将当前布局复制为静态点云，不创建模拟',
    'Create live mesh instances at the positions of the selected point cloud': '在所选点云的点位上实时生成网格实例',
    'Select one visible local mesh without Geometry Nodes or instancing in Object Mode': '请在物体模式下单选无几何节点或实例化的可见本地网格',
    'Use a nonempty mesh with finite bounds, no shear and nonzero scale': '请使用边界有效、无剪切、缩放非零的非空网格',
    'The distribution source changed. Reopen the command.': '分布原型已改变，请重新打开命令。',
    'Reduce rows or columns, or keep instances instead of realizing them': '请减少行列数，或保留实例输出',
    'Could not create the instance distribution': '无法创建实例分布',
    'Expected one compatible instance distribution modifier': '需要一个兼容的实例分布修改器',
    'Select one visible local instance distribution in Object Mode': '请在物体模式下单选一个可见的本地实例分布',
    'Use an unanimated distribution with writable output switches in a single scene': '请选择只属于一个场景、无动画且输出开关可写的实例分布',
    'Use a free, unlocked distribution root and show selectable Empty objects': '请使用未绑定父级且未锁定的分布根，并显示可选的空物体',
    'Use Instances output with one local mesh source and the original distribution layout': '请使用实例输出、一个本地网格原型和原始分布布局',
    'Reduce the distribution to 128 instances or fewer and simplify the source mesh': '请将实例数量降至 128 个以内并简化原型网格',
    'The distribution or frame changed. Reopen the command.': '分布或帧已改变，请重新打开命令。',
    'Could not create the static distribution copy': '无法创建静态分布副本',
    'Select one local mesh and one local point cloud without modifiers or instancing': '请选择一个本地网格和一个本地点云，均不带修改器或实例',
    'Use 1 to 4,096 points and at most 4 million mesh vertices, edges and corners across instances': '请使用 1 至 4,096 个点，全部实例的顶点、边和面角合计不超过 400 万',
    'Use finite coordinates, nonsingular transforms and a mesh without shear': '需有效坐标、可逆变换和无剪切网格',
    'The mesh, point cloud or view changed. Reopen the command.': '网格、点云或视图已变化，请重新打开命令。',
    'Could not create the point cloud distribution': '无法创建点云实例分布',
    'Add a live spherical Cast with a new controller and an independent weight group': '添加实时球形投射修改器、新控制器及独立权重组',
    'Set radius, influence, interior limit and optional weight copy from the active group': '设置半径、影响和球内限制，可复制活动组权重',
    'Select one local unshared static mesh without modifiers or shape keys (up to 250,000 vertices)': '请单选独享数据且无修改器或形态键的本地静态网格（最多 25 万点）',
    'Enable Empty display, selection, overlays and extras outside local view': '请退出局部视图并开启空物体显示与选择、叠加层和附加项',
    'Remove zero or low weights from the bound group. Keep the active group unchanged': '从绑定组移除零或低权重成员，保持原活动组',
    'Select one local mesh with an enabled deformer and an unlocked, non-inverted vertex group': '请单选一个本地网格，目标变形器须启用且绑定组未锁定、未反转',
    'Make the target modifier active in Properties': '请先在属性中激活目标修改器',
    'Pause object constraints or restore this session’s pauses. Affects every view and render': '暂停物体约束或恢复本次会话中暂停的约束。影响所有视图和渲染',
    'Pause or restore IK and Spline IK on the selected armatures, including hidden bones. Affects renders': '暂停或恢复所选骨架上所有骨骼的 IK 和样条 IK，含隐藏骨骼。影响渲染',
    'Use local selected objects without drivers, NLA, sharing or animated constraint switches': '请选用无驱动、非线性动画、跨场景共享或约束开关动画的本地物体',
    'No enabled constraints or matching session pauses on this selection': '选中项没有可暂停的约束或本次会话可恢复的记录',
    'Select one static mesh with a single enabled Mesh Cache, a file path and positive influence': '请单选仅有一个已启用网格缓存的静态网格，须设置路径且影响大于零',
    'Choose an unlocked Mesh Cache vertex group in Paint Cache Weights Options': '请在绘制缓存权重选项中选择未锁定的顶点组',
    'Mesh Cache, selection or paint settings changed. Reopen the command.': '网格缓存、选择或绘制设置已改变，请重新打开命令。',
    'Edit the surface, UV map, material slots and grooming controls for the active hair curves': '编辑活动毛发曲线的承载表面、UV 贴图、材质槽与梳理设置',
    'Select one visible local Hair Curves object with single-user data': '请单选可见且数据独享的本地毛发曲线物体',
    'Create a static surface from the current point cloud with a uniform world radius': '按统一世界半径将当前点云转换为静态表面副本',
    'Sweep open Poly or Catmull-Rom hairs into a static mesh at this frame': '将当前帧开放的折线或 Catmull-Rom 毛发扫掠为静态网格',
    'Choose the local radius, profile sides and end caps': '设置局部半径、截面边数和封端',
    'Select one visible local Hair Curves object in Object Mode outside isolation': '请退出独立显示，在物体模式下单选一个可见的本地毛发曲线物体',
    'Reduce the profile resolution or the number of evaluated points': '请减少截面边数或求值后的点数',
    'Select one visible local point cloud in Object Mode': '请在物体模式下单选一个可见的本地点云',
    'Use a point cloud with 1 to 32,768 evaluated points': '求值后的点云需有 1 到 32,768 个点',
    'Point coordinates or world scale exceed the safe conversion range': '点坐标或世界缩放超出安全转换范围',
    'Increase the radius or resolution to cover at least two voxels per radius': '请增大半径或分辨率，确保半径至少覆盖两个体素',
    'Reduce the resolution, radius or point count': '请降低分辨率、半径或点数',
    'Point cloud or frame changed. Reopen the command.': '点云或帧已改变，请重新打开命令。',
    'Could not create a bounded surface from these points': '无法在限制范围内从这些点生成表面',
    'Open the native Soft Body cache panel without starting a bake or changing any cache': '打开原生软体缓存面板，不启动烘焙或修改缓存',
    'Set the playback range or a custom range on a single unbaked Soft Body memory cache': '为单个未烘焙的软体内存缓存指定播放范围或自定义帧范围',
    'Read the active Soft Body cache status and frame range without changing data': '只读查看活动软体的缓存状态和帧范围',
    'Select one visible mesh with an enabled Soft Body goal': '请选择一个启用了软体目标的可见网格',
    'Wait for the current bake to finish': '请等待本次烘焙结束',
    'Native Soft Body cache panel unavailable for this render engine': '当前渲染器下无法使用原生软体缓存面板',
    'The viewport, Soft Body or active cache changed': '视窗、软体或活动缓存已改变',
    'Paint one existing vertex group for Edge Correction Blend on a single local mesh.': '在一个本地网格上绘制边长校正混合使用的现有顶点组。',
    'Paint one existing vertex group for Edge Correction Blend on a single local mesh and open Tool Settings.': '绘制本地网格上的边长校正混合权重，并打开工具设置。',
    'Select a paintable edge correction copy with its original correction key active at 1': '请选择可绘制的边长校正副本，激活原校正形态键并将值设为 1',
    'Append the second selected mesh cache to the active cache in a new PC2 file': '将另一个所选网格的缓存追加到活动缓存后，另存为 PC2 文件',
    'Choose a sample range from the second cache to append': '选择从第二个缓存中追加的采样范围',
    'Omit the current frame and shift later samples forward in a new PC2 file': '在新 PC2 文件中去掉当前帧，其后采样前移',
    'Choose a range of PC2 samples to omit from the copy': '选择副本中要移除的 PC2 采样范围',
    'Replace the current sample with the second cache at the same time in a new PC2 file': '在新 PC2 文件中，用第二个缓存的同时刻数据替换当前采样',
    'Choose a range of matching PC2 samples to replace in the copy': '选择副本中要替换的匹配 PC2 采样范围',
    'Select one local mesh with a PC2 Mesh Cache in Scene / Frame mode': '请选择一个以场景 / 帧模式使用 PC2 网格缓存的本地网格',
    'Select two compatible PC2 meshes. The active mesh supplies the base cache.': '请选择两个兼容的 PC2 网格，使用活动网格的缓存作为基础。',
    'Use matching point order, axes and flip settings for both PC2 meshes': '两个 PC2 网格的点顺序、轴向与翻转设置必须一致',
    'Add a Soft Body and a dedicated goal group to one mesh. Higher weights follow the target more closely': '为单个网格添加软体和独立目标组。目标权重越高，跟随越紧',
    'Choose the initial goal weight, stiffness and damping before creating the soft body': '创建软体前设置初始目标权重、刚度及阻尼',
    'Paint an existing Soft Body goal group. Higher weights follow the target more closely': '绘制已有软体目标组，目标权重越高，跟随越紧',
    'Start painting the existing goal group and open Tool Settings': '进入已有目标组的权重绘制，并打开工具设置',
    'Select one visible local mesh without shared data, physics or complex animation': '请选择不含共享数据、物理模拟或复杂动画的单个可见本地网格',
    'Use an enabled Soft Body with a dedicated, unlocked Goal vertex group': '请使用已启用的软体，并指定独立且未锁定的目标顶点组',
    'Use a single unbaked memory cache for Soft Body': '软体需要使用单个未烘焙的内存缓存',
    'Show all mesh components before using Soft Body': '使用软体前请显示所有网格组件',
    'The mesh, frame, modifier or weight settings changed': '网格、帧、修改器或权重设置已改变',
    'Find a geometry modifier group in this file and open it in a new pinned editor': '按名称查找本文件中可作几何修改器的节点组，在新的独立编辑器中固定打开',
    'Find a shader node group in this file and open it in a new pinned editor': '按名称查找本文件中的着色器节点组，在新的独立编辑器中固定打开',
    'Add a new geometry node group and modifier to the active selected object. Keep existing modifiers': '为所选活动物体添加新的几何节点组和修改器，保留既有修改器',
    'No node groups in this file': '当前文件中没有节点组',
    'No geometry modifier groups in this file': '当前文件中没有可用的几何节点修改器组',
    'No shader node groups in this file': '当前文件中没有着色器节点组',
    'Node group or source changed. Reopen the browser.': '节点组或来源已改变，请重新打开浏览器。',
    'Select an editable local object that supports Geometry Nodes in Object Mode': '请在物体模式选择支持几何节点、可编辑的本地物体',
    'Stop playback and finish other operations first': '请先停止播放并结束其它操作',
    'Review local Alembic and USD archives used in this view layer. Request a reload without changing paths': '列出当前视图层使用的本地 Alembic 和 USD 归档，请求重新加载并保留原路径',
    'Review selected meshes. Detach cache sources in viewports and renders, keeping files and modifiers': '列出所选网格。视区与渲染同时解除缓存，保留文件和修改器',
    'Choose active or selected meshes and the cache modifier types to detach': '选择活动网格或所选网格，并指定要解除的缓存类型',
    'External archive refresh is unavailable in this build': '当前构建不支持刷新外部归档',
    'No cache file data-blocks': '没有缓存文件数据块',
    'Select a mesh with an assigned cache modifier': '请选择已指定缓存文件的网格',
    'Cache source is unavailable': '缓存来源不可用',
    'PC2 sampling is already running': '正在采样 PC2',
    'Select only one visible editable local mesh in Object Mode': '请在物体模式仅选择一个可见、可编辑的本地网格',
    'Use a mesh with only point-order-preserving deform modifiers': '请选择只有保留顶点顺序的变形修改器的网格',
    'Use one assigned PC2 Mesh Cache without animation or topology modifiers': '请选择只有一个已指定 PC2 的网格缓存修改器，且不含动画和拓扑修改器的物体',
    'Sample the playback range on one mesh in local space. Only a new PC2 file can be created': '在播放范围内按网格局部坐标采样，只能创建新 PC2 文件',
    'Choose the integer frame range for a new local-space PC2 cache': '设置新局部空间 PC2 缓存的整帧范围',
    'Choose an existing PC2 for the selected mesh cache. Both files stay unchanged': '为网格缓存重新指定已有 PC2，两份磁盘文件都不改写',
    'Choose whether to align cache timing with the PC2 header': '选择是否按 PC2 文件头设置起始帧和采样间隔',
    'Select visible, selectable solid meshes': '请选择可见、允许选择且以实体显示的网格',
    'Select solid meshes in a Solid viewport using Material color': '请在使用材质颜色的实体视区选择实体网格',
    'Use the Solid viewport with Material color where mesh previews are active': '返回已启用网格预览且颜色设为材质的实体视区',
    'Choose one local mesh with relative shape keys and one simple armature binding': '请选择有相对形态键且只有一个简单骨架绑定的本地网格',
    'Use object RGB in place of material RGB in this Solid view only': '只在当前实体视图中用物体色预览网格，材质保持不变',
    'Restore material colors on selected meshes. With no selection restore this entire viewport': '恢复所选网格的材质色。空选时恢复本视区所有网格',
    'Map one bone’s transform-space XYZ Euler rotation channel to an existing relative shape key. May change the current pose immediately.': '将一根骨骼在变换空间的 XYZ 欧拉角单轴映射到已有相对形态键。当前姿态可能立即改变。',
    'Choose start and end angles and shape weights. The driver holds endpoint values outside the range': '设置起止角度和对应形态权重。范围外保持端点权重',
    'Use edge mode on one active trim mesh copy outside isolation': '请退出独立显示，在单个修剪网格副本上切换到边选择模式',
    'Select the trim mask boundary on the mesh copy, not NURBS surface edges': '选择网格副本上修剪遮罩的边界。原生 NURBS 曲面不支持此操作',
    'Read graph statistics and count data-blocks in this view layer without forcing evaluation': '查看当前视图层的依赖图统计和数据块数量，不强制重新求值',
    'Set only the rotation pivot for this selection. Right-click opens the pivot menu': '仅设置当前所选组件的旋转枢轴。右键打开轴心菜单',
    'Set only the scale pivot for this selection. Right-click opens the pivot menu': '仅设置当前所选组件的缩放枢轴。右键打开轴心菜单',
    'Separate rotation and scale pivots require an updated application': '独立旋转和缩放枢轴需要新版程序',
    'Allow picking empties with an enabled rigid body spring constraint and at least one enabled spring axis when Empty picking is enabled': '空物体可拾取时，允许拾取启用了刚体弹簧约束且至少打开一条弹簧轴的空物体',
    'Include marked selection handles in the Playblast copy only.': '仅在拍屏副本中包含已标记的选择手柄。',
    'Use Object Mode, Solid or Wireframe shading and overlays for Playblast handles': '拍屏手柄需要物体模式、实体或线框着色和总叠加',
    'Multiply bone endpoint size on IK chains in this viewport': '在本视图中单独调整 IK 链骨端大小的倍率',
    'Scale direct IK target empties of the active armature in this viewport': '在本视图中缩放活动骨架直接指向的 IK 目标空物体',
    'Use Object Mode or Pose Mode in an updated Maya viewport': '请在新版 Maya 布局三维视图中使用物体或姿态模式',
    'Review selected objects and detach whole transform actions. Keep actions and keys for reassignment': '列出已选物体，解除整个变换动作。保留动作与关键帧，可重新分配',
    'Review transform actions in the current view layer, including unselected objects. Keep keys': '列出本视图层的变换动作，含未选物体。保留关键帧',
    'Review selected actions or only the active selected object': '列出所选物体的动作，或仅列出选中的活动物体',
    'Select objects with an active object action': '请选择带活动动作的物体',
    'No active object actions on selected objects': '所选物体没有活动动作',
    'Review visible selectable objects in this view layer. Unlink from collections and keep data with a fake user. Affects all view layers and rendering in this scene': '查看本视图层可见可选物体，解除集合链接并通过伪用户保留数据。影响本场景所有视图层与渲染',
    'Review all objects in this view layer, including unselected objects. Remove only constant XYZ curves matching stored and evaluated values. Automatic action ranges may shrink': '预览本视图层物体，含未选中项。仅清除与原值及求值结果一致的恒定 XYZ 曲线，动作自动帧范围可能缩短',
    'Activate the material slot of one selected stroke without changing the brush': '启用单条所选笔画的材质槽，不改变笔刷',
    'Apply the active material slot to fully selected strokes. Keep brush, radius and opacity': '将活动材质槽指定给整条选中的笔画，保留笔刷、半径和不透明度',
    'Set scene placement, normal offset, selection filtering and snap points for new strokes. No object is marked': '设置当前场景的新笔画投射方式、法线偏移、选中限制及吸附点，不标记物体',
    'Save a copy of the active brush asset and activate it': '保存当前笔刷资产的副本并激活它',
    'Reload the active brush from its asset library and discard unsaved brush changes': '从资产库重新加载当前笔刷，丢弃未保存的笔刷修改',
    'Choose a Grease Pencil brush asset': '请选择蜡笔笔刷资产',
    'Save as Brush Asset is unavailable': '当前不能另存为笔刷资产',
    'Assets in the current file cannot be reverted': '当前文件中的资产无法还原',
    'The brush has no unsaved changes': '笔刷没有未保存的修改',
    'The brush cannot be reloaded from its asset library': '无法从资产库重新加载这支笔刷',
    'Show direct diffuse and self-emission in this Solid viewport. The preview does not light other objects.': '在当前实体视图中预览直接漫反射和自发光。预览不会照亮其他物体。',
    'Show the selected Studio lighting channel on vertex colors in this Solid viewport. Lights with no energy in that channel can appear black.': '用工作室灯光的所选通道预览顶点色。该通道没有光照能量时可能呈黑色。',
    'Review removal of the active collection asset mark and metadata, keeping its members': '确认清除活动集合的资产标记和元数据，保留集合成员',
    'Review local collection asset marks in this scene, including hidden and excluded collections': '查看本场景中本地集合的资产标记，包括隐藏和排除的集合',
    'Review visible selectable local objects in this layer, including unselected ones. Keep animation': '查看本视图层可见可选的本地物体，含未选中项。只清除缓存，保留动画',
    'Review visible selectable local objects in this layer, including unselected ones. No baking, poses may change': '查看本视图层可见可选的本地物体，含未选中项。清除约束不烘焙，姿态可能改变',
    'Linked, overridden or read-only collection': '链接、库覆盖或只读集合',
    'Shared, instanced or externally referenced collection': '共享、已实例化或被其他数据引用的集合',
    'Contains a collection instance': '包含集合实例',
    'Contains additional asset properties': '带有额外的资产属性',
    'Source or collection assets changed. Reopen the command.': '来源或集合资产已改变，请重新打开命令。',
    'The active collection is not an asset': '活动集合未标记为资产',
    'No local collection assets in this scene': '当前场景没有可列出的集合资产',
    'No collection asset marks were cleared': '未清除任何集合资产标记',
    'Requires an idle Maya 3D Viewport in Object Mode and a local scene': '请在本地场景的 Maya 三维视图中切到物体模式，等待操作结束',
    'Leave isolation, Local View and Local Collections first': '请先退出独立显示、局部视图和局部集合',
    'Source view layer is unavailable': '来源视图层不可用',
    'Use Object Mode in a main Maya viewport with Solid or Wireframe shading': '请在 Maya 主视区的物体模式下使用实体或线框着色',
    'Filter objects by current relationships in this view only. Changing one of these filters refreshes all three groups.': '按当前关系过滤本视区中的物体。切换任一关系开关会刷新三组名单。',
    'Filter objects by current relationships for Playblast only. Changing one of these filters refreshes all three groups.': '按当前关系过滤拍屏中的物体。切换任一关系开关会刷新三组名单。',
    'Select one visible mesh with an enabled Armature modifier and relative shape keys': '请选择一个启用了骨架修改器且含相对形态键的可见网格',
    'Inspect bone inputs and edit existing relative shape weights without changing drivers.': '查看输入骨骼并调整已有相对形态键的权重，保留驱动。',
    'Enable Armatures in Object Types and Bones in Overlays first': '请先开启物体类型中的骨架和叠加中的骨骼',
    'Armature and image empty picking must both be editable in this viewport': '请在允许调整骨架和图像空物体拾取的视区中操作',
    'Activate a visible armature or image empty to disable both picking filters': '请先激活可见骨架或图像空物体，再同时禁止拾取两者',
    'Enable Hair Curves in Playblast first': '请先在拍屏中允许显示毛发曲线',
    'Object Mode with Hair Curves visible. Filter surface-attached hair curves objects without hiding their surface.': '请在物体模式中显示毛发曲线。只过滤附着曲面的毛发曲线物体，保留承载曲面。',
    'Select visible, selectable hair curves objects attached to a mesh surface.': '选择附着在网格曲面上且可见、可选的毛发曲线物体。',
    'Scale bone endpoint spheres in this viewport without editing the armature.': '在当前视区缩放骨骼端点球，不改动骨架数据。',
    'Use Object Mode, Pose Mode or armature Edit Mode in an updated Maya viewport': '请在新版 Maya 视区的物体、姿态或骨架编辑模式中使用',
    'Choose a nonempty local collection that is not already an asset': '请选择尚未登记为资产的非空本地集合',
    'Load a collection asset and choose a writable destination with Empties visible': '请载入集合资产，选择可写的目标集合并显示空物体',
    'Place a loaded collection asset at the 3D Cursor in the active collection.': '在活动集合的 3D 游标位置放置已载入集合资产的实例。',
    'Register a local collection as an asset without moving its members.': '将本地集合登记为资产，保留所有成员的原位置。',
    'Optionally enter a description and author when marking this collection as an asset.': '登记集合资产时可填写描述和作者。',
    'Source or collection changed. Reopen the command.': '来源或集合已变化，请重新打开命令。',
    'Choose a nonempty collection without nested instances or missing data': '请选择不含嵌套实例且数据完整的非空集合',
    'Choose a visible local destination outside assets and instances': '请选择不属于资产或实例的可见本地目标集合',
    'The destination cannot be the definition or one of its children': '目标不能是定义集合本身或其子集合',
    'Open layer, material and drawing tools for the active Grease Pencil object': '打开活动蜡笔物体的图层、材质与绘画工具',
    'Organize stereo cameras in a separate collection without changing scene links or compositing': '在独立集合中管理立体摄影机，保留场景链接和合成设置',
    'Open a copy of this camera view for one eye without changing the source viewport': '复制当前摄影机视区以预览单眼效果，保留原视区',
    'Use an unlocked, single 3D Viewport outside Local View and Rendered shading': '请使用未锁定的单个三维视区，并退出局部视图与渲染着色',
    'Look through a perspective or orthographic camera in the current view layer': '请在当前视图层中通过透视或正交摄影机查看',
    'Current view layer only. Whole hair curves objects with a mesh surface. Keep the surface and unattached curves unchanged.': '仅影响当前视图层中整件附着曲面的毛发曲线物体。保留承载网格与未附着曲线。',
    'Current view layer only. Whole hair curves objects with a mesh surface. Keep the surface and unattached curves unchanged. Confirm the list, including manually hidden objects.': '仅影响当前视图层中整件附着曲面的毛发曲线物体。保留承载网格与未附着曲线。请确认名单，其中可能包含手动隐藏的物体。',
    'Select editable objects or visible bones on one pose armature': '请选择可编辑物体，或在一个姿态骨架上选择可见骨骼',
    'Use local editable objects in one scene and writable local actions': '仅支持同一场景中可编辑的本地物体和可写的本地动作',
    'Use Replace blending at full influence without NLA tracks or Tweak Mode': '请使用完全影响的替换混合，不支持非线性动画轨道或微调模式',
    'Use start 0 or later and end 1 to 300000, at or after start': '起始帧须不小于 0。结束帧须在 1 到 300000 间，且不早于起始帧',
    'Enable Global Undo before baking': '请先启用全局撤销再烘焙',
    'Confirm baking selected visual transforms to new actions without clearing parents or constraints': '确认将选中项的可视变换烘焙到新动作，并保留父级和约束',
    'Choose a range and frame step for baking selected visual transforms': '选择烘焙选中项可视变换的帧范围与步长',
    'Make a visible Grease Pencil object active': '请激活一个可见的蜡笔物体',
    'Show adjacent Grease Pencil frames in this viewport. Layer and material settings still apply.': '在当前视区显示蜡笔相邻帧。保留图层和材质限制。',
    'Enable Grease Pencil in Playblast, show onion skins in Solid or Material Preview and exit multi-frame editing': '请在拍屏中允许蜡笔，在实体或材质预览中开启洋葱皮，并退出多帧编辑',
    'Edit onion skinning in this viewport and on the active Grease Pencil object and layer': '调整当前视区、活动蜡笔物体和图层的洋葱皮设置',
    'Current view layer only. Whole objects with emitter particle systems, excluding hair-only objects. Simulation and render settings stay unchanged. Confirm the list, including manually hidden objects.': '仅影响当前视图层。影响整个粒子发射物体，不含仅带毛发系统的物体。保留模拟与渲染设置。请确认清单，可能包含手动隐藏的物体。',
    'Current view layer only. Whole objects with emitter particle systems, excluding hair-only objects. Simulation and render settings stay unchanged.': '仅影响当前视图层。影响整个粒子发射物体，不含仅带毛发系统的物体。保留模拟与渲染设置。',
    'Current view layer only. Whole constraint objects only. Connected bodies, simulation and render settings stay unchanged. Confirm the list, including manually hidden objects.': '仅影响当前视图层。只处理约束物体，保留关联刚体、模拟与渲染设置。请确认清单，可能包含手动隐藏的物体。',
    'Current view layer only. Whole constraint objects only. Connected bodies, simulation and render settings stay unchanged.': '仅影响当前视图层。只处理约束物体，保留关联刚体、模拟与渲染设置。',
    'After turning off the preview mirror, keep the current display, show only the original, or show both the original and wire preview. Keep the mesh and modifier.': '关闭预览镜像后可保持当前显示、仅显示原件或同时显示原件与线框预览。保留网格和修改器。',
    'Hide Grease Pencil objects and speakers if both types are enabled. Otherwise show both in this viewport. Annotations stay unchanged.': '蜡笔物体和扬声器均开启时一并隐藏，否则在当前视区中显示两者。保留批注设置。',
    'Allow an existing edit overlay in Playblast. Never turn on hidden labels or controls.': '拍屏时保留当前编辑叠加，不会开启已隐藏的标注或控制点。',
    'Enable surfaces in Playblast and show these controls in Surface Edit Mode first': '请先允许拍屏显示曲面，并在曲面编辑模式下显示对应控制元素',
    'Enable meshes in Playblast and show measurements and text in Mesh Edit Mode first': '请先允许拍屏显示网格，并在网格编辑模式下开启文字和测量值',
    'Limit the selected keys to a time range': '限定所选关键帧的时间范围',
    'Choose a start frame and paste without replacing existing keys': '指定起始帧，不覆盖已有关键帧',
    'Choosing a paste frame requires an updated application': '需使用支持指定粘贴帧的版本',
    'Copy one matching axis in the Graph Editor': '请在曲线编辑器复制对应轴的单个通道',
    'No matching material slot is available': '没有可明确匹配的材质槽',
    'No material is assigned to this mesh': '此网格尚未指定材质',
    'Match the selected handle to its opposite or average both at a selected anchor. Keep lengths equal during subsequent transforms.': '选中单侧手柄时匹配另一侧长度，选中锚点时取两侧平均值。后续拖动保持等长。',
    'Remove the equal-length lock without moving handles or changing their type.': '解除等长锁，保留手柄位置和类型。',
    'Select an interior or cyclic anchor with two free or two aligned handles on one local static curve': '在本地静态曲线上选择内部或循环锚点，两侧手柄须同为自由或同为对齐',
    'Select an anchor or handle with an equal-length lock': '选择已锁定等长的锚点或手柄',
    'Match the selected handle to its opposite or average both at selected anchors': '选中单侧手柄时匹配对侧长度，选中锚点时取平均长度',
    'Allow unequal handle lengths without moving the selected anchors or handles': '允许切线独立调整长度，保持锚点与手柄位置不变',
    'Preview a shortcut for this row on the visual keyboard. Only Apply changes the binding.': '在可视键盘上试选当前行的快捷键。点击应用后才会改变绑定。',
    'Assign and enable this row only. Other shortcuts stay unchanged.': '只分配并启用当前行，保留其它快捷键。',
    'Discard this proposed shortcut': '放弃本次试选的快捷键',
    'Preview a shortcut without changing the current binding': '预览快捷键，保留当前绑定',
    'This binding changed. Select the row again.': '当前绑定已变化，请重新选择这一行。',
    'Use the native row to assign this type of input': '此类输入请用原生键位行分配',
    'Cannot check this shortcut. Use the native keymap row.': '无法判断快捷键占用，请用原生键位行设置。',
    'Could not restore this cut point': '当前切割点无法还原，已保留原笔画',
    'Keep the previous step mode while disabled': '关闭并记住上次步进模式',
    'Snap increments from the initial value': '从起始值开始，按步长变化',
    'Snap to multiples of the step size': '吸附到步长的整数倍',
    'Toggle the last step mode in this view. Starts in Relative mode. Set mode and size in Tool Settings. Status line snap targets take priority.': '在当前视区开关上次的步进模式，首次为相对。可在工具设置中调整模式和步长。状态行吸附目标优先。',
    'Step Snap is unavailable in this view.': '当前视区不支持步进吸附。',
    'Distance increment for this viewport': '当前视区的移动步长',
    'Rotation increment for this viewport': '当前视区的旋转步长',
    'Scale factor increment for this viewport': '当前视区的缩放倍率步长',
    'Step snapping mode for Move in this viewport': '当前视区的移动步进吸附模式',
    'Enable or disable the last Move step mode': '开关上次使用的移动步进模式',
    'Step snapping mode for Rotate in this viewport': '当前视区的旋转步进吸附模式',
    'Enable or disable the last Rotate step mode': '开关上次使用的旋转步进模式',
    'Step snapping mode for Scale in this viewport': '当前视区的缩放步进吸附模式',
    'Enable or disable the last Scale step mode': '开关上次使用的缩放步进模式',
    'Move in Object or Mesh Edit Mode to the midpoint between the front and back surfaces of the nearest mesh under the pointer. Single sheets are not targets. Hold X/C/V to override. Takes priority over J and Live. Click again to clear.': '仅在物体模式或网格编辑下普通移动时，吸附到鼠标射线上最近网格的前后表面中点。单层无厚度不命中。按住 X/C/V 临时覆盖，优先于 J 和激活参考曲面，再次单击解除。',
    'For this view. Click again to clear. Held snap keys take priority during a drag': '仅影响当前视图。再次单击解除，拖动时优先使用按住的吸附键',
    'Requires a Maya 3D View in Object or Mesh Edit Mode.': '需要 Maya 三维视图中的物体模式或网格编辑模式。',
    'This version does not support per-view snap targets.': '当前版本不支持独立视图吸附目标。',
    'Requires the Maya layout and keymap.': '需要 Maya 布局和键图。',
    'This tool is available in the Maya layout.': '此工具仅在 Maya 布局中可用。',
    'Use an idle Maya mesh view with overlays, outside isolation and clipping': '请在空闲的 Maya 网格视图中开启叠加显示，退出独立显示和裁剪',
    'Select one editable local single-user mesh or edit only eligible meshes together': '请单选本地单用户可编辑网格，或仅同时编辑符合条件的网格',
    'Each mesh needs visible faces and one active Subdivision Surface with Edit Mode and On Cage enabled': '每个网格须有可见面，且仅有一个启用编辑模式与笼上显示的细分曲面修改器',
    'Pick original cage vertices on the subdivision preview. Generated vertices are not selectable.': '拾取细分预览上的原笼顶点。细分生成的顶点不可选',
    'Subdivision cage picking requires meshes without shape keys': '细分笼拾取不支持带形态键的网格',
    'Scene Simplify disables viewport subdivision': '场景简化已禁用视区细分',
    'Show weights before and during transforms. The default ramp goes from yellow through orange to red.': '变换前和变换中显示权重。默认色带由黄经橙过渡到红。',
    'Tap to toggle proportional editing, left-drag to adjust the radius, or middle-drag from zero': '轻按切换软选择，左键拖动调整当前半径，中键拖动从零调整',
    'Shape the influence of the selection from its center to the edge': '编辑选区中心至边缘的影响权重',
    'Map soft selection weights to feedback colors': '设置软选择权重的显示颜色',
    'Global falloff requires Mesh Edit Mode.': '全局衰减需要网格编辑模式。',
    'Use the Maya layout and enable Global Undo to use global falloff.': '请使用 Maya 布局并开启全局撤销，再使用全局衰减。',
    'Move, Rotate and Scale can also affect visible, selectable local meshes outside Edit Mode in this view. Requires single-user meshes without shape keys or modifiers.': '移动、旋转和缩放也能影响本视区可见、可选且不在编辑模式的本地网格。仅限无形态键和修改器的单用户网格。',
    'Edit meshes in the 3D Viewport for soft selection feedback.': '请在 3D 视图编辑网格以显示软选择权重。',
    'Use opaque Solid shading and independent edit meshes without modifiers, up to 200,000 vertices in total.': '请使用不透明实体视图。各编辑网格须独立，且无修改器，合计不超过 20 万顶点。',
    'Show proportional weights during transforms. Blue is low, yellow is half and red is full weight.': '变换中显示软选择权重。蓝色为低，黄色为一半，红色为最高。',
    'Global falloff requires Global Undo': '全局衰减需要开启全局撤销',
    'Extend tool drags to nearby vertices of visible, selectable static meshes': '拖动变换工具时也影响可见、可选静态网格中的邻近顶点',
    'Select unoccluded mesh components without changing X-Ray': '仅选择无遮挡的网格组件，保持透显设置不变',
    'Pick visible mesh components only. The viewport shading stays unchanged.': '仅选择可见的网格组件，保持视图着色不变。',
    'Select through in Wireframe and X-Ray, visible only otherwise. Turn off to follow the viewport.': '线框和透显时穿透选择，其余情况仅选择可见组件。关闭后跟随视图。',
    'Drag across mesh components to select them. Turn off to draw a selection box.': '沿拖动路径选择网格组件。关闭后使用框选。',
    'Use Solid, Wireframe or Material Preview with overlays and at least one mesh selection mode.': '请在实体、线框或材质预览中开启叠加层，并至少选择一种网格组件类型。',
    'Depth for mesh selection gestures in this view': '此视图网格选择手势的遮挡规则',
    'Select mesh components along a left-drag path instead of a rectangle': '按住左键拖动，选择路径上的网格组件',
    "Use Blender's current X-Ray setting": '跟随 Blender 当前透显设置',
    'Include occluded mesh components without changing X-Ray': '包含被遮挡的网格组件，保持透显设置不变',
    'Select through in Wireframe and X-Ray, visible only otherwise': '在线框和透显时穿透选择，其余情况仅选择可见组件',
    'Use a shared default tool with gizmos enabled or a visible last mesh primitive editor': '请为所选对象指定相同的默认工具并启用操纵器，或在基本体创建后使用视图内编辑器',
    'Connect the current selection and return to the Select Tool': '连接当前选择，再返回选择工具',
    'Offset projected points along the live mesh normal in world space': '沿活动参考曲面的世界空间法线移动投射点',
    'Allow projection on the back side of a live face': '允许投射到活动参考曲面的背面',
    'Choose a vertex path or adjust slide, segments and pinch on a quad strip.': '选择顶点路径，或调整四边面带上的滑移、分段与收拢。',
    'Select vertices, an edge or a quad strip. Middle-drag to adjust, Enter to connect.': '选择顶点、一条边或四边面带。中键拖动调整，按 Enter 连接。',
    'Click an open edge, add corners or boundary edges, then press Enter to append a face': '单击开放边，再添加角点或边界边，按 Enter 附加新面',
    'Append source changed. Start again on an open edge.': '来源已改变。请重新单击开放边。',
    'Choose a visible drawing plane or turn off Keep New Faces Planar': '请选择可见的绘制平面，或关闭“保持新面共面”',
    'This corner is already in the outline': '此角点已在轮廓中',
    'Undo the last corner before adding another': '请先撤回上一步再添加角点',
    'Use Poly Build for this mesh or view': '当前网格或视图请使用多边形构建',
    'Enable overlays to see open edges': '请启用叠加层以显示开放边',
    'Place a new corner before editing': '请先放置一个新角点再编辑',
    'Pick a new corner to edit': '请单击本次新加的角点进行编辑',
    'Add at least one more corner': '请至少再添加一个角点',
    'Append stopped during editing. Use Undo to restore the mesh.': '附加操作中断，请撤销以还原网格。',
    'Use a simple polygon without repeated points, crossings or collapsed edges': '请使用无重合点、自交和退化边的简单轮廓',
    'Use visible boundary vertices and start on an open edge': '从一条开放边开始，使用可见边界上的顶点',
    'Follow each shared edge opposite to its existing face': '共用边上的方向必须与原有面相反',
    'The append boundary changed': '要附加的边界已变化',
    'Use 3 to 256 corners, 1 to 64 divisions and at most 2048 final corners': '轮廓需 3 至 256 个角点，每边 1 至 64 段，最多生成 2048 个角点',
    'This face already exists': '该面已存在',
    'Keep the corners coplanar or disable Keep New Faces Planar': '请让角点共面，或关闭“保持新面共面”',
    'Invalid append material slot': '附加面的材质槽无效',
    'Unknown append UV mode': '附加面的 UV 模式未知',
    'Could not append the polygon': '无法附加多边形',
    'Reduce divisions or draw fewer corners (2048 maximum)': '请降低划分数或减少角点，最终不得超过 2048 个角点',
    'Cannot normalize this outline. Choose Unitize or None': '无法归一化该轮廓，请使用单位化或无',
    'Overlapping division points. Reduce divisions': '等分点重合，请降低划分数',
    'Cannot create the polygon UV map': '无法为多边形创建 UV 映射',
    'Resize quad strips away from the mesh': '请在网格外调整四边带宽度',
    'Use a static mesh for move snapping or a complex mesh for Quad Draw only. Click again to clear': '静态网格可供移动吸附和四边形绘制。复杂网格仅用于四边形绘制。再次单击可取消激活',
    'Use this mesh for Quad Draw. Static meshes also support move snapping. Click again to clear.': '将此网格用于四边形绘制。静态网格还支持移动吸附。再次单击可取消激活。',
    'Restore or clear the unavailable Quad Draw reference first': '请先恢复或取消不可用的四边形绘制参考曲面',
    'Select only the Live surface for a new mesh, or one separate target mesh': '单选活动参考曲面即可新建网格，也可单独选择一个目标网格',
    'Quad Draw on a Live surface requires a visible writable collection and no other selection': '请仅选择活动参考曲面，并确保当前集合可写、可见',
    'The Quad Draw reference or selection changed': '四边形绘制的参考曲面或选择已变化',
    'Cannot restore the Quad Draw reference selection': '无法恢复参考曲面的选中状态',
    'The Live surface cannot be the Quad Draw target': '不能直接编辑四边形绘制的参考曲面',
    'Quad Draw requires one editable local mesh with single-user data and no shape keys': '四边形绘制需要一个可编辑、数据单用户且无形态键的本地网格',
    'Append to Polygon uses Blender Poly Build': '附加到多边形使用 Blender 原生多边形构建',
    'Start Quad Draw on a new empty mesh': '在新建的空网格上启用四边形绘制',
    'Start Quad Draw on a new empty mesh and show Tool Settings': '在新建的空网格上启用四边形绘制并显示工具设置',
    'Extend one open edge': '扩展一条开放边',
    'Extend a run of open edges up to the next corner': '沿连续开放边扩展至下一个拐角',
    'Extend the connected border': '扩展相连的整条边界',
    'Lock the opposite group on the first brush contact': '根据首次落笔位置锁定另一类顶点',
    'Keep borders fixed': '保持边界固定',
    'Relax along a single connected border': '仅沿一条连续边界松弛',
    'Relax interior and border vertices': '同时松弛内部和边界顶点',
    'Remove only isolated dots still tracked in this editing session': '只清除本次编辑中仍可确认归属的独立落点',
    'Edit effector collections and field weights on existing cloth, soft body, fluid domain or particle systems': '编辑活动物体现有布料、软体、流体域或粒子系统的效应器集合与力场权重',
    'Edit one modifier mask and its inversion without changing vertex weights': '编辑单个修改器的顶点组遮罩与反转设置，保留原有权重',
    'Edit scene keying sets and their data paths without inserting keyframes': '编辑场景插帧集与通道路径，不插入关键帧',
    'Edit passes on the current view layer using the active render engine': '使用当前渲染引擎编辑活动视图层的渲染通道',
    'Use View Layer Properties for this render engine': '请在视图层属性中设置此引擎的渲染通道',
    'Stop rendering before editing passes': '请先停止渲染，再编辑通道',
    'Use an editable local scene': '请使用可编辑的本地场景',
    'Stop playback and rendering first': '请先停止播放和渲染',
    'Select an editable local active object in Object Mode': '请在物体模式选中可编辑的本地活动物体',
    'No supported field weights on the active object for this engine': '当前引擎下，活动物体没有可用的力场权重',
    'Select a visible editable local mesh with vertex groups in Object Mode': '请在物体模式选择带顶点组、可见且可编辑的本地网格',
    'Use a mesh with an existing deformation modifier that supports a vertex group mask': '请选择已有形变修改器且支持顶点组遮罩的网格',
    'Stop playback and rendering and enable global undo': '请停止播放和渲染，并开启全局撤销',
    'Object Mode. Filter legacy emitter particle markers only. Keep emitters, hair and instances.': '物体模式下只过滤旧式发射粒子标记，保留发射器、毛发和实例。',
    'Object Mode. Filter particle instances only. Keep the original objects and emitters.': '物体模式下只过滤粒子实例，保留原始物体和发射器。',
    'Playblast overlay overrides require an updated application': '拍屏叠加覆盖需要更新应用',
    'Enable overlays in the source viewport first': '请先开启源视口的叠加显示',
    'Allow this overlay in Playblast without changing the source viewport.': '允许在拍屏中显示此叠加项，源视口保持不变。',
    'Playblast display only. Object, collection and overlay visibility still applies.': '仅影响拍屏显示，物体、集合及叠加显示限制仍然生效。',
    'Playblast Frame HUD requires an updated application': '拍屏帧号和时间码需要更新应用',
    'Turn off Stamp Output before adding frame numbers to Playblast': '请先关闭原生图像戳，再向拍屏添加帧号',
    'Burn the frame number and timecode into the Playblast output copy.': '将帧号和时间码写入拍屏输出副本。',
    'Show and pick ordinary meshes by their box edges in this viewport. Click again to return to Solid. Instances and special displays keep their current appearance.': '在当前视区用包围盒显示普通网格，点盒边可选中。再点返回实体着色。实例和特殊显示对象保持原样。',
    'Use Object Mode in a single Maya viewport outside Local View': '请在物体模式中使用单个 Maya 视区并退出局部视图',
    'Use Solid shading with overlays on and X-Ray and Viewer off': '请使用实体着色并显示叠加层，关闭透显并退出查看器预览',
    'Use an active 3D viewport': '请在当前 3D 视区中操作',
    'Draw and pick eligible meshes by box edges in this viewport': '在当前视区通过包围盒边线显示并拾取适用网格',
    'Preview depth fog on solid surfaces in this viewport. The world, overlays and final render stay unchanged.': '在此视区的实体表面预览深度雾，世界环境、叠加层与最终渲染保持原状。',
    'Adjust fog falloff, color and maximum opacity in this viewport.': '调整此视区的雾衰减、颜色和最大不透明度。',
    'Flip back face normals on opaque meshes for Studio lighting in this viewport. Keep back faces visible.': '为此视区的不透明网格背面翻转照明法线。使用摄影棚灯光，保留背面可见性。',
    'Use a 3D viewport with the Maya layout and keymap': '请在使用 Maya 布局和快捷键的 3D 视区操作',
    'Hardware fog is unavailable in this viewport': '此视区无法使用硬件雾',
    'Use Solid shading in this viewport': '请将此视区切换为实体着色',
    'Use Solid shading with Studio lighting': '请使用实体着色和摄影棚灯光',
    'Turn off Backface Culling and X-Ray to preview back face lighting': '请先关闭背面剔除和透显，再预览背面照明',
    'Jump to a camera segment in the playback range. This changes the scene frame and can switch the render camera.': '跳到播放范围内一个镜头的起点。此操作会改变当前帧，可能切换场景渲染摄影机。',
    'Follow the scene camera in this viewport first': '先让当前视区跟随场景摄影机',
    'Use an idle editable scene without time remapping': '请先停止播放或渲染，并使用未开启时间重映射的可编辑场景',
    'Follow camera cuts in this viewport. Turn off to restore the previous view or keep the current camera here.': '此视区跟随场景摄影机切镜。关闭后返回原视角，无法恢复时固定当前摄影机。',
    'Use a single unlocked 3D viewport in Object Mode with the Maya layout and keymap': '请在 Maya 布局和键位的物体模式下使用未锁定的单个 3D 视区',
    'Use a scene camera visible in this viewport': '请选择在此视区可见的场景摄影机',
    'Use a local camera visible in this viewport': '请使用在此视区可见的局部摄影机',
    'Wait for the viewport to synchronize with the scene camera': '请等待此视区与场景摄影机同步',
    'Mark the fixed roll pivot at the center of this viewport without changing the camera.': '标出当前视区中心的固定滚转轴心，不改变相机。',
    'Select an edge between two visible rows of quads': '请选择位于两排可见四边面之间的边',
    'Offset the existing selection with native edge slide': '使用原生边滑移偏移当前选区',
    'Offset on a click without dragging': '单击且未拖动时使用的偏移比例',
    'Set sharpness only on newly inserted loop edges': '仅调整本次新增循环边的软硬',
    'Follow the same proportion along the edge ring': '沿整个边环保持相同分割比例',
    'Measure from the reference side in local mesh units': '按网格局部长度从参考侧测量',
    'Space the loops evenly between the original edges': '在原有边之间均匀插入循环边',
    'Use the native loop cut followed by edge slide': '使用原生环切，随后滑移边',
    'Position from the first endpoint of the picked edge': '从拾取边的第一端点起算位置',
    'Match the curvature of the surrounding quads': '匹配周围四边面的曲率',
    'The loop was inserted without edge flow': '已插入循环边，此处未套用边流',
    'Reduce the loop count or use Loop Cut and Slide': '请减少环数或使用环切并滑移',
    'Choose a simple edge ring or use Loop Cut and Slide': '请选取方向明确的边环或使用环切并滑移',
    'Show 12 proportional fields in this viewport. Field 12 matches the output resolution gate.': '在当前视区显示 12 档等比例区域图。第 12 档与输出分辨率框重合。',
    'Mark the optical axis in this viewport, accounting for camera lens shift.': '在当前视区标出光轴参考点，计入镜头移轴。',
    'Use a perspective or orthographic camera view in a Maya layout': '需要在 Maya 布局中使用透视或正交摄影机视图',
    'This viewport guide is unavailable': '当前视区无法使用此辅助线',
    'Camera guides require single-view output': '此摄影机辅助线需使用单视图输出',
    'Show the 12-field animation chart in this viewport': '在当前视区显示 12 档动画区域图',
    'Show the optical axis reference point in this viewport': '在当前视区显示光轴参考点',
    'Shift-click or Shift-drag value fields for a range. Ctrl-Shift adds or removes fields. Type in a selected field to set the group': 'Shift 单击或拖过数值框连选，Ctrl＋Shift 增减。在选中的框内输入可同时修改整组',
    'Enter a number or use +=, -=, *=, /= for each value. Alt-click edits the active object only': '输入数值，或用 +=、-=、*=、/= 分别调整。Alt 单击只改活动物体',
    'Show the main shelf before adding an item.': '请先显示主工具架。',
    'Only the main command can be added to the shelf.': '只能将菜单正文命令添加到工具架。',
    'This menu item cannot be added to the shelf.': '无法将此菜单项添加到工具架。',
    'Could not open the detached menu.': '无法打开分离菜单。',
    'Open a 3D view in the main AxisMeld window.': '请在 AxisMeld 主窗口中打开三维视窗。',
    'Finish the current action in the source view first.': '请先结束来源视窗中的当前操作。',
    'The sculpt brush could not be activated.': '无法激活雕刻笔刷。',
    'Blender constant interpolation holds the current value, not the next value.': 'Blender 的恒定插值保持当前值，无法提前保持下一个键的值。',
    'Blender has no separate Maya Plateau outgoing tangent.': 'Blender 没有对应 Maya 平台切线的独立出切线。',
    'Select editable object transform keys in the Graph Editor or at the current frame in the 3D View.': '在曲线图表选中物体变换键，或在三维视窗选中当前帧有变换键的物体。',
    'Use local unshared transform curves without drivers, NLA, modifiers or time remapping.': '请选择未共享的本地变换曲线，且不含驱动、非线性动画、修改器或时间重映射。',
    'Limit the selection to 64 objects and 131072 keys.': '请选择不超过 64 个物体和 131072 个键。',
    'Stop playback and rendering and enable Global Undo.': '请停止播放与渲染并开启全局撤销。',
    'The eligible keys already use this setting.': '可编辑的键已使用该设置。',
    'Some keys could not be restored. Undo this operation.': '部分键未能恢复，请撤销本次操作。',
    'Could not edit the selected keys. No changes were kept.': '无法编辑所选关键帧，已恢复原状态。',
    'Use Object Mode in a 3D View or Graph Editor at a whole frame with playback stopped': '请在物体模式下停止播放，定位到整数帧，在三维视窗或曲线图表中操作',
    'Use local, unshared actions without NLA tracks, blending or time remapping': '请选择未共享的本地动作，且不含非线性动画轨道、混合或时间重映射',
    'Use editable location, Euler rotation or scale curves without drivers, locks or modifiers': '请选择可编辑的位移、欧拉旋转或缩放曲线，且不含驱动、锁定或修改器',
    'Limit the scope to 256 curves and 50000 keys': '范围不能超过 256 条曲线和 50000 个键',
    'Select visible transform keys or use selected objects keyed at the current frame': '请选择可见的变换键，或选择当前帧已有变换键的物体',
    'Copy keys in this menu and target the same objects, actions and channels': '先从本菜单复制键，再选择原物体、动作和通道粘贴',
    'Key data changed or could not be read': '关键帧已改变或无法读取',
    'Select key centers instead of isolated handles': '请选中关键帧中心，不能只选手柄',
    'Choose an empty destination interval without overlapping keys': '请选择无关键帧重叠的空白区间',
    'Select all keys from the current frame onward on each affected curve': '请在每条要修改的曲线上选中当前帧及之后的全部键',
    'Keep at least one key on each edited curve': '每条曲线至少保留一个键',
    'No keys at or after the current frame': '当前帧和之后均无关键帧',
    'Enable Global Undo to edit keys': '请先启用全局撤销再编辑关键帧',
    'Keys would overlap, cross or exceed the supported frame range': '关键帧将重叠、交叉或超出允许的帧范围',
    'Incomplete recovery. Use Undo.': '未能完整恢复，请撤销本次操作。',
    'Key selection changed. Open the menu again.': '选中的关键帧已改变，请重新打开菜单。',
    'Cannot safely split the selected curves': '无法在保持曲线形状的情况下插入关键帧。',
    'Hold and middle-click to split selected curves at the pointer time without moving the playhead': '按住快捷键并单击中键，在指针时间处为所选曲线保形插键，保持播放头位置。',
    'Use a Maya 3D View in Object Mode with playback stopped and Global Undo enabled': '在 Maya 布局的物体模式下停止播放，并启用全局撤销。',
    'Select a visible mesh with a Displace modifier': '请选择带有位移修改器的可见网格。',
    'Use local editable meshes in one scene without animated Displace visibility or NLA tracks': '请选择仅在当前场景中使用的本地可编辑网格。位移显示不能受动画或驱动控制，物体不能含非线性动画轨道。',
    'Invert each selected mesh Displace viewport switch. Saved on the object. Rendering is unchanged.': '逐个切换所选网格位移修改器的视口显示。设置随物体保存，渲染开关保持不变。',
    'Step to visible vertices, adjacent edge loops or rings, or parallel face loops': '移动选择至可见的相邻顶点、相邻循环边或边环，或平行的面循环。',
    'Move the vertex selection to adjacent visible points in the view direction': '沿当前视图方向将顶点选择移到可见的相邻点。',
    'Move the selection one step along a curve, surface or lattice parameter axis': '沿曲线、曲面或晶格的参数轴移动一格选择。',
    'Collapse selected nodes without changing their socket display choices': '折叠选定节点，保留各插口的显示设置',
    'Expand selected nodes and hide their unused sockets': '展开选定节点并隐藏未连接的插口',
    'Expand selected nodes and show all available sockets': '展开选定节点并显示所有可用插口',
    'Extend selection through all upstream links in this node tree': '将选择扩展到当前节点树的所有上游节点',
    'Extend selection through all downstream links in this node tree': '将选择扩展到当前节点树的所有下游节点',
    'Select all upstream and downstream nodes from the original selection': '从原选区出发选择所有上游和下游节点',
    'Make links using Blender socket matching without replacing existing links': '按 Blender 的插口匹配规则建立连接，保留已有连线',
    'Cycle through all non-void render slots': '循环切换有内容的渲染槽',
    'Select at least one edge': '至少选择一条边',
    'Select mesh components': '请选择网格组件',
    'Hold the assigned key and drag with the left mouse button to choose a direction.': '按住已分配的快捷键并用鼠标左键拖动，松开左键选取方向。',
    'Invalid personal marking menu request': '个人标记菜单请求无效。',
    'Select local meshes with an active managed preview': '请选择本次会话已开启预览的本地网格',
    'Select local meshes without other modifiers within the preview limit': '请选择不含其他修改器且未超出预览上限的本地网格',
    'Enable overlays and select meshes that can display their original cages': '请开启叠加层并选择可显示原始线笼的网格',
    'Select up to 256 interior edges or separate interior vertices without shared faces': '请选择最多 256 条内边或互不共面的内部顶点，每个面只涉及一个选中元素',
    'Select visible faces on one local single-user mesh with data-linked slots': '请选择单用户本地网格中的可见面，并使用数据关联材质槽',
    'Step one existing session preview between the control hull and level 3 in all views. No new modifier or render change.': '在所有视图中逐级切换现有预览，可选控制笼至三级。不新建修改器或改变渲染。',
    'Choose a new material for selected meshes or selected faces.': '为选中的网格或选中的面选择新材质。',
    'Turn off Enter Edit Mode on Add to repeat a torus at the pointer': '请关闭“新建物体时进入编辑模式”后再在指针处重复圆环',
    'Use a Maya 3D View in Object Mode with playback stopped': '请在 Maya 界面三维视区中切到物体模式并停止播放',
    'Open one Graph Editor or Dope Sheet in this window': '请在当前窗口打开一个曲线编辑器或摄影表',
    'Use one selected object with an unshared editable action, no NLA tracks and Global Undo': '请只选择一个使用独立可编辑动作的物体，不含 NLA 轨道，并启用全局撤销',
    'Select keys at one time on selected editable channels of the active object': '请在活动物体的可编辑通道上选中同一时刻的关键帧',
    'No more keyframes to jump to in this direction': '此方向已无其他关键帧',
    'Filter the Graph Editor or Dope Sheet to fewer channels and keys': '请先在曲线编辑器或摄影表中减少显示的通道和关键帧',
    'The last undoable action must be a supported mesh primitive creation': '请先创建一个受支持的网格基本体，再用此快捷键重复创建',
    'Point at the live mesh or at the grid in the viewport': '请将鼠标指向视区中的吸附目标网格或栅格',
    'Use a Maya main window with one bottom timeline and a visible header': '需要 Maya 主窗口中唯一的底部时间轴和可见标题栏',
    'Stop playback and rendering and use Object Mode in a local scene': '请停止播放和渲染，在本地场景中使用物体模式',
    'Add a timeline marker first': '请先添加时间标记',
    'Hide or restore mesh measurements. Start with edge length and face area. Requires overlays and text in Edit Mode outside face isolation.': '隐藏或恢复网格测量值，首次显示边长和面面积。请在网格编辑模式下退出面独显，开启叠加层及文字。',
    'Choose an editable material, Geometry Nodes modifier or compositor effect. Keep pinned editors.': '需要可编辑的材质、几何节点修改器或合成效果。保留已固定的编辑器。',
    'Choose an existing node tree and open its Add menu in this panel.': '选择已有节点树并在当前面板打开它的添加菜单。',
    'Open the Blender Pose Library in Pose Mode. Click to apply a pose or right-click for editing options': '在姿态模式打开 Blender 姿态库，单击应用姿态，右键查看编辑选项',
    'Use an active armature in Pose Mode in a 3D Viewport': '请在 3D 视区将活动骨架置于姿态模式',
    'The Blender Pose Library asset shelf is not enabled': '尚未启用 Blender 姿态库资产架',
    'The Pose Library is unavailable in this viewport': '此视区无法使用姿态库',
    'Fit the highlighted time interval without changing playback or selecting keys': '将高亮时间段置于视窗内，不更改播放范围或选择关键帧',
    'Image Empty overrides require an updated application and a Maya viewport': '图像空物体覆盖需要新版应用和 Maya 视区',
    'Enable Empties in Playblast first': '请先在拍屏中启用空物体',
    'Allow image empties in Playblast without changing camera backgrounds.': '允许拍屏显示图像空物体，不改变摄影机背景。',
    'Image empties are hidden by the Playblast override.': '拍屏覆盖已隐藏图像空物体。',
    'Playblast allows image empties hidden by the viewport filter.': '拍屏允许显示视区过滤掉的图像空物体。',
    'Create three stereo cameras under one Empty with separate convergence distances, without layer compositing': '在同一空物体下创建三台会聚距离不同的立体摄影机，不自动分层合成',
    'Use Object Mode with cameras and empties visible and selectable in a writable collection': '请在物体模式使用可写集合，并允许显示和选择摄影机及空物体',
    'Switch Mesh Cache and Mesh Sequence Cache modifiers on selected meshes in all viewports. Render switches stay unchanged.': '在所有视窗中切换所选网格的网格缓存和网格序列缓存修改器，保留渲染开关。',
    'Adjust native stereo settings on the active selected camera': '调整当前选中摄影机的原生立体参数',
    'Switch between cameras without changing the active object or render camera': '切换查看摄影机，不改变活动物体或渲染摄影机',
    'Stop playback and rendering and use Object Mode': '停止播放和渲染并切换到物体模式',
    'Select a camera group or at least two cameras': '选择摄影机组或至少两台摄影机',
    'Select a visible mesh with a cache modifier to change': '选择带有可切换缓存修改器的可见网格',
    'Use local editable mesh objects without animated cache visibility or NLA tracks': '请使用可编辑的本地网格，缓存可见性须无动画或非线性动画轨道',
    'Stop playback and use Object Mode in an editable scene with Undo enabled': '请停止播放、启用撤销，并在可编辑场景中切到物体模式',
    'Add a background shader to this scene. Lights the world and brightens the background.': '为当前场景增加一个环境光着色器，同时提亮背景。',
    'Add a mesh filled with an emissive volume at the 3D cursor. Solid view shows the boundary.': '在 3D 游标处添加含发光体积的网格。实体视图显示边界。',
    'Use Object Mode with a local editable World and EEVEE or Cycles': '请在物体模式下使用本地可编辑的世界和 EEVEE 或 Cycles',
    'Use Object Mode with a visible local mesh collection and EEVEE or Cycles': '请在物体模式下使用可见的本地集合和 EEVEE 或 Cycles',
    'Show the active armature bone count and selected visible bones in Pose Mode.': '显示活动骨架的骨骼总数和姿态模式下可见骨骼的选择情况。',
    'Show curve and control point counts on the active Curves object before modifiers.': '显示活动毛发曲线物体在修改器处理前的曲线和控制点数量。',
    'Select an idle mesh with an active group and an unlocked vertex group': '选择一个非播放状态下有活动组和未锁定顶点组的网格',
    'Disable X vertex group mirroring to avoid creating a mirror group': '关闭 X 轴顶点组镜像，避免新增镜像组',
    'Disable Multi-Paint to paint one vertex group': '关闭多组绘制以绘制单个顶点组',
    'Return the bound armature to Object Mode first': '先让关联骨架返回物体模式',
    'Choose an existing mesh color attribute or unlocked vertex group before entering paint mode.': '从已有网格颜色属性或未锁定顶点组中选择绘制目标。',
    'Choose an existing color or weight group, enter paint mode and show Tool Settings.': '选择已有颜色属性或顶点组，进入绘制模式并显示工具设置。',
    'Allow this role in Playblast. Object types and other visibility filters still apply.': '允许拍屏显示此类物体，仍受类型和其他可见性过滤限制。',
    'Playblast role overrides require an updated application': '拍屏分类覆盖需要新版程序',
    'Changes visibility in this viewport only. All also clears subtype filters. None hides object types and preserves subtype filters.': '仅改变当前视口的可见性。“全部”同时重置子类过滤，“无”隐藏物体类型并保留子类设置。',
    'Object Mode. Filter this viewport only. Other filters still apply. Simulation and rendering stay unchanged.': '仅物体模式下过滤当前视口，其他可见性限制继续生效。不改仿真和渲染。',
    'Object Mode with Polygons visible. Filter this viewport only. Other filters still apply. Simulation and rendering stay unchanged.': '需要物体模式并允许显示多边形。仅过滤当前视口，其他可见性限制继续生效。不改仿真和渲染。',
    'Set the range, calculate and display the selected object’s motion path without editing keyframes': '设置帧范围、计算并显示所选物体的运动路径，不编辑关键帧',
    'Select one editable local object in Object Mode': '在物体模式下选择一个可编辑的本地物体',
    'Use native Properties for armatures with cached bone paths': '已有骨骼路径缓存，请使用原生骨架属性页',
    'EEVEE preview only. Show texture requests in the last sync and pending shader work with engine messages.': '仅限 EEVEE 视口预览，配合引擎消息显示最近一次同步的纹理请求数和待处理的着色器任务。',
    'No edited binding matches this key in this scope.': '当前范围内此键没有匹配的改动。',
    'No selected object branches in the current Outliner tree': '当前大纲中没有选中的物体分支',
    'Fit one selected edge chain to adjacent curvature on a regular quad strip. Use the options for native relaxation along the loop.': '根据规则四边面带的邻接曲率调整一条选中边链。原生沿环松弛可从选项进入。',
    'Select visible, selectable meshes with Collision enabled in the viewport for cloth or soft bodies.': '选择视窗中启用了布料或软体碰撞且可见、可选的网格。',
    'Current view layer only. Only meshes with Collision enabled in the viewport for cloth or soft bodies.': '仅影响当前视图层中已在视窗启用布料或软体碰撞的网格。',
    'Current view layer only. Only meshes with Collision enabled in the viewport for cloth or soft bodies. Confirm the list, including manually hidden objects.': '仅影响当前视图层内已启用布料或软体碰撞的网格。请确认列表，其中包含手动隐藏的物体。',
    'Select one baked liquid domain with a visible surface at this frame': '请选择在当前帧已有可见表面的单个已烘焙液体域',
    'Use Object Mode and an independent editable collection in a 3D Viewport': '请在三维视窗的物体模式中使用独立可编辑集合',
    'Use Object Mode, a visible writable collection and native image tracing': '需要物体模式、可见且可写的集合和原生图像描摹功能',
    'Copy the visible baked liquid surface at the current frame. Requires a non-triangulated domain and no other geometry modifiers. Keep the source and exclude the static copy from renders.': '复制当前帧可见且已烘焙的液体表面。要求原始域含非三角面且没有其他几何修改器。保留原件，静态副本不参与渲染。',
    'Follow the normal color settings for this shading mode': '跟随当前着色模式的默认色彩设置',
    'Toggle between zero and the last exposure': '在零和上次调整的曝光值之间切换',
    'Toggle between one and the last gamma': '在 1 与上次调整的伽马值之间切换',
    'Adjust exposure in stops in this viewport only': '按档调整当前视窗的曝光',
    'Adjust midtones in this viewport only': '只调整当前视窗的中间调',
    'Compare the current view with Raw': '切换当前颜色视图和原始颜色',
    'Override the display view only in this viewport': '仅为当前视窗更改显示变换',
    'Read Illustrator 8 paths as editable Bezier curves or beveled meshes. Convert text to outlines first.': '将 Illustrator 8 路径导入为可编辑贝塞尔曲线或倒角网格，文字请先转为轮廓。',
    'Connect two unconnected vertices along a path': '沿路径连接两个尚未相连的顶点',
    'Connect selected opposite corners within convex quads': '在凸四边面内连接选中的对角点',
    'Connect a vertex path, diagonals within quads, opposite edges or adjacent faces': '连接顶点路径、四边面对角点、对边或相邻面',
    'Create a new mesh from contours or flat colors, at the origin or on the selected UV surface.': '从轮廓或平面色块生成新网格，放在原点或贴合选中物体的 UV 表面。',
    'Use at most 64 colors or reduce the color levels': '最多支持 64 组颜色，请降低色阶或简化图像',
    'Use fewer color boundaries or a smaller image': '颜色边界过多，请简化色块或减小图像',
    'Trace one image mask into a new mesh at the origin or on the selected UV surface. No color segmentation.': '将单张图像的前景转为新网格，放在原点或贴合选中网格的 UV 表面。暂不自动分色。',
    'This build does not include native texture tracing': '此构建未包含原生纹理描摹功能',
    'Choose a single still image': '请选择一张静态图像',
    'The target mesh has changed': '目标网格已改变',
    'Fit to Selection requires an active UV map': '贴合选中物体需要活动 UV 贴图',
    'Cannot read the image as RGBA': '无法按 RGBA 读取图像',
    'Use a mask of at most 16 megapixels': '请使用不超过 1600 万像素的蒙版',
    'Could not trace the image mask': '无法描摹图像蒙版',
    'No foreground found at this threshold': '此阈值下未找到前景',
    'Reduce mask detail or simplify the target mesh': '请降低蒙版细节或简化目标网格',
    'The image mask does not cover a usable surface': '图像蒙版未覆盖可用的表面',
    'After the first point, use Shift for edge steps and Ctrl to ignore snapping': '放置首点后按住 Shift 沿边等分，Ctrl 暂停吸附，Ctrl+Shift 约束直角。关闭后沿用刀具键图',
    'Start with the options defaults and confirm to run a new operation on the current selection. This does not adjust the previous result.': '从默认参数开始，确认后在当前选区执行新操作。上次结果保持不变。',
    'Drag to slice through the mesh and release to confirm': '拖动切开网格，松开确认',
    'Use the Knife visibility test instead of cutting through the mesh': '只切开多切割工具判定为可见的面，不穿透切割',
    'Show this exact key in all keymaps. Different contexts may not conflict.': '在所有键图中查看相同组合键，不同使用场景不一定冲突',
    'Show all bindings for this command, including disabled entries. Edit each row separately.': '查看此命令的所有绑定（含禁用项），各行分别编辑',
    'Return to the previous binding list without undoing edits': '返回上一级绑定列表，保留已做的修改',
    'Placement requires visible selectable meshes and an editable visible collection': '放置时需要网格可见且可选，并使用可编辑的可见集合。',
    'Add objects of the active type or choose a mesh component criterion.': '追加与活动物体同类型的物体，或选择网格组件的匹配条件。',
    'Add objects of the active type or choose a mesh component criterion': '追加与活动物体同类型的物体，或选择网格组件的匹配条件',
    'Choose a mesh criterion or add objects matching the active type, display color, data or material.': '选择网格组件匹配条件，或按活动物体的类型、显示色、数据或材质追加选择。',
    'Select an active object or mesh components outside face isolation': '选中一个活动物体，或在面独显外选择网格组件',
    'Use native deselection for objects, mesh components, control points or bones in the current mode.': '使用原生操作清除当前模式下的对象、网格组件、控制点或骨骼选择。',
    'Context modeling on meshes or selected Bezier anchors and handles.': '适用于网格或选中的贝塞尔锚点和手柄。',
    'Blender selects eligible objects, mesh components, curve, surface or lattice points, edit bones or pose bones. Maya DAG/UFE rules are not reproduced.': '按 Blender 选择当前可选的对象、网格组件、曲线、曲面或晶格控制点、编辑骨骼或姿态骨骼。Maya DAG 和 UFE 范围规则不适用。',
    'Point to a visible editable curve, surface or lattice in the main Maya viewport': '请将指针放在 Maya 主视窗内可见、可编辑的曲线、曲面或晶格上',
    'Activate the control object first': '请先激活该控制对象',
    'Resolve protected selections before editing another object': '当前选区包含受保护对象，无法安全切换编辑目标',
    'Requires a previous group of isolated objects in this viewport.': '当前视区没有可恢复的上一组隔离对象。',
    'Use the scene world in Material Preview or Rendered mode in this viewport.': '请在材质预览或渲染视图中使用场景世界。',
    'Switch to Material Preview without changing scene lights or world settings.': '切换到材质预览，保留场景灯光和世界设置。',
    'Enable overlays and select or edit one static open NURBS curve': '请开启叠加层，选择或编辑一条静态开放 NURBS 曲线',
    'Enable overlays and select or edit one static open NURBS surface': '请开启叠加层，选择或编辑一张静态开放 NURBS 曲面',
    'Enable overlays and select or edit one static open NURBS curve or surface': '请开启叠加层，选择或编辑一条静态开放 NURBS 曲线或一张曲面',
    'Blender handle constraints': 'Blender 手柄约束',
    'Matching length is a one-time edit, with no persistent lock to remove': '等长只修改一次长度，没有可解除的持续锁定',
    'Select one free or aligned handle at an interior anchor with unequal lengths': '请在两侧长度不同的内部锚点上选择一根自由或对齐手柄',
    'Surface patches have no independent face selection in Blender': 'Blender 曲面没有独立的面片选择域',
    'Surface parameters are not mesh UV coordinates': '曲面参数与网格 UV 坐标是两个不同的选择域',
    'Object Mode is unavailable': '当前无法切换到对象模式',
    'Return to Object Mode to pick parameters without changing control points': '请先返回对象模式再拾取参数，保留控制点选择',
    'Parameter picking requires an open NURBS curve': '请在开放的 NURBS 曲线上拾取参数',
    'Enable overlays to edit control points': '请先开启叠加层再编辑控制点',
    'Control point display is unavailable': '当前无法显示控制点',
    'Show control points before selecting them': '请先显示控制点再选择',
    'Enter control point editing before selecting a hull': '请先进入控制点编辑，再选择控制网格',
    'Select a control point on a spline': '请先在样条线上选中一个控制点',
    'Selection is unavailable': '当前无法选择',
    'Select one editable Grease Pencil with a visible open polyline on the active layer': '请选择一个可编辑的蜡笔对象，活动层应有一条可见的开放折线',
    'Use selected light objects in Material Preview or the EEVEE viewport. World, emission and final render stay unchanged.': '在材质预览或 EEVEE 视口中，仅使用选定的灯光物体。环境、自发光和最终渲染不变。',
    'Draw Grease Pencil': '蜡笔绘制',
    'Start drawing on the active Grease Pencil object without creating a stroke': '进入活动蜡笔物体的绘制模式，不立即落笔。',
    'Activate Draw and open advanced Grease Pencil brush settings': '切到绘制工具并打开蜡笔笔刷高级设置。',
    'Choose Grease Pencil Brush…': '选择蜡笔笔刷…',
    'Open the Grease Pencil brush asset shelf': '打开蜡笔笔刷资产架。',
    'Current Brush Settings…': '当前笔刷设置…',
    'Edit the current Grease Pencil brush and unified settings': '调整当前蜡笔笔刷和统一设置。',
    'Draw on Surfaces': '在表面绘制',
    'Use scene surface placement for new Grease Pencil strokes. Keep offset and target options': '后续蜡笔笔画沿场景表面放置，保留偏移与目标选项。',
    'Draw on View Plane': '在视图平面绘制',
    'Draw new strokes on the view plane through the object origin': '后续蜡笔笔画绘制在经过物体原点的视图平面。',
    'Reverse Selected Grease Pencil Strokes': '反转所选蜡笔笔画方向',
    'Reverse the point order in whole selected strokes. Leave brush settings unchanged': '反转所选整条笔画的点序，保留笔刷设置。',
    'Simplify Selected Strokes': '简化所选蜡笔笔画',
    'Simplify selected open polylines by one step. Adjust with F9': '对选中的开放折线执行一步简化，可用 F9 调整。',
    'Separate Selected Strokes': '分离所选蜡笔笔画到新物体',
    'Move selected strokes to a new Grease Pencil object. Moving all leaves the original empty': '把所选笔画移入新蜡笔物体。移走全部笔画会留下空物体。',
    'Choose an active Grease Pencil object': '请激活一个蜡笔物体。',
    'Finish the current operation in the Maya 3D viewport': '请先在 Maya 布局的 3D 视口完成当前操作。',
    'Select an editable local Grease Pencil object with single-user data': '请选择本地可编辑且数据独享的蜡笔物体。',
    'Choose a visible, unlocked Grease Pencil layer': '请选择可见且未锁定的蜡笔图层。',
    'Grease Pencil Draw Mode is unavailable': '当前无法使用蜡笔绘制模式。',
    'Advanced brush settings are unavailable': '当前无法使用笔刷高级设置。',
    'Enter Grease Pencil Draw Mode first': '请先进入蜡笔绘制模式。',
    'Grease Pencil brush assets are unavailable': '当前无法使用蜡笔笔刷资产。',
    'Activate a Grease Pencil brush first': '请先激活蜡笔笔刷。',
    'Grease Pencil drawing is unavailable': '当前无法使用蜡笔绘制。',
    'Stop playback and use the original Maya viewport': '请停止播放并回到原 Maya 视口。',
    'Stroke placement is read only': '笔画放置设置为只读。',
    'Grease Pencil editing is unavailable here': '当前无法编辑蜡笔笔画。',
    'Point Cache (Active Object)': '点缓存（活动物体）',
    'Show point cache frame marks for the active object. Exclude unknown or outdated indexes from the marked count.': '显示当前帧的活动物体点缓存标记。索引未知或已过期的条目单列。',
    'Point Cache': '点缓存',
    'Marked': '已标记',
    'Outdated': '已过期',
    'Refresh Modifier Timings': '刷新修改器耗时',
    'Modifier Timings (Active Object)…': '修改器耗时（活动物体）…',
    'Read the latest viewport modifier timings for the active object without forcing an update': '读取活动物体最近一次视口求值的修改器耗时，不强制重算。',
    'Choose one mesh component mode.': '请在网格编辑中只选择一种组件类型。',
    'Component isolation needs a single edit mesh.': '组件独立显示中请只编辑一个网格。',
    'Use one mesh selection mode outside component isolation.': '请退出组件独立显示，再选择一种网格组件模式。',
    'Unknown UV viewport command': '未识别的 3D 视图 UV 操作',
    'Use the original Maya 3D viewport': '请在原 Maya 布局的 3D 视图中操作',
    'UV options unavailable': '当前 UV 选项不可用',
    'Choose a mesh with an active UV map in Object or Edit Mode': '请在物体或编辑模式选择带活动 UV 集的网格',
    'Choose an editable mesh in Object or Edit Mode': '请在物体或编辑模式选择可编辑网格',
    'Edit a single mesh with an active UV map': '请编辑一个具有活动 UV 集的网格',
    'Set the scene camera first': '请先设置场景相机',
    'Edit meshes with active UV maps': '请编辑带活动 UV 集的网格',
    'Select faces on editable meshes with active UV maps': '请在带活动 UV 集的可编辑网格上选择面',
    'Change UV tool settings without applying': '只调整 UV 工具参数，不执行操作',
    'Open the UV Editor in a new window': '在新窗口中打开 UV 编辑器',
    'Use the original 3D viewport in Edit Mesh face mode': '请在原 3D 视图中进入网格编辑的面选择模式',
    'Select visible faces first. Pointer preselection is not supported': '请先选中可见面，不能直接使用悬停预选',
    'Edit one visible, local, single-user mesh': '请编辑一个可见、本地且未共享的网格',
    'Finish editing and choose an active UV map': '请结束当前操作并选择活动 UV 集',
    'Choose an active UV map': '请选择活动 UV 集',
    'Deselect hidden faces and faces outside the isolated view before projecting': '投影前请取消对隐藏面和独立显示范围外面的选择',
    'Unknown face mapping command': '未知的面映射命令',
    'Set a perspective or orthographic scene camera first': '请先指定透视或正交的场景相机',
    'Projection options unavailable': '当前投影选项不可用',
    'This 3D projection uses the selection normal. Fixed axes are unavailable': '当前 3D 投影使用选区法线，暂不支持固定轴向',
    'Project selected faces onto the active UV map': '将所选面投影到活动 UV 集',
    'Change projection settings without applying': '只修改投影参数，不执行映射',
    'Select one independent static mesh with Auto Keying off and global undo on':
        '请选择一个独立的静态网格，关闭自动关键帧并启用全局撤销',
    'Select vertices, edges or faces on a single editable mesh': '请在单个可编辑网格中选点、边或面',
    'Use a Maya 3D View in Object or Mesh Edit Mode and stop playback':
        '请停止播放，在 Maya 视图中进入物体模式或网格编辑模式',
    'Each drag moves the object origin and keeps world geometry. Enter exits':
        '每次拖动都会移动物体原点，保持几何在世界中的位置。按回车退出',
    'Set a shared rotation and scale pivot in this view. Enter exits':
        '设置当前视图内旋转和缩放共用的中心。按回车退出',
    'Use a Maya 3D View in Object Mode': '在 Maya 布局的 3D 视图进入物体模式',
    'Select one visible local editable mesh': '请选择一个可见且可编辑的本地网格',
    'Use one enabled local legacy hair system without dynamics or baked caches': '仅支持一个已启用的本地传统毛发系统，须关闭动力学和缓存',
    'Use a hair mesh without cloth or soft body and set Particle Edit to Particles': '请使用没有布料或软体的毛发网格，并将粒子编辑类型设为粒子',
    'Disable X Mirror before editing legacy hair points': '编辑传统毛发点前请关闭 X 镜像',
    'Show overlays and legacy hair in the viewport': '请在视图中显示叠加层和传统毛发',
    'No editable legacy hair points are available': '没有可编辑的传统毛发点',
    'Use Object Mode in a Maya viewport': '请在 Maya 视图中使用物体模式',
    'Select one visible, selectable armature': '请选择一个可见、可选的骨架',
    'Use a local editable single-user armature in one scene': '请选择单个场景中未共享且可编辑的本地骨架',
    'Enable bone overlays and selection, and leave Bounds display': '请显示骨骼叠加层并允许选择，退出包围盒显示',
    'Use Octahedral or Stick display with a visible, selectable bone': '请使用八面体或棍状显示，并至少保留一根可见、可选的骨骼',
    'Enable Axes manually on animated or read-only armature data': '有动画或只读的骨架数据请先手动显示骨骼轴',
    'Stop playback and enable undo and edit tools': '请停止播放，启用撤销和编辑工具',
    'Edit bones and show axes on the entire armature. Blender default Ctrl+R adjusts bone roll': '进入骨架编辑并显示整个骨架的轴。Blender 默认用 Ctrl+R 调整骨骼滚转',
    'Edit bones with Box Select. Click heads or tails. Connected joints share an endpoint': '进入骨架编辑并启用框选。可以点选骨骼头尾，相连关节共用端点',
    'Source window is unavailable': '原窗口不可用',
    'Could not restore the previous mode or tool. Undo immediately.': '无法恢复之前的模式或工具。请立即撤销。',
    "Search menu commands in the current 3D viewport.": "搜索当前三维视图中的菜单命令。",
    "Adjust one existing session preview across all views. No new modifier, render change or legacy subdivision surface.":
        "在所有视图中调整本次会话已有的一项预览。不新增修改器，不影响渲染，也不创建旧式细分曲面。",
    "Adjust target edge length and iterations before creating a separate wire mesh.":
        "设置目标边长和迭代次数，再创建独立的线框网格。",
    "Apply selected transform channels to independent static meshes. Local coordinates may change.":
        "将所选变换通道应用到独立的静态网格。局部坐标可能改变。",
    "Apply the same fixed subdivision to Basis and each static relative target. A non-rendering copy contains only geometry and keys, offset along world X.":
        "对基形及各静态相对形态键应用相同的固定级别细分。副本只保留几何体和形态键，沿世界 X 轴偏移，不参与渲染。",
    "Assign group numbers to static relative shape keys with separate masks. Normalize a chosen group once per vertex on copies. No slider or animation edits.":
        "为各有独立遮罩的静态相对形态键指定组号。在副本上对所选组逐顶点归一化一次，不改动滑块值或动画。",
    "Bevel only the manifold border of selected faces. Local offset and overlap clamp. Supports relative shape keys.":
        "仅对所选面区域的流形边界倒角。使用局部偏移量，限制重叠。支持相对形态键。",
    "Bind one additional driver after the original Surface Deform. Select the active driven mesh and one driver. Session only. Serial Blender modifiers do not blend Maya influence weights.":
        "选中活动的被驱动网格和一个驱动物体，在原表面形变之后再绑定该驱动物体。仅限本次会话。Blender 串联修改器不按 Maya 方式混合影响权重。",
    "Choose a drawing plane or project corners onto a mesh on confirmation. Optionally reverse the face or close it at a chosen corner count.":
        "选择绘制平面，或在确认时将角点投射到网格上。可翻转面，或在达到指定角点数时自动闭合。",
    "Choose an orientation for this tool in the current scene":
        "为当前场景中的此工具选择变换方向",
    "Clear recorded D translations on one unchanged mesh in this session. World geometry stays in place. Local coordinates and textures may change.":
        "清除本次会话中单个未修改网格的 D 枢轴平移记录。几何体在世界空间中保持原位，局部坐标和纹理可能改变。",
    "Click corners on a plane through the 3D cursor facing the view. Enter creates one polygon, Esc cancels. Options apply to one outline.":
        "在经过 3D 游标且正对视图的平面上单击放置角点。按 Enter 创建一个多边形，按 Esc 取消。选项仅用于本次轮廓。",
    "Configure available surface guides in this viewport. Editing CVs also affects picking. No global or new-object defaults.":
        "配置当前视窗可用的曲面辅助显示。编辑控制顶点也会影响拾取。不更改全局或新建物体的默认设置。",
    "Copy the other surface and match its specified edge to the active surface. Position only. Keep original open NURBS surfaces.":
        "复制另一张曲面，将副本的指定边与活动曲面对齐。仅匹配位置，保留原开放 NURBS 曲面。",
    "Create Basis and an editable relative shape key on one static mesh without existing keys. No deformer history node.":
        "在没有形态键的单个静态网格上创建基形和一个可编辑的相对形态键。不创建变形器历史节点。",
    "Current view layer only. Only registered parameter point empties. After undo or reopening, use the Outliner.":
        "仅作用于当前视图层中已登记的参数点空物体。撤销或重新打开工程后，请使用大纲视图。",
    "Disable the modifier on this session’s projection copy. Nodes and object links stay intact. Re-enable in the modifier panel.":
        "停用本次会话所建投影副本上的修改器。保留节点和物体链接，可在修改器面板中重新启用。",
    "Extrude separate interior vertices along local normals. Width is measured along adjacent edges. Supports relative shape keys.":
        "沿局部法线分别挤出互不相邻的内部顶点。宽度沿相邻边测量。支持相对形态键。",
    "Four-wave approximation on a closed sphere. Adjust frequencies and powers in Adjust Last Operation.":
        "在闭合球面上以四个波形近似。可在“调整上一步操作”中修改频率和幂次。",
    "Frame the selection in free 3D views of the current window.":
        "在当前窗口的各个自由 3D 视图中聚焦所选项。",
    "Frame visible objects separately in each free 3D view of the current window.":
        "在当前窗口的每个自由 3D 视图中分别聚焦该视图的可见物体。",
    "Hide evaluated geometry only while editing one static NURBS surface in this solid or wireframe view. Keep the control points and cage visible.":
        "仅在当前实体或线框视图中编辑单张静态 NURBS 曲面时隐藏求值后的几何体。控制点和控制笼仍可见。",
    "Hide unselected CVs on one edited NURBS surface across all views.":
        "在所有视图中隐藏当前编辑的单张 NURBS 曲面上未选中的控制顶点。",
    "Hide whole preview objects in a single-view layer, including previewed originals.":
        "仅当此视图层有一个 3D 视图时，隐藏整个预览物体，包括正在预览的原物体。",
    "Include visible descendants in free 3D views of this window. Edit Mode uses selected components.":
        "在本窗口的自由 3D 视图中一并聚焦可见的各级子物体。编辑模式下使用所选组件。",
    "Join matching complete clamped edges with a cubic blend. Set bias and tangent strength without trimming the source surfaces.":
        "在两条完整且匹配的夹持边界间创建三次过渡曲面。可设置偏向和切线强度，不修剪原曲面。",
    "Keep one binary group rigid on a non-rendering Simple Deform copy. Follow mean displacement only, without following rotation or separate islands.":
        "在不参与渲染的简易形变副本上，让一个权重仅为 0 或 1 的顶点组保持刚性。只跟随平均位移，不跟随旋转，也不按独立网格岛分别处理。",
    "Keep the modifier and curves. Clear only the registered target. This session only. Use a single local Curve modifier created with Deform Along Selected Curve and a static open 3D Poly or NURBS curve.":
        "仅清除本次会话中已登记的目标，保留修改器和曲线。须使用“沿所选曲线变形”创建的单个本地曲线修改器，以及一条静态开放的 3D 折线或 NURBS 曲线。",
    "Knife Project from the captured view onto an independent wire copy. Geometry only, no detachment, tolerance or Maya history.":
        "从记录的视图对独立线框副本执行投影切割。仅生成几何体，不分离，不提供容差设置或 Maya 构建历史。",
    "Live named color on an independent geometry snapshot with matching indices. One-way viewport preview only. No shared mesh or per-instance color edits.":
        "在索引匹配的独立几何快照上实时引用指定名称的颜色属性。仅供视窗单向预览，不共享网格，也不支持逐实例编辑颜色。",
    "Local offsets per vertex, edge or face. Separate edges and faces also rotate and scale about their own pivots. No randomization or construction history.":
        "按顶点、边或面分别进行局部偏移。独立的边和面还可绕各自的枢轴旋转和缩放。不支持随机化或构建历史。",
    "Look through the selected camera, light or object in this view only":
        "仅在当前视图中从所选相机、灯光或物体的视角查看",
    "Lower a single viewport subdivision modifier or approximate inverse subdivision on a separate non-rendering wire copy of a regular quad mesh.":
        "降低单个细分修改器的视窗级别，或在规则四边面网格的独立线框副本上近似反细分。副本不参与渲染。",
    "Mask an independent tessellated patch using one closed projected curve. Pause or resume the viewport modifier on a trim copy. Keep the original.":
        "用一条闭合投影曲线遮罩独立的网格化曲面片。可暂停或恢复修剪副本的视窗修改器，保留原件。",
    "Mirror selected faces across a local plane outside the mesh or on its boundary. Only matching open seam vertices exactly on the plane can be merged.":
        "以网格外部或边界上的局部平面镜像所选面。仅合并恰好位于该平面上且相互匹配的开放接缝顶点。",
    "Move matching edges to their midpoint on two independent copies. No welding or tangent matching. Keep original open NURBS surfaces.":
        "在两个独立副本上，将匹配边的对应点移至两点中点。不焊接、不匹配切线，保留原开放 NURBS 曲面。",
    "Move one specified corner per surface to the midpoint on independent copies. No welding. Keep original open NURBS surfaces.":
        "在独立副本上，将每张曲面的一个指定角点移至两角点的中点。不焊接，保留原开放 NURBS 曲面。",
    "Name an orientation from one selected edge":
        "根据一条所选边创建并命名变换方向",
    "Name an orientation from one selected face":
        "根据一个所选面创建并命名变换方向",
    "Name an orientation from one selected vertex normal":
        "根据一个所选顶点的法线创建并命名变换方向",
    "Name an orientation from the selected active object":
        "根据选中的活动物体创建并命名变换方向",
    "Offset evaluated vertices along their world normals. Geometry only. Self-intersections are possible. Keep original open NURBS surfaces.":
        "将求值后的顶点沿各自的世界空间法线偏移。仅生成几何体，可能出现自相交。保留原开放 NURBS 曲面。",
    "One Blender vertex group on identical indexed local geometry. Import to a new group or replace the matching unlocked active group. AxisMeld snapshots only, no Maya file support.":
        "仅处理局部几何和索引均一致的单个 Blender 顶点组。可导入到新组，或替换匹配且未锁定的活动组。仅支持 AxisMeld 快照，不支持 Maya 文件。",
    "One midpoint cut across selected opposite edges or adjacent quads. End faces use opposite edges.":
        "在所选对边或相邻四边面上沿中点切割一次。首尾面使用对边。",
    "Only supported static modifier stacks on selected meshes. Restore only modifiers paused here during the current session. All views, render unchanged.":
        "仅适用于所选网格上受支持的静态修改器堆栈。只恢复本次会话中在此暂停的修改器。影响所有视图，不影响渲染。",
    "Show linked libraries in a dedicated Outliner.":
        "在专用大纲视图中显示链接库。",
    "Open the workspace menu to manage saved layouts.":
        "打开工作区菜单，管理已保存的布局。",
    "Parallel projection onto one open equal-weight patch. Only sampled points lie on the surface. Static polyline, no construction history.":
        "平行投影到单张开放的等权曲面。仅采样点保证落在曲面上。生成静态折线，不保留构建历史。",
    "Pick a local pivot edge of one convex supporting quad. Outward sweep only.":
        "在单个有支撑的凸四边面上选一条边作为局部枢轴，仅可向外扫掠。",
    "Rebuild one selected patch as an independent non-rendering triangle mesh. Boundary edges stay fixed. No material or attribute transfer.":
        "将选中的单张曲面重建为独立的三角网格，不参与渲染。保持边界边不动，不传递材质或属性。",
    "Reduce relative edge length error on a static, non-rendering copy. Use one unmasked Simple Deform mesh with up to 50000 vertices.":
        "在不参与渲染的静态副本上减小边长的相对误差。请使用单个带简易形变修改器且未设遮罩的网格，顶点数不超过 50000。",
    "Remove a triple midpoint knot only if the original cubic span can be recovered. One clamped NURBS patch with equal weights along the chosen direction.":
        "仅当能还原原来的三次曲面段时，才移除中点处的三重节点。请使用单张端点夹持的 NURBS 曲面，所选方向上的权重须相等。",
    "Replace two parallel, facing convex caps with a linear bridge on one mesh.":
        "在同一网格上，用线性桥接替换两个平行且相向的凸端面。",
    "Reset selected local transform channels on independent static mesh objects.":
        "重置独立静态网格物体上选定的局部变换通道。",
    "Reshape a copy by changing knot multiplicity. Keep the open clamped NURBS original. Center CV only. Five quadratic or seven cubic controls. Use Options to restore simple knots.":
        "通过改变节点重数调整副本形状，保留原有的开放端点夹持 NURBS 曲线。仅处理中心 CV。二次曲线须有 5 个控制点，三次曲线须有 7 个。可在选项中恢复单重节点。",
    "Restore only listed objects hidden by this command in this session, across this layer.":
        "在整个当前视图层中，仅恢复列表内由此命令在本次会话中隐藏的物体。",
    "Restore selectively hidden CVs or confirm revealing all hidden CVs on this surface.":
        "恢复单独隐藏的 CV，或确认显示此曲面上所有隐藏的 CV。",
    "Retarget to a new rest curve. Existing curves are not edited. This session only. Use a single local Curve modifier created with Deform Along Selected Curve and a static open 3D Poly or NURBS curve.":
        "将修改器指向新的基准曲线，保留已有曲线。仅限本次会话。请使用由“沿所选曲线变形”创建的单个本地曲线修改器，以及一条静态、开放的三维折线或 NURBS 曲线。",
    "Reverse the selected faces and propagate winding through their visible orientable shells. Uses native corner normal handling without a construction history node.":
        "翻转所选面，并在其所在的可见、可定向网格壳内统一面绕序。沿用原生面角法线处理，不创建构建历史节点。",
    "Sample one open NURBS patch into an independent editable quad cage with viewport subdivision. Keep the original. No legacy subdivision history.":
        "对单张开放的 NURBS 曲面采样，生成独立、可编辑且启用视图细分的四边形控制笼。保留原件，不包含旧版细分历史。",
    "Select 2–16 compatible patches. Match full edges within a world gap and average shared corners. Position only. No welding or tangent matching. Keep original open NURBS surfaces.":
        "选择 2 至 16 张兼容曲面。按世界空间间隙容差匹配整条边界，共用角点取平均位置。只调整位置，不焊接或匹配切线。保留原有开放 NURBS 曲面。",
    "Select a clamped surface, then a clamped NURBS curve with at least four controls. Its endpoint must touch a surface corner or a 2 by 2 parallelogram. Tangent only. Keep both originals.":
        "先选择端点夹持的曲面，再选择至少有 4 个控制点的端点夹持 NURBS 曲线。曲线端点须与曲面角点重合，或落在由 2×2 个控制点构成的平行四边形曲面上。仅对齐切线，保留两个原件。",
    "Select a matching inner mesh and an active outer mesh with one Shrinkwrap modifier. Make a zero-offset wire copy with live rays and render disabled.":
        "选择匹配的内层网格，并将带一个缩裹修改器的外层网格设为活动项。创建零偏移线框副本，实时进行射线投影，不参与渲染。",
    "Select an open patch and its registered projected curve. Distance is in normalized surface parameters. Create a static polyline.":
        "选择一张开放曲面及其已登记的投影曲线。距离按归一化曲面参数计算。生成静态折线。",
    "Select matching elements in one domain of one complete local mesh. Enter Edit Mode only on a match. No automatic geometry repair.":
        "在单个完整的本地网格上，选择同一组件域内符合条件的元素。仅在有匹配项时进入编辑模式，不自动修复几何体。",
    "Select three consecutive vertices of one face in order. Renumber a static mesh copy by depth-first face traversal. Keep editing the original.":
        "按顺序选择同一面上的三个连续顶点。按面深度优先遍历的顺序对静态网格副本重新编号，继续编辑原件。",
    "Select two static clamped rectangular NURBS grids with unit weights and a shared straight edge. Create an independent constant-radius surface on the common interval. No trimming.":
        "选择两张共用一条直边的静态矩形 NURBS 控制网，端点须夹持且权重均为 1。在共同区间内创建独立的等半径曲面，不修剪原曲面。",
    "Selected meshes in this view only. Show the original mesh or shape key Basis without creating, selecting or changing any objects.":
        "仅在当前视图中显示所选网格的原始网格或形态键基形。不创建、选择或修改任何物体。",
    "Set or offset each selected component crease within the Blender range of 0 to 1.":
        "为每个所选组件设置折痕值或调整其偏移量，结果限制在 Blender 的 0 至 1 范围内。",
    "Set solid display in Object Mode. In Surface Edit Mode restore this view’s geometry only when Surface Cage Only is active.":
        "在物体模式下设为实体显示。在曲面编辑模式下，仅当“仅显示曲面控制笼”已启用时，才恢复当前视图中的几何体显示。",
    "Set the Euler order on static local objects. For animated or locked objects use Blender Object Properties > Transform.":
        "设置本地静态物体的欧拉旋转顺序。对于有动画或已锁定的物体，请使用 Blender 的“物体属性 > 变换”。",
    "Keep the existing Image Editor mode in this panel.":
        "保留此面板已有的图像编辑器模式。",
    "Show the UV Editor in this panel.":
        "在当前面板中显示 UV 编辑器。",
    "Open the Blender Video Sequencer in a new window and keep the current panel":
        "在新窗口中打开 Blender 视频序列编辑器，保留当前面板",
    "Show the Blender Video Sequencer in this panel. Keep existing shots and strips.":
        "在当前面板显示 Blender 视频序列编辑器，保留现有镜头与片段。",
    "Show Nonlinear Animation in this panel.":
        "在当前面板中显示非线性动画编辑器。",
    "Show and select a non-rendering copy of the original control curve. This session only. Use a single local Curve modifier created with Deform Along Selected Curve and a static open 3D Poly or NURBS curve.":
        "显示并选中原控制曲线的副本，副本不参与渲染。仅限本次会话。请使用由“沿所选曲线变形”创建的单个本地曲线修改器，以及一条静态、开放的三维折线或 NURBS 曲线。",
    "Show base control cage guides over the active session preview in this viewport. Use the fitted cage in Edit Mode. Faces are represented by center points.":
        "在当前视图中，为本次会话的活动预览叠加基础控制笼参考线。编辑模式使用贴合后的控制笼，面以中心点表示。",
    "Show up to 96 color samples of the active public point, edge or face scalar on the selected active mesh. Switch off and on again to change meshes.":
        "对已选中的活动网格，按当前活动的公开点、边或面标量属性着色，最多显示 96 个采样点。切换网格后请关闭再开启。",
    "Split a single cubic span at its midpoint without changing the surface shape. One clamped NURBS patch with equal weights along the chosen direction.":
        "在单个三次曲面段的中点处分割，保持曲面形状不变。请使用单张端点夹持的 NURBS 曲面，所选方向上的权重须相等。",
    "Superformula approximation. Adjust each profile and its powers in Adjust Last Operation.":
        "使用超级公式近似生成形状。可在“调整上一步操作”中调节各轮廓及其指数。",
    "This session only. Bake a static mask for an unmasked Curve modifier using deformation bounds. Up to 200000 visible vertices. No live locator.":
        "仅限本次会话。根据变形范围，为未设遮罩的曲线修改器烘焙静态遮罩。最多支持 200000 个可见顶点，不创建动态定位器。",
    "Toggle a stored stitch shape on selected batch copies. Affects viewport and render. No dynamic link to the original surfaces.":
        "在选中的批量缝合副本上切换已保存的缝合形态。影响视图和渲染，不与原曲面动态关联。",
    "Toggle clickable offset crosses in this view for selected objects. Use Select to pick. Clear with no selection. No persistent handle positions.":
        "在当前视图中切换所选物体的偏移十字手柄。用选择工具点击手柄即可选取物体。无选择时清空手柄，不持久保存手柄位置。",
    "Toggle point display and mouse picking in this Maya viewport. Existing selections and keyboard edits remain active.":
        "在当前 Maya 视图中切换点的显示和鼠标拾取。已有选择和键盘编辑仍然有效。",
    "Transient parameters on one open static NURBS object. Use the viewport actions to create independent results.":
        "在单个开放的静态 NURBS 物体上临时拾取参数。使用视图中的操作创建独立结果。",
    "Unbind only the added layer. Keep both modifiers and targets. Select the active driven mesh and one driver. Session only. Serial Blender modifiers do not blend Maya influence weights.":
        "仅解除新增层的绑定，保留两个修改器及其目标。请选择一个驱动物体，并将受驱动网格设为活动项。仅限本次会话。串联的 Blender 修改器不会混合 Maya 影响权重。",
    "Use Show Curve Deform Reference Copy first. Group the two independent curves under a new Empty. Only the control curve drives the original mesh.":
        "请先使用“显示曲线变形基准副本”。将两条独立曲线归到新建的空物体下。只有控制曲线驱动原网格。",
    "Use a separate curve and an active bound mesh. Bake relative distances to a new group once. Moving the holder curve does not update the mask.":
        "选择一条独立曲线，并将已绑定的网格设为活动项。根据相对距离一次性烘焙到新顶点组。移动保护线不会更新遮罩。",
    "Use one rectangular Catmull-Clark cage without creases. Copy the controls into a single approximate NURBS patch. Keep the source.":
        "请使用单个无折痕的矩形 Catmull-Clark 控制笼。复制控制点，生成单张近似的 NURBS 曲面，保留原件。",
    "Use the active mesh as the numbering reference. Enter matching triples of consecutive vertices on both meshes. Only a new non-rendering target copy is renumbered.":
        "以活动网格为编号基准。在两个网格上分别指定相互对应的三个连续顶点。仅对新建的目标副本重新编号，副本不参与渲染。",
    "Use two sets of registered open projected curves. Sampled linear boundaries, cubic across the gap. Static NURBS copy.":
        "使用两组已登记的开放投影曲线。边界按采样点线性连接，间隙方向采用三次插值。生成静态 NURBS 副本。",
    "Weld and round the matching edge of two tessellated patches. Keep the input surfaces and create a separate mesh excluded from rendering.":
        "焊接两张已细分为网格的曲面的匹配边界并倒圆。保留输入曲面，生成独立网格，不参与渲染。",
 'Use two small closed triangle or planar quad meshes with a clean crossing':
     '请使用两个横向相交的小型封闭网格，网格应由三角面或平整凸四边面组成。',
 'Insert intersection edges on an independent wire copy of the active mesh':
     '在活动网格的独立线框副本上插入布尔交线，保留两个原件。',
 'Show the camera name inside its view. This edits camera data shared by its users.':
     '在摄影机视图内显示名称。修改摄影机数据，使用同一份数据的摄影机一起生效。',
 'Global preference for the current frame and active object name. Requires text overlays.':
     '修改全局首选项，同时显示当前帧和活动物体名称。需要启用文本叠加。',
 'Show the effective playback range and scene frame rate in this viewport.': '在此视窗显示有效播放范围和场景设定帧率。',
 'Show the viewport or camera lens, or indicate an orthographic projection.': '显示视窗或相机的焦距，正交视图显示投影类型。',
 'Show Blender timecode for the current scene frame.': '按当前场景帧和帧率显示 Blender 时间码。',
 'Show proportional editing and radius for object or edit mode.': '显示物体模式或编辑模式下的衰减编辑状态和半径。',
 'Number individual vertex, edge or face picks on the active edit mesh in this view (up to 128).': '在当前视窗为活动编辑网格上逐个点选的点、边或面标序，最多 128 个。',
 'Preview vertices in pick order along a line, keeping the first and last positions fixed.': '按点选顺序预览直线排列，首末两个顶点的位置不变。',
 'Move picked source vertices to their paired targets without welding or changing topology.': '将源顶点移动到配对的目标顶点，不焊接，不改变拓扑。',
 'Pick at least three vertices in order on one local single-user mesh without shape keys': '请在不含形态键的单用户本地网格上依次点选至少三个顶点',
 'Pick an even number of vertices in order on one local single-user mesh without shape keys': '请在不含形态键的单用户本地网格上依次点选偶数个顶点',
 'Show the symmetry axes of the active mesh.': '显示当前活动网格启用的对称轴。',
 'Show the renderer used by the current viewport shading mode.': '显示当前视窗着色模式所用的渲染器。',
 'Save the isolated objects from this viewport in an editable scene.': '将当前视窗的独立显示对象保存为场景书签。',
 'Save a new combination of visible object types in this viewport.': '将当前视窗可见的对象类型另存为新组合。',
 'Restore the last named preset after changing visible object types.': '更改可见对象类型后，恢复上次应用的命名预设。',
 'Select a named viewport preset to delete it with confirmation.': '选择已命名的视口预设，确认后删除。',
 'Manage named bookmarks in the viewport Show menu.': '在视窗的显示菜单管理命名书签。',
 'Show evaluation, synchronization and total times in this viewport.':
     '在当前视图显示求值、同步和总耗时。',
 'Global preference for measured playback FPS on the current frame line. Visible during playback.':
     '修改全局首选项。在播放时将实际帧率显示在当前帧一行。',
 'Toggle general text in this viewport, including object details, frame and view information.':
     '切换当前视图的常规文本，包括物体信息、帧号和视图信息。',
 'Toggle the world axes in this viewport. Restore its previous axis combination when available.':
     '切换当前视图的世界坐标轴。重新打开时优先恢复此视图上次的轴组合。',
 'Show Blender statistics in this viewport, including selected and total mesh counts.':
     '显示当前视图的 Blender 统计，包括网格选中数量和总数。',
 'Global preference for simple viewport axes. Replaces interactive navigation when enabled.':
     '修改全局首选项。启用简易视图轴时会关闭交互式导航器。',
 'Global preference for the Blender navigation gizmo. Replaces simple axes when enabled.':
     '修改全局首选项。启用 Blender 交互式导航器时会关闭简易视图轴。',
 'Allow the Adjust Last Operation panel in this viewport after supported operations.':
     '允许在当前视图完成支持的操作后显示“调整上一步操作”面板。',
 'An active camera is required': '需要活动摄影机',
 'This HUD setting requires a supported 3D viewport': '此项抬头显示需要可用的 3D 视图',
 'Enable gizmos and navigation in this viewport first': '请先启用此视图的 gizmo 和导航控件',
 'Toggle viewport text, statistics, performance and AxisMeld readouts. Keep individual settings.': '切换此视图的文字、统计、性能和 AxisMeld 读数，保留各项设置。',
 'Enable overlays in this viewport first': '请先启用此视图的叠加显示',
 'Enable general text in this viewport first': '请先启用此视图的文本叠加',
 'Enable Current Frame + Object first': '请先启用“当前帧和物体名”',
 'Camera data is read-only': '摄影机数据为只读',
 'Run an adjustable operation in this viewport first': '请先在此视图执行可调整参数的操作',
 'Changes only the objects in this viewport’s Local View. Keeps selection and empty isolation.':
     '只更改当前视口的隔离成员。保留选择，移除最后一个对象后仍处于隔离状态。',
 'Changes visibility in this viewport only. All and None affect object types only.':
     '仅更改当前视口的显示。全部和无只影响对象类型。',
 'Custom property source context or object changed': '自定义属性的来源上下文或对象已改变',
 'No supported custom property on the active object': '活动对象上没有支持的自定义属性',
 'Selected custom property is missing or unsupported': '所选自定义属性已丢失或类型不受支持',
 'Custom property value is invalid for the selected type': '自定义属性值不符合所选类型',
 'Choose a unique non-reserved property name': '请选择唯一且非保留的属性名称',
 'Unknown property navigation target': '未知的属性导航目标',
 'Property navigation requires the graphical application': '属性导航需要图形界面',
 'Property navigation requires a live 3D viewport in the source window': '属性导航需要来源窗口中有效的三维视窗',
 'Requires an active selected object in the source view layer': '需要来源视图层中的活动选中对象',
 'The active object has no native Modifier Properties context': '当前活动对象没有原生修改器属性页',
 'No visible unpinned or same-object-pinned Properties editor in this window': '当前窗口没有可见的未固定或固定到同一对象的属性编辑器',
 'Property navigation source or editor is unavailable': '属性导航的来源或编辑器不可用',
 'Navigate native Blender properties in an existing editor; preserve pins and scene data': '在已有编辑器中打开 Blender 原生属性，保留固定状态和场景数据',
 'Absolute vertex-normal vector settings not implemented': '尚未实现顶点法向的绝对向量设置',
 'Activate the Blender Box Select tool': '激活 Blender 框选工具',
 'Activate the registered Blender tool; subsequent viewport strokes perform edits. Poly Build is not the complete Maya Quad Draw/Append/Target Weld workflow.': (
     '激活 Blender 工具后，在视窗中绘制即可编辑。多边形构建与 Maya 的四边形绘制、附加到多边形和目标焊接流程有差异。'),
 'Activates the native combined move/rotate/scale gizmo; Maya tool-specific manipulator options differ.': '激活原生移动/旋转/缩放组合操纵器；与 '
                                                                                                          'Maya '
                                                                                                          '各工具的操纵器选项有差异。',
 'Active mesh and one selected curve; native local-axis curve deformation, not multi-wire/dropoff nodes. Parameters: Edit > Adjust Last Operation and native Modifier properties.': '需要活动网格和一个选中曲线；使用原生局部轴曲线变形，不包含多线或衰减节点。参数位于“编辑 '
                                                                                                                                                                                    '> '
                                                                                                                                                                                    '调整上一步操作”及原生修改器属性。',
 'Active mesh receives relative keys from equal indexed topology; first target influence is 1. Source targets remain. World-space target coordinates are converted to source local space.': '活动网格从索引拓扑一致的目标接收相对形态键；首个目标影响为 '
                                                                                                                                                                                            '1，源目标保留。目标的世界坐标转换到源网格的局部空间。',
 'Active path curve uses the other selected curve as a bevel profile; creates evaluated curve geometry, not a Maya NURBS surface patch or its path parameterization.': '活动路径曲线以另一个选中曲线为倒角轮廓；生成求值后的曲线几何，不生成 '
                                                                                                                                                                       'Maya '
                                                                                                                                                                       'NURBS '
                                                                                                                                                                       '曲面片或其路径参数化。',
 'Active source, one selected mesh target; nearest surface point with 0.05 offset. Parameters: Edit > Adjust Last Operation and native Modifier properties.': '需要活动源对象和一个选中网格目标；使用最近表面点，偏移为 '
                                                                                                                                                              '0.05。参数位于“编辑 '
                                                                                                                                                              '> '
                                                                                                                                                              '调整上一步操作”及原生修改器属性。',
 'Add Decimate modifier to active Mesh; default ratio 50 percent': '为活动网格添加精简修改器；默认比例为 50%。',
 'Add Mirror modifier to active Mesh; default X bisect and merge': '为活动网格添加镜像修改器；默认沿 X 轴切分并合并。',
 'Add Subdivision Surface modifier to active Mesh; other selected objects are unchanged': '为活动网格添加表面细分修改器；其他选中对象保持不变。',
 'Add Voxel Remesh modifier to active Mesh; original mesh remains': '为活动网格添加体素重构修改器；原始网格保留。',
 'Add one configured Blender modifier to the active editable mesh; geometry evaluation and input compatibility are checked. Parameters remain editable in Modifiers.': '为活动可编辑网格添加一个已配置的 '
                                                                                                                                                                       'Blender '
                                                                                                                                                                       '修改器；检查几何求值与输入兼容性，参数仍可在修改器中编辑。',
 'Additional camera types depend on plugin registration': '其他相机类型依赖插件注册',
 'Additional light types depend on plugin registration': '其他灯光类型依赖插件注册',
 'Adds a native spline at the 3D Cursor; this is primitive creation, not the complete Maya interactive CV/EP tool.': '在三维游标处添加原生样条；这是基本体创建，不是完整的 '
                                                                                                                     'Maya '
                                                                                                                     '交互式控制顶点/编辑点工具。',
 'Assembly types require registered capabilities': '装配类型需要已注册的能力',
 'Asset members require current scene containers; None remains a fixed action': '资产成员需要当前场景容器；“无”仍为固定操作。',
 'Attribute-set and source/target transfer adaptation not implemented': '尚未适配属性集及源/目标传递',
 'Bake set members require current scene sets': '烘焙集成员需要当前场景集合',
 'Bakes local single-user static mesh modifier stacks with native Apply. Non-deformer baking preserves OnlyDeform modifiers and requires topology modifiers to precede them; shared data, shape keys, animation/drivers/NLA, overrides, Collision application, disabled modifiers and interleaved stacks are unavailable. No Maya DG nodes are deleted.': '使用原生“应用”烘焙本地单用户静态网格的修改器堆栈。非变形器烘焙保留 '
                                                                                                                                                                                                                                                                                                                                                          'OnlyDeform '
                                                                                                                                                                                                                                                                                                                                                          '修改器，并要求拓扑修改器位于其前；共享数据、形态键、动画/驱动器/NLA、覆盖数据、碰撞修改器应用、禁用修改器及交错堆栈均不可用。不会删除 '
                                                                                                                                                                                                                                                                                                                                                          'Maya '
                                                                                                                                                                                                                                                                                                                                                          '依赖图节点。',
 'Bezier handle constraint; Blender aligned/free handles do not reproduce all Maya anchor-length and NURBS CV-hardness rules.': '贝塞尔控制柄约束；Blender '
                                                                                                                                '对齐/自由控制柄不能复现全部 '
                                                                                                                                'Maya '
                                                                                                                                '锚点长度和 '
                                                                                                                                'NURBS '
                                                                                                                                '控制顶点硬度规则。',
 'Binds active mesh to one selected target mesh. Target deformation drives source after binding; topology must remain stable. Parameters: Edit > Adjust Last Operation and native Modifier properties.': '将活动网格绑定到一个选中目标网格。绑定后目标变形驱动源网格，拓扑必须保持稳定。参数位于“编辑 '
                                                                                                                                                                                                         '> '
                                                                                                                                                                                                         '调整上一步操作”及原生修改器属性。',
 'Blender Apply bakes transforms into data; not exact Maya Freeze. Native multi-user confirmation is retained.': 'Blender“应用”将变换烘焙进数据，并不完全等同于 '
                                                                                                                 'Maya '
                                                                                                                 '冻结变换；保留原生多用户确认流程。',
 'Blender Batch Rename patterns and current selected-object targets; hierarchy is not implicitly selected.': '使用 '
                                                                                                             'Blender '
                                                                                                             '批量重命名模式和当前选中对象作为目标；不会隐式选择层级。',
 'Blender Beautify Faces; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                               '美化面；使用原生拓扑与参数，不包含 Maya '
                                                                                               '构建历史。',
 'Blender Bridge Edge Loops; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                                  '桥接循环边；使用原生拓扑与参数，不包含 '
                                                                                                  'Maya 构建历史。',
 'Blender Circularize; native topology and parameters, without Maya construction history.': 'Blender 圆形化；使用原生拓扑与参数，不包含 '
                                                                                            'Maya 构建历史。',
 'Blender Clear Freestyle Edge; native topology and parameters, without Maya construction history.': 'Blender 清除 '
                                                                                                     'Freestyle '
                                                                                                     '边标记；使用原生拓扑与参数，不包含 '
                                                                                                     'Maya 构建历史。',
 'Blender Clear Freestyle Face; native topology and parameters, without Maya construction history.': 'Blender 清除 '
                                                                                                     'Freestyle '
                                                                                                     '面标记；使用原生拓扑与参数，不包含 '
                                                                                                     'Maya 构建历史。',
 'Blender Collapse Edges; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                               '塌陷边；使用原生拓扑与参数，不包含 Maya '
                                                                                               '构建历史。',
 'Blender Collections are organization/linking sets, not Maya transform groups or exclusive partitions.': 'Blender '
                                                                                                          '集合用于组织和链接，并非 '
                                                                                                          'Maya '
                                                                                                          '变换组或互斥分区。',
 'Blender Connect Vertex Pairs; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                                     '连接顶点对；使用原生拓扑与参数，不包含 '
                                                                                                     'Maya 构建历史。',
 'Blender Connect Vertex Path; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                                    '连接顶点路径；使用原生拓扑与参数，不包含 '
                                                                                                    'Maya 构建历史。',
 'Blender Delete Edge Loop; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                                 '删除循环边；使用原生拓扑与参数，不包含 '
                                                                                                 'Maya 构建历史。',
 'Blender Dissolve Edges; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                               '融并边；使用原生拓扑与参数，不包含 Maya '
                                                                                               '构建历史。',
 'Blender Dissolve Faces; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                               '融并面；使用原生拓扑与参数，不包含 Maya '
                                                                                               '构建历史。',
 'Blender Dissolve Vertices; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                                  '融并顶点；使用原生拓扑与参数，不包含 '
                                                                                                  'Maya 构建历史。',
 'Cannot fit the workspace in this window': '当前窗口容纳不下该工作区布局。',
 'Finish or cancel the active cut first': '请先确认或取消当前的多切割。',
 'Finish or cancel the active cut before switching to this workspace':
     '当前刀线无法转到该工作区。请先按 Q 确认或按 Esc 放弃刀线。',
 'Isolated geometry changed, restart the cut': '独立显示的网格已改变，请重新开始多切割。',
 'Cannot duplicate linked or overridden edit meshes': '无法在编辑模式下复制链接或库覆盖网格。',
 'Duplicate is outside the current view layer': '副本不在当前视图层中。',
 'Objects duplicated, but set identities could not be updated': '已复制物体，未能更新选择集标识。',
 'In Mesh Edit Mode, duplicate whole objects and keep the original components selected.':
     '网格编辑时复制整个物体，原组件保持选中。',
 'Duplicate the selected mesh components in place and select their copies.':
     '在原位复制选中的点、边或面，并选中新组件。',
 'Duplicate the entire object for each edited mesh with selected components. Keep editing the original selection.':
     '复制有选中组件的整个物体，继续编辑原来的选区。',
 'Blender Duplicate Faces in Place; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                                         '原位复制面；使用原生拓扑与参数，不包含 '
                                                                                                         'Maya 构建历史。',
 'Blender Edit Mesh crease overlay controls edge and vertex creases together; Maya has separate switches.': 'Blender '
                                                                                                            '网格编辑的折痕叠加同时控制边与顶点折痕；Maya '
                                                                                                            '分别设置开关。',
 'Blender Edit Mesh separation; loose parts are connected shells, not Maya DAG history.': '使用 Blender '
                                                                                          '网格编辑分离；松散部分指相连壳体，不包含 Maya '
                                                                                          'DAG 历史。',
 'Blender Extract Faces (Separate); native topology and parameters, without Maya construction history.': 'Blender '
                                                                                                         '提取面（分离）；使用原生拓扑与参数，不包含 '
                                                                                                         'Maya 构建历史。',
 'Blender Face Strength: Medium; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                                      '面强度：中；使用原生拓扑与参数，不包含 '
                                                                                                      'Maya 构建历史。',
 'Blender Face Strength: Strong; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                                      '面强度：强；使用原生拓扑与参数，不包含 '
                                                                                                      'Maya 构建历史。',
 'Blender Face Strength: Weak; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                                    '面强度：弱；使用原生拓扑与参数，不包含 '
                                                                                                    'Maya 构建历史。',
 'Blender Fill Holes; native topology and parameters, without Maya construction history.': 'Blender 填充孔洞；使用原生拓扑与参数，不包含 '
                                                                                           'Maya 构建历史。',
 'Blender Fill; native topology and parameters, without Maya construction history.': 'Blender 填充；使用原生拓扑与参数，不包含 Maya '
                                                                                     '构建历史。',
 'Blender Flatten; native topology and parameters, without Maya construction history.': 'Blender 压平；使用原生拓扑与参数，不包含 Maya '
                                                                                        '构建历史。',
 'Blender Grid Fill; native topology and parameters, without Maya construction history.': 'Blender 栅格填充；使用原生拓扑与参数，不包含 '
                                                                                          'Maya 构建历史。',
 'Blender Icosphere adaptation only; not the full Maya Platonic Solid family': '仅适配 Blender 棱角球，并非完整的 Maya 柏拉图多面体系列。',
 'Blender Intersect Faces; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                                '相交面；使用原生拓扑与参数，不包含 '
                                                                                                'Maya 构建历史。',
 'Blender Keep Transform on current Object selection only': '仅对当前对象选区使用 Blender 保持变换',
 'Blender Knife adaptation; Maya Multi-Cut behavior differs': '使用 Blender 切割工具，操作与 Maya 多切割有差异。',
 'Blender Laplacian Smooth Vertices; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                                          '拉普拉斯平滑顶点；使用原生拓扑与参数，不包含 '
                                                                                                          'Maya 构建历史。',
 'Toggle isolation in this viewport. To save the group with the scene, choose Bookmark Current Objects.':
     '切换当前视窗的独立显示。要把这组对象随场景保存，请选择“为当前对象建立书签”。',
 'Requires Isolate Select in Object Mode. Auto Load Selected Objects takes priority.':
     '请先在物体模式下启用独立显示。自动加载选定对象优先。',
 'Blender Make Edge / Face; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                                 '创建边/面；使用原生拓扑与参数，不包含 '
                                                                                                 'Maya 构建历史。',
 'Blender Mark Freestyle Edge; native topology and parameters, without Maya construction history.': 'Blender 标记 '
                                                                                                    'Freestyle '
                                                                                                    '边；使用原生拓扑与参数，不包含 '
                                                                                                    'Maya 构建历史。',
 'Blender Mark Freestyle Face; native topology and parameters, without Maya construction history.': 'Blender 标记 '
                                                                                                    'Freestyle '
                                                                                                    '面；使用原生拓扑与参数，不包含 '
                                                                                                    'Maya 构建历史。',
 'Blender Merge by Distance; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                                  '按距离合并；使用原生拓扑与参数，不包含 '
                                                                                                  'Maya 构建历史。',
 'Blender POINT/CORNER color attributes, not Maya per-instance color sets. Management uses Object mode; Set Color affects the active object or selected Edit-domain elements.': '使用 '
                                                                                                                                                                                'Blender '
                                                                                                                                                                                'POINT/CORNER '
                                                                                                                                                                                '颜色属性，并非 '
                                                                                                                                                                                'Maya '
                                                                                                                                                                                '的逐实例颜色集。管理操作使用对象模式；设置颜色影响活动对象或选中的编辑域元素。',
 'Blender Poke Faces; native topology and parameters, without Maya construction history.': 'Blender 戳面；使用原生拓扑与参数，不包含 '
                                                                                           'Maya 构建历史。',
 'Blender Poly Build adaptation; not Maya Append or Quad Draw algorithms': '使用 Blender 多边形构建，算法与 Maya 的附加到多边形和四边形绘制有差异。',
 'Blender Poly Build adaptation; not Maya Quad Draw algorithm': '适配 Blender 多边形构建，不采用 Maya 四边形绘制算法。',
 'Blender Poly Build; Maya Append behavior is not reproduced exactly': '使用 Blender 多边形构建，操作与 Maya 的附加到多边形有差异。',
 'Blender Quadrangulate; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                              '四边形化；使用原生拓扑与参数，不包含 Maya '
                                                                                              '构建历史。',
 'Blender QuadriFlow, not Maya Retopologize. Opens native parameters and requires valid manifold input.': '使用 Blender '
                                                                                                          'QuadriFlow，并非 '
                                                                                                          'Maya '
                                                                                                          '重拓扑。打开原生参数，且要求有效的流形输入。',
 'Blender Reduce; native topology and parameters, without Maya construction history.': 'Blender 精简；使用原生拓扑与参数，不包含 Maya '
                                                                                       '构建历史。',
 'Blender Relax Edge Loops; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                                 '松弛循环边；使用原生拓扑与参数，不包含 '
                                                                                                 'Maya 构建历史。',
 'Blender Smooth Subdivide; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                                 '平滑细分；使用原生拓扑与参数，不包含 '
                                                                                                 'Maya 构建历史。',
 'Blender Smooth Vertices; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                                '平滑顶点；使用原生拓扑与参数，不包含 '
                                                                                                'Maya 构建历史。',
 'Blender Solid viewport; uses Blender object shading': 'Blender 实体视窗；使用 Blender 对象着色。',
 'Blender Space Edge Loops Evenly; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                                        '均匀排列循环边；使用原生拓扑与参数，不包含 '
                                                                                                        'Maya 构建历史。',
 'Blender Split Faces by Edges; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                                     '按边拆分面；使用原生拓扑与参数，不包含 '
                                                                                                     'Maya 构建历史。',
 'Blender Split Selected Edges; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                                     '拆分选中边；使用原生拓扑与参数，不包含 '
                                                                                                     'Maya 构建历史。',
 'Blender Split Selection; native topology and parameters, without Maya construction history.': 'Blender '
                                                                                                '拆分选区；使用原生拓扑与参数，不包含 '
                                                                                                'Maya 构建历史。',
 'Blender Subdivide; native topology and parameters, without Maya construction history.': 'Blender 细分；使用原生拓扑与参数，不包含 '
                                                                                          'Maya 构建历史。',
 'Blender Symmetrize; native topology and parameters, without Maya construction history.': 'Blender 对称化；使用原生拓扑与参数，不包含 '
                                                                                           'Maya 构建历史。',
 'Blender Triangulate; native topology and parameters, without Maya construction history.': 'Blender 三角化；使用原生拓扑与参数，不包含 '
                                                                                            'Maya 构建历史。',
 'Blender Unsubdivide; native topology and parameters, without Maya construction history.': 'Blender 反细分；使用原生拓扑与参数，不包含 '
                                                                                            'Maya 构建历史。',
 'Blender Wireframe viewport': 'Blender 线框视窗',
 'Blender bevel profile, overlap and miter behavior; interactive native operator.': '使用 Blender '
                                                                                    '倒角轮廓、重叠和斜接行为；由交互式原生操作执行。',
 'Blender control-net subdivision; not exact shape-preserving knot/isoparm insertion.': '使用 Blender '
                                                                                        '控制网格细分，不是严格保持形状的节点/等参线插入。',
 'Blender custom-normal, face-area or corner-angle weighting.': '使用 Blender 自定义法向、面面积或顶角加权。',
 'Blender face dots are visible with face selection in non-X-Ray solid shading; no Maya Object-mode dots.': '在关闭透视的实体着色中，选择面时显示 '
                                                                                                            'Blender '
                                                                                                            '面中心点；没有 '
                                                                                                            'Maya '
                                                                                                            '对象模式下的面中心点。',
 'Blender face-distortion analysis colors non-planarity by its native angular thresholds; not Maya binary non-planar highlighting. Uses the current scene analysis thresholds and requires non-translucent X-Ray.': 'Blender '
                                                                                                                                                                                                                    '面畸变分析按原生角度阈值为非共面程度着色，并非 '
                                                                                                                                                                                                                    'Maya '
                                                                                                                                                                                                                    '二元非平面高亮。使用当前场景分析阈值，且要求关闭半透明透视。',
 'Blender has no generic action to complete the current tool': 'Blender 没有完成当前工具交互的通用操作',
 'Blender index sorting; does not transfer vertex correspondence from another mesh.': '使用 Blender '
                                                                                      '索引排序；不会从另一个网格传递顶点对应关系。',
 'Blender linked object data instance; arbitrary Maya Duplicate Special arrays/history are not implied.': '创建 Blender '
                                                                                                          '链接对象数据实例；不表示已支持任意 '
                                                                                                          'Maya '
                                                                                                          '特殊复制阵列或历史。',
 'Blender merge target; First/Last require visible selected vertex history.': '使用 Blender 合并目标；“首个/末个”需要可见的选中顶点历史。',
 'Blender native Open file selector; confirms explicitly': 'Blender 原生打开文件选择器；需要显式确认。',
 'Blender native Save As file selector; confirms explicitly': 'Blender 原生另存为文件选择器；需要显式确认。',
 'Blender objects carry transforms; this excludes Maya transform-only DAG nodes.': 'Blender 对象承载变换；不包括 Maya 仅含变换的 DAG '
                                                                                   '节点。',
 'Blender per-view-layer display. Show Last Hidden tracks AxisMeld hides; Untemplate restores selected or the last templated batch and its saved flags.': '使用 '
                                                                                                                                                          'Blender '
                                                                                                                                                          '各视图层显示。“显示上次隐藏”跟踪 '
                                                                                                                                                          'AxisMeld '
                                                                                                                                                          '隐藏操作；“取消模板”恢复选中对象或上次模板批次及保存的标记。',
 'Blender persistent Knife tool; Maya Multi-Cut behavior differs': '持续使用 Blender 切割工具，操作与 Maya 多切割有差异。',
 'Blender persistent Loop Cut tool': 'Blender 持续环切工具',
 'Blender persistent Offset Edge Loop Cut tool': 'Blender 持续偏移环切工具',
 'Blender split/custom normals and sharp-edge attributes; sharp flags do not override all custom normals, and split/merge are not Maya persistent normal locks.': '使用 '
                                                                                                                                                                  'Blender '
                                                                                                                                                                  '分离/自定义法向及锐边属性；锐边标记不会覆盖全部自定义法向，分离/合并也不代表 '
                                                                                                                                                                  'Maya '
                                                                                                                                                                  '持续法向锁定。',
 'Blender topology/threshold selection; use Adjust Last Operation for available parameters.': '使用 Blender '
                                                                                              '拓扑/阈值选择；可用参数见“调整上一步操作”。',
 'Blender wildcard names in the current view layer.': '在当前视图层使用 Blender 通配符名称',
 'Bounded one-time deform weights adapter; see Skin weight cleanup design': '有界的一次性变形权重适配；见蒙皮权重清理设计。',
 'Captured object attribute editor not implemented': '尚未实现已捕获对象的属性编辑器',
 'Captured-target data bridge not implemented; active-object data is not substituted': '尚未实现绑定到已捕获目标的数据桥接；不会用活动对象数据替代。',
 'Captured-target material editor not implemented': '尚未实现绑定到已捕获目标的材质编辑器',
 'Captured-target selection transaction not implemented': '尚未实现绑定到已捕获目标的选择事务',
 'Change current 3D View normal overlay length only.': '仅改变当前三维视图法向叠加线的长度。',
 'Changes Euler order while preserving the current local transform; animation curves are not resampled.': '更改欧拉旋转顺序并保留当前局部变换；不会重新采样动画曲线。',
 'Changes current-view-layer visibility; deforming geometry means mesh/curve/surface with enabled deformation modifiers.': '改变当前视图层可见性；变形几何指带有启用的变形修改器的网格、曲线或曲面。',
 'Clear the current Blender selection domain': '清除当前 Blender 选择域',
 'Clears Blender local location/rotation/scale, retaining deltas and parenting.': '清除 Blender 局部位置/旋转/缩放，保留增量变换和父子关系。',
 'Color Blender explicitly marked sharp edges in Edit Mesh; does not isolate hard/soft edges or alter normals.': '在网格编辑模式下为 '
                                                                                                                 'Blender '
                                                                                                                 '显式标记的锐边着色；不隔离硬/软边，也不改变法向。',
 'Complete cleanup selection and options not implemented': '尚未实现完整清理选择及选项',
 'Component-domain detach dispatch not implemented': '尚未实现组件域分离分派',
 'Configure the active Mesh operation; confirmation creates one undo step': '配置活动网格操作；确认后产生一个撤销步骤。',
 'Connect selected compatible endpoints/control rows within the edit object; no Maya tangent-alignment or cross-object rebuild.': '连接编辑对象内部选中且兼容的端点/控制点行；不实现 '
                                                                                                                                  'Maya '
                                                                                                                                  '切线对齐或跨对象重建。',
 'Convert the active Blender color attribute between POINT/CORNER and FLOAT_COLOR/BYTE_COLOR; not Maya color-set representation/per-instance options.': '在 '
                                                                                                                                                        'POINT/CORNER '
                                                                                                                                                        '与 '
                                                                                                                                                        'FLOAT_COLOR/BYTE_COLOR '
                                                                                                                                                        '之间转换活动 '
                                                                                                                                                        'Blender '
                                                                                                                                                        '颜色属性；不实现 '
                                                                                                                                                        'Maya '
                                                                                                                                                        '颜色集表示或逐实例选项。',
 'Converts evaluated Blender data; modifiers and original data may be replaced.': '转换求值后的 Blender 数据；修改器和原始数据可能被替换。',
 'Converts selected Blender mesh elements by containment or selected-region boundary.': '按包含关系或选区边界转换选中的 Blender 网格元素。',
 'Copies named string/number/boolean custom properties from active source to selected editable objects, creating missing keys. Any target non-scalar name collision or override disables the whole action; arrays, connections and Maya typed attributes are excluded.': '将命名的字符串/数值/布尔自定义属性从活动源复制到选中可编辑对象，并创建缺失属性。任一目标存在同名非标量属性或覆盖数据时禁用整个操作；不包含数组、连接及 '
                                                                                                                                                                                                                                                                         'Maya '
                                                                                                                                                                                                                                                                         '类型化属性。',
 'Copies selected editable objects successfully before native deletion; one geometry undo.': '成功复制选中可编辑对象后才执行原生删除；形成一次几何撤销。',
 'Copy/instance choice and Duplicate Special transform settings are not implemented; Duplicate Linked always shares object data': '尚未实现复制/实例选择及特殊复制的变换设置；链接复制始终共享对象数据。',
 'Create a Blender primitive at the 3D Cursor with Blender dimensions, topology and mode rules': '在三维游标处创建 Blender '
                                                                                                 '基本体，遵循 Blender '
                                                                                                 '尺寸、拓扑和模式规则。',
 'Creates a 3 by 3 by 3 cage in object space and offsets its upper region; edit cage control points for further shaping. Parameters: Edit > Adjust Last Operation and native Modifier properties.': '在对象空间创建 '
                                                                                                                                                                                                    '3×3×3 '
                                                                                                                                                                                                    '笼体并偏移其上部；可编辑笼体控制点进一步塑形。参数位于“编辑 '
                                                                                                                                                                                                    '> '
                                                                                                                                                                                                    '调整上一步操作”及原生修改器属性。',
 'Creates a Blender Empty parent and preserves world transforms; Collections are not used as DAG groups.': '创建 Blender '
                                                                                                           '空物体父级并保留世界变换；不使用集合充当 '
                                                                                                           'DAG 组。',
 'Creates a Blender polygon primitive with a level-2 Catmull-Clark modifier; Maya hierarchical subdivision components are not reproduced.': '创建带二级 '
                                                                                                                                            'Catmull-Clark '
                                                                                                                                            '修改器的 '
                                                                                                                                            'Blender '
                                                                                                                                            '多边形基本体；不复现 '
                                                                                                                                            'Maya '
                                                                                                                                            '层级细分组件。',
 'Creates a linked Clouds texture in global coordinates; no UV dependency. Parameters: Edit > Adjust Last Operation and native Modifier properties.': '在全局坐标中创建已链接的云纹理，不依赖 '
                                                                                                                                                      'UV。参数位于“编辑 '
                                                                                                                                                      '> '
                                                                                                                                                      '调整上一步操作”及原生修改器属性。',
 'Creates a native Blender primitive at the 3D Cursor with native dimensions, Z-up and topology.': '在三维游标处创建原生 Blender '
                                                                                                   '基本体，使用原生尺寸、Z '
                                                                                                   '轴向上及拓扑。',
 'Creates the named native Blender object at the 3D Cursor; no Maya construction-node network.': '在三维游标处创建指定原生 Blender '
                                                                                                 '对象；不建立 Maya 构建节点网络。',
 'Creation unavailable': '创建不可用',
 'Current Blender recent-file history': '当前 Blender 最近文件历史',
 'Current Blender viewport overlay; not Maya per-object display. Component indices share one Edit Mesh switch; sharp-edge colors differ from Maya soft-edge display': '控制当前 '
                                                                                                                                                                      'Blender '
                                                                                                                                                                      '视窗叠加，不是 '
                                                                                                                                                                      'Maya '
                                                                                                                                                                      '逐对象显示。组件索引共用一个网格编辑开关；锐边颜色与 '
                                                                                                                                                                      'Maya '
                                                                                                                                                                      '软边显示不同。',
 'Current solid viewport color source toggles VERTEX/MATERIAL; not Maya color-material blend modes.': '在 '
                                                                                                      'VERTEX/MATERIAL '
                                                                                                      '之间切换当前实体视窗的颜色来源，不实现 '
                                                                                                      'Maya 颜色材质混合模式。',
 'Current viewport shading; not Maya per-object polygon display': '控制当前视窗着色，不是 Maya 逐对象多边形显示。',
 'Decimate modifier on the captured Mesh; default ratio 50 percent': '在已捕获网格上使用精简修改器；默认比例为 50%。',
 'Decimate modifier on the captured Mesh; default ratio 50 percent; confirmation applies parameters': '在已捕获网格上使用精简修改器；默认比例为 '
                                                                                                      '50%；确认后应用参数。',
 'Deselect eligible objects, components or control points in the source viewport': '在原视区中取消选择符合条件的对象、组件或控制点。',
 'Destructive Blender voxel remeshing using the mesh voxel-size setting; attributes may be lost.': '使用网格体素尺寸设置执行破坏式 '
                                                                                                   'Blender '
                                                                                                   '体素重构；属性可能丢失。',
 'Distributes selected static unparented unconstrained objects with zero delta location along one non-degenerate static standalone curve. Uses persistent native Follow Path constraints; resets base locations and preserves scales. Parent/constraint/modifier/bevel/taper/animation networks are unavailable. Closed splines use non-overlapping parameter fractions.': '沿一条非退化、静态且独立的曲线分布选中的静态对象；对象须无父级、无约束且增量位置为零。使用持续原生跟随路径约束，重置基础位置并保留缩放；不支持父级、约束、修改器、倒角、锥化或动画网络。闭合样条使用不重叠的参数比例。',
 'Maya isolate bookmarks use scene sets shared by all panels. Blender has no matching bookmark source.': 'Maya 隔离书签保存在场景集里，所有面板共用。Blender 暂无对应的书签来源。',
 'Edit Mesh Boolean between selected and unselected face regions; not object operands.': '在选中与未选中面区域之间执行网格编辑布尔，不使用对象作为运算对象。',
 'Edits native curve data. Offset affects 2D output geometry rather than creating an independent Maya offset curve; resolution only changes sampling.': '编辑原生曲线数据。偏移影响二维输出几何，不会创建独立的 '
                                                                                                                                                        'Maya '
                                                                                                                                                        '偏移曲线；分辨率仅改变采样。',
 'Edits only the named Blender viewport/tool setting; no geometry or temporary hold-key emulation.': '仅编辑指定的 Blender '
                                                                                                     '视窗/工具设置；不改变几何，也不模拟临时持键。',
 'Edits scalar custom properties on the active Blender object, not Maya attribute connections or compound attributes.': '编辑活动 '
                                                                                                                        'Blender '
                                                                                                                        '对象的标量自定义属性，不处理 '
                                                                                                                        'Maya '
                                                                                                                        '属性连接或复合属性。',
 'Empty Object Mode only': '仅适用于空选区对象模式',
 'Enables Blender vertex, edge and face domains together; face-corner selection is separate data, not an interactive domain.': '同时启用 '
                                                                                                                               'Blender '
                                                                                                                               '顶点、边与面选择域；面角选择是独立数据，不是交互选择域。',
 'English interface': '英文界面',
 'Enters Blender Curve, Surface or Lattice Edit Mode.': '进入 Blender 曲线、曲面或晶格编辑模式。',
 'Exact Boolean modifier; requires exactly two selected Meshes; originals remain': '精确布尔修改器；要求恰好选中两个网格，原始对象保留。',
 'Exactly two selected meshes; add an Exact Boolean with an explicit operand. Original objects and visibility remain; reverse modifies the other mesh. Modifier evaluation is checked before committing one undo step.': '恰好选中两个网格；添加具有明确运算对象的精确布尔。原始对象及可见性保持；反向操作修改另一个网格。提交一个撤销步骤前检查修改器求值。',
 'Existing Blender Edit Mesh adaptation; native requirements and component-domain scope apply': '使用已有 Blender '
                                                                                                '网格编辑适配；遵循原生要求和组件域范围。',
 'Existing Hypergraph panels require the current panel registry': '现有超级图面板需要当前面板注册表',
 'Existing Object selection required; target identity checked before dispatch': '需要已有对象选区；分派前核验目标身份。',
 'Extracting curves from surface boundaries and isoparms is not implemented': '尚未实现从曲面边界及等参线提取曲线',
 'Factory, user and module workspace registrations require a workspace provider': '出厂、用户及模块工作区注册需要工作区提供器',
 'First create a Curve and enter Edit. Native Draw creates a freehand Bezier fit or Poly spline using native paint settings and error tolerance; it does not create a Maya EP-interpolated NURBS curve. Strokes own confirmation and undo.': '先创建曲线并进入编辑模式。原生绘制按原生绘画设置和误差容限创建手绘贝塞尔拟合或多段线样条，不创建 '
                                                                                                                                                                                                                                             'Maya '
                                                                                                                                                                                                                                             '编辑点插值 '
                                                                                                                                                                                                                                             'NURBS '
                                                                                                                                                                                                                                             '曲线。每个笔画自行负责确认与撤销。',
 'First create a Curve and enter Edit; choose NURBS for BPoint CV extension or Bezier for anchor/handle editing. Native Pen extends selected spline endpoints; no automatic new-object lifecycle, EP interpolation or arc solver.': '先创建曲线并进入编辑模式；NURBS '
                                                                                                                                                                                                                                    '用于 '
                                                                                                                                                                                                                                    'BPoint '
                                                                                                                                                                                                                                    '控制顶点延伸，贝塞尔用于锚点/控制柄编辑。原生钢笔延伸选中样条端点，不提供自动新对象生命周期、编辑点插值或圆弧解算器。',
 'Frame selected items in the source viewport': '在源视窗框显选中项',
 'Frame the source Blender viewport': '框显源 Blender 视窗内容',
 'Frames selected Blender elements across quad regions; child handling follows native selection.': '在四视图区域中框显选中的 '
                                                                                                   'Blender '
                                                                                                   '元素；子级处理遵循原生选择。',
 'Grow across mesh elements or curve and surface control points': '沿网格拓扑或曲线、曲面的控制点扩大选区',
 'Hierarchy prefix naming and target scope adaptation not implemented': '尚未适配层级前缀命名及目标范围',
 "Higher domains select incident components; lower domains retain the source components' vertices or edges.": '较高选择域选取相邻组件；较低选择域保留源组件的顶点或边。',
 'Hotbox unavailable': '热盒不可用',
 'Image plane actions require the live source camera': '图像平面操作需要实时源相机',
 'Image plane members require the live source camera': '图像平面成员需要实时源相机',
 'Interactive control-point extrusion; not a prescribed-length extension or a profile swept along a path.': '交互式控制点挤出；不是指定长度的延伸，也不是沿路径扫掠轮廓。',
 'Interactive deformer membership tool not implemented; assigning vertex weights is a different action': '尚未实现交互式变形器成员工具；分配顶点权重是另一项操作。',
 'Invert the current Blender selection domain': '反选当前 Blender 选择域',
 'Join selected editable Meshes into the active Mesh': '将选中可编辑网格合并到活动网格',
 'Join selected editable meshes into the active object; uses its transform and material slots.': '将选中可编辑网格合并到活动对象；使用其变换与材质槽。',
 'Linear native taper; not independent Maya start/end flare factors. Parameters: Edit > Adjust Last Operation and native Modifier properties.': '使用原生线性锥化，不提供 '
                                                                                                                                                'Maya '
                                                                                                                                                '独立起始/末端扩张系数。参数位于“编辑 '
                                                                                                                                                '> '
                                                                                                                                                '调整上一步操作”及原生修改器属性。',
 'Link active mesh material slots to other selected meshes; no spatial matching of Maya per-face shading sets.': '将活动网格材质槽链接到其他选中网格；不执行 '
                                                                                                                 'Maya '
                                                                                                                 '逐面着色集的空间匹配。',
 'Live camera instances; paintEffects/buildCartoonMenu.mel:68-88': '实时相机实例；paintEffects/buildCartoonMenu.mel:68-88',
 'Live pfxToon nodes after two fixed actions; paintEffects/buildCartoonMenu.mel:47-64': '两个固定操作之后的实时 pfxToon '
                                                                                        '节点；paintEffects/buildCartoonMenu.mel:47-64',
 'M1-P01: Maya symmetry settings are unavailable here': 'M1-P01：此处暂不支持 Maya 的对称设置',
 'M1-P03: Camera-based selection is unavailable here': 'M1-P03：此处暂不支持基于摄影机的选择',
 'M1-P03: Automatic camera-based selection is unavailable here': 'M1-P03：此处暂不支持自动基于摄影机的选择',
 'M1-P04: Preserving spacing while snapping is unavailable': 'M1-P04：捕捉时暂不支持保持组件间距',
 'M1-P05: Per-tool snap increments are unavailable here': 'M1-P05：此处暂不支持单独设置工具的捕捉步长',
 'M1-P05: Move tool snapping is unavailable in this menu': 'M1-P05：此菜单暂不支持设置移动工具的捕捉方式',
 'M1-P05: Relative snapping is unavailable in this menu': 'M1-P05：此菜单暂不支持相对捕捉',
 'M1-P06: Maya axis alignment is unavailable here': 'M1-P06：此处暂不支持 Maya 的轴向对齐设置',
 'M1-P07: Preselection highlighting is unavailable here': 'M1-P07：此处暂不支持选择前亮显',
 'M1-P07: Asset-centric selection is unavailable here': 'M1-P07：此处暂不支持以资产为中心进行选择',
 'M1-P07: Maya soft selection is unavailable here': 'M1-P07：此处暂不支持 Maya 的软选择',
 'M1-P08: Maya selection constraints are unavailable here': 'M1-P08：此处暂不支持 Maya 的选择约束',
 'M1-P08: Maya transform constraints are unavailable here': 'M1-P08：此处暂不支持 Maya 的变换约束',
 'M1-P08: Maya pivot settings are unavailable here': 'M1-P08：此处暂不支持 Maya 的枢轴设置',
 'M1-P08: Shift-drag extrusion is unavailable here': 'M1-P08：此处暂不支持按住 Shift 拖动挤出',
 'M1-P08: Shift-drag duplication is unavailable here': 'M1-P08：此处暂不支持按住 Shift 拖动复制',
 'M1-P08: Preserving child positions is unavailable in this menu': 'M1-P08：此菜单暂不支持保留子对象位置',
 'M1-P08: Maya Tweak Mode is unavailable here': 'M1-P08：此处暂不支持 Maya 的调整模式',
 'M1-P08: Live triad updates are unavailable here': 'M1-P08：此处暂不支持实时更新三轴架',
 'M1-P08: Maya free rotation is unavailable here': 'M1-P08：此处暂不支持 Maya 的自由旋转',
 'M1-P08: This menu cannot prevent negative scale': 'M1-P08：此菜单暂不支持防止负比例',
 'Activate the Move tool first': '请先启用移动工具',
 'Activate the Rotate tool first': '请先启用旋转工具',
 'Activate the Scale tool first': '请先启用缩放工具',
 'Activate Move, Rotate or Scale first': '请先启用移动、旋转或缩放工具',
 'M1-P09: UV edge loop selection is unavailable in this menu': 'M1-P09：此菜单暂不支持选择 UV 循环边',
 'M2-multi-component: Not implemented': 'M2-multi-component：尚未实现',
 'M2-vertex-face: Not implemented': 'M2-vertex-face：尚未实现',
 'M2c-P01: Maya interactive polygon creation adapter not implemented': 'M2c-P01：尚未实现 Maya 交互式多边形创建适配',
 'M2c-P02.cone: Read-only creation parameters not implemented': 'M2c-P02.cone：尚未实现只读创建参数',
 'M2c-P02.cube: Read-only creation parameters not implemented': 'M2c-P02.cube：尚未实现只读创建参数',
 'M2c-P02.cylinder: Read-only creation parameters not implemented': 'M2c-P02.cylinder：尚未实现只读创建参数',
 'M2c-P02.disc: Read-only creation parameters not implemented': 'M2c-P02.disc：尚未实现只读创建参数',
 'M2c-P02.gear: Read-only parameters not implemented': 'M2c-P02.gear：尚未实现只读参数',
 'M2c-P02.helix: Read-only parameters not implemented': 'M2c-P02.helix：尚未实现只读参数',
 'M2c-P02.pipe: Read-only parameters not implemented': 'M2c-P02.pipe：尚未实现只读参数',
 'M2c-P02.plane: Read-only creation parameters not implemented': 'M2c-P02.plane：尚未实现只读创建参数',
 'M2c-P02.platonic: Read-only parameters not implemented': 'M2c-P02.platonic：尚未实现只读参数',
 'M2c-P02.polygon: Read-only creation parameters not implemented': 'M2c-P02.polygon：尚未实现只读创建参数',
 'M2c-P02.prism: Read-only parameters not implemented': 'M2c-P02.prism：尚未实现只读参数',
 'M2c-P02.pyramid: Read-only parameters not implemented': 'M2c-P02.pyramid：尚未实现只读参数',
 'M2c-P02.quad_draw: Read-only parameters not implemented': 'M2c-P02.quad_draw：尚未实现只读参数',
 'M2c-P02.soccer_ball: Read-only parameters not implemented': 'M2c-P02.soccer_ball：尚未实现只读参数',
 'M2c-P02.sphere: Read-only creation parameters not implemented': 'M2c-P02.sphere：尚未实现只读创建参数',
 'M2c-P02.spherical_harmonics: Read-only parameters not implemented': 'M2c-P02.spherical_harmonics：尚未实现只读参数',
 'M2c-P02.super_ellipse: Read-only parameters not implemented': 'M2c-P02.super_ellipse：尚未实现只读参数',
 'M2c-P02.torus: Read-only creation parameters not implemented': 'M2c-P02.torus：尚未实现只读创建参数',
 'M2c-P02.ultra_shape: Read-only parameters not implemented': 'M2c-P02.ultra_shape：尚未实现只读参数',
 'M2c-P03.QuadDraw: Empty-selection Poly Build startup transaction not implemented': 'M2c-P03.QuadDraw：尚未实现空选区多边形构建工具的启动事务',
 'M2c-P03.gear: Maya creation workflow not implemented': 'M2c-P03.gear：尚未实现 Maya 创建工作流',
 'M2c-P03.helix: Maya creation workflow not implemented': 'M2c-P03.helix：尚未实现 Maya 创建工作流',
 'M2c-P03.pipe: Maya creation workflow not implemented': 'M2c-P03.pipe：尚未实现 Maya 创建工作流',
 'M2c-P03.polygon_display_all.border_edges: Maya creation workflow not implemented': 'M2c-P03.polygon_display_all.border_edges：尚未实现 '
                                                                                     'Maya 创建工作流',
 'M2c-P03.polygon_display_all.face_centers: Maya creation workflow not implemented': 'M2c-P03.polygon_display_all.face_centers：尚未实现 '
                                                                                     'Maya 创建工作流',
 'M2c-P03.polygon_display_all.face_normals: Maya creation workflow not implemented': 'M2c-P03.polygon_display_all.face_normals：尚未实现 '
                                                                                     'Maya 创建工作流',
 'M2c-P03.polygon_display_all.hidden_triangles: Maya creation workflow not implemented': 'M2c-P03.polygon_display_all.hidden_triangles：尚未实现 '
                                                                                         'Maya 创建工作流',
 'M2c-P03.polygon_display_all.reset: Maya creation workflow not implemented': 'M2c-P03.polygon_display_all.reset：尚未实现 '
                                                                              'Maya 创建工作流',
 'M2c-P03.polygon_display_all.texture_border_edges: Maya creation workflow not implemented': 'M2c-P03.polygon_display_all.texture_border_edges：尚未实现 '
                                                                                             'Maya 创建工作流',
 'M2c-P03.polygon_display_all.vertex_normals: Maya creation workflow not implemented': 'M2c-P03.polygon_display_all.vertex_normals：尚未实现 '
                                                                                       'Maya 创建工作流',
 'M2c-P03.polygon_display_all.vertices: Maya creation workflow not implemented': 'M2c-P03.polygon_display_all.vertices：尚未实现 '
                                                                                 'Maya 创建工作流',
 'M2c-P03.soccer_ball: Maya creation workflow not implemented': 'M2c-P03.soccer_ball：尚未实现 Maya 创建工作流',
 'M2c-P03.spherical_harmonics: Maya creation workflow not implemented': 'M2c-P03.spherical_harmonics：尚未实现 Maya 创建工作流',
 'M2c-P03.super_ellipse: Maya creation workflow not implemented': 'M2c-P03.super_ellipse：尚未实现 Maya 创建工作流',
 'M2c-P03.svg: Maya creation workflow not implemented': 'M2c-P03.svg：尚未实现 Maya 创建工作流',
 'M2c-P03.ultra_shape: Maya creation workflow not implemented': 'M2c-P03.ultra_shape：尚未实现 Maya 创建工作流',
 'M2c-P04.exit_on_completion: Interactive creation workflow not implemented; preferences unchanged': 'M2c-P04.exit_on_completion：尚未实现交互式创建工作流；偏好设置保持不变',
 'M2c-P04.interactive_creation: Interactive creation workflow not implemented; preferences unchanged': 'M2c-P04.interactive_creation：尚未实现交互式创建工作流；偏好设置保持不变',
 'M2d-P02.Cleanup: Whole-object cleanup parameters are not implemented; individual Edit cleanup actions remain in Mesh menus': 'M2d-P02.Cleanup：尚未实现整个对象的清理参数；单项编辑清理操作仍在网格菜单内',
 'M2d-P02.ObjectExtrude: Whole-mesh extrusion deferred': 'M2d-P02.ObjectExtrude：整个网格的挤出操作暂缓开发',
 'M2d-P02.ObjectFillHoles: Whole-mesh transaction deferred': 'M2d-P02.ObjectFillHoles：整个网格的操作事务暂缓开发',
 'M2d-P02.Retopologize: Target-pinned QuadriFlow confirmation not implemented; native entry remains in Mesh menu': 'M2d-P02.Retopologize：尚未实现锁定目标的 '
                                                                                                                   'QuadriFlow '
                                                                                                                   '确认流程；原生入口仍在网格菜单内',
 'M2d-P02.booleans.cut_out.Options: Dedicated parameters not implemented': 'M2d-P02.booleans.cut_out.Options：尚未实现专用参数',
 'M2d-P02.booleans.difference.Options: Dedicated parameters not implemented': 'M2d-P02.booleans.difference.Options：尚未实现专用参数',
 'M2d-P02.booleans.difference_reverse.Options: Dedicated parameters not implemented': 'M2d-P02.booleans.difference_reverse.Options：尚未实现专用参数',
 'M2d-P02.booleans.hole_punch.Options: Dedicated parameters not implemented': 'M2d-P02.booleans.hole_punch.Options：尚未实现专用参数',
 'M2d-P02.booleans.intersection.Options: Dedicated parameters not implemented': 'M2d-P02.booleans.intersection.Options：尚未实现专用参数',
 'M2d-P02.booleans.slice.Options: Dedicated parameters not implemented': 'M2d-P02.booleans.slice.Options：尚未实现专用参数',
 'M2d-P02.booleans.split_edges.Options: Dedicated parameters not implemented': 'M2d-P02.booleans.split_edges.Options：尚未实现专用参数',
 'M2d-P02.booleans.union.Options: Dedicated parameters not implemented': 'M2d-P02.booleans.union.Options：尚未实现专用参数',
 'M2d-P02.combine.Options: Dedicated parameters not implemented': 'M2d-P02.combine.Options：尚未实现专用参数',
 'M2d-P02.connect.Options: Dedicated parameters not implemented': 'M2d-P02.connect.Options：尚未实现专用参数',
 'M2d-P02.connect: Object adaptation not implemented': 'M2d-P02.connect：尚未实现对象级适配',
 'M2d-P02.crease.Options: Dedicated parameters not implemented': 'M2d-P02.crease.Options：尚未实现专用参数',
 'M2d-P02.crease: Object adaptation not implemented': 'M2d-P02.crease：尚未实现对象级适配',
 'M2d-P02.mapping.automatic.Options: Dedicated parameters not implemented': 'M2d-P02.mapping.automatic.Options：尚未实现专用参数',
 'M2d-P02.mapping.automatic: Object adaptation not implemented': 'M2d-P02.mapping.automatic：尚未实现对象级适配',
 'M2d-P02.mapping.camera.Options: Dedicated parameters not implemented': 'M2d-P02.mapping.camera.Options：尚未实现专用参数',
 'M2d-P02.mapping.camera: Object adaptation not implemented': 'M2d-P02.mapping.camera：尚未实现对象级适配',
 'M2d-P02.mapping.cylindrical.Options: Dedicated parameters not implemented': 'M2d-P02.mapping.cylindrical.Options：尚未实现专用参数',
 'M2d-P02.mapping.cylindrical: Object adaptation not implemented': 'M2d-P02.mapping.cylindrical：尚未实现对象级适配',
 'M2d-P02.mapping.normal.Options: Dedicated parameters not implemented': 'M2d-P02.mapping.normal.Options：尚未实现专用参数',
 'M2d-P02.mapping.normal: Object adaptation not implemented': 'M2d-P02.mapping.normal：尚未实现对象级适配',
 'M2d-P02.mapping.planar.Options: Dedicated parameters not implemented': 'M2d-P02.mapping.planar.Options：尚未实现专用参数',
 'M2d-P02.mapping.planar: Object adaptation not implemented': 'M2d-P02.mapping.planar：尚未实现对象级适配',
 'M2d-P02.mapping.spherical.Options: Dedicated parameters not implemented': 'M2d-P02.mapping.spherical.Options：尚未实现专用参数',
 'M2d-P02.mapping.spherical: Object adaptation not implemented': 'M2d-P02.mapping.spherical：尚未实现对象级适配',
 'M2d-P02.offset_loop.Options: Dedicated parameters not implemented': 'M2d-P02.offset_loop.Options：尚未实现专用参数',
 'M2d-P02.polygon_display.border_edges: Object adaptation not implemented': 'M2d-P02.polygon_display.border_edges：尚未实现对象级适配',
 'M2d-P02.polygon_display.face_centers: Object adaptation not implemented': 'M2d-P02.polygon_display.face_centers：尚未实现对象级适配',
 'M2d-P02.polygon_display.face_normals: Object adaptation not implemented': 'M2d-P02.polygon_display.face_normals：尚未实现对象级适配',
 'M2d-P02.polygon_display.hidden_triangles: Object adaptation not implemented': 'M2d-P02.polygon_display.hidden_triangles：尚未实现对象级适配',
 'M2d-P02.polygon_display.reset: Object adaptation not implemented': 'M2d-P02.polygon_display.reset：尚未实现对象级适配',
 'M2d-P02.polygon_display.texture_border_edges: Object adaptation not implemented': 'M2d-P02.polygon_display.texture_border_edges：尚未实现对象级适配',
 'M2d-P02.polygon_display.vertex_normals: Object adaptation not implemented': 'M2d-P02.polygon_display.vertex_normals：尚未实现对象级适配',
 'M2d-P02.polygon_display.vertices: Object adaptation not implemented': 'M2d-P02.polygon_display.vertices：尚未实现对象级适配',
 'M2d-P02.project_curve.Options: Dedicated parameters not implemented': 'M2d-P02.project_curve.Options：尚未实现专用参数',
 'M2d-P02.project_curve: Object adaptation not implemented': 'M2d-P02.project_curve：尚未实现对象级适配',
 'M2d-P02.quad_draw.Options: Dedicated parameters not implemented': 'M2d-P02.quad_draw.Options：尚未实现专用参数',
 'M2d-P02.quadrangulate.Options: Dedicated parameters not implemented': 'M2d-P02.quadrangulate.Options：尚未实现专用参数',
 'M2d-P02.quadrangulate: Object adaptation not implemented': 'M2d-P02.quadrangulate：尚未实现对象级适配',
 'M2d-P02.separate: Object adaptation not implemented': 'M2d-P02.separate：尚未实现对象级适配',
 'M2d-P02.split_projected.Options: Dedicated parameters not implemented': 'M2d-P02.split_projected.Options：尚未实现专用参数',
 'M2d-P02.split_projected: Object adaptation not implemented': 'M2d-P02.split_projected：尚未实现对象级适配',
 'M2d-P02.subdiv_proxy.Options: Dedicated parameters not implemented': 'M2d-P02.subdiv_proxy.Options：尚未实现专用参数',
 'M2d-P02.subdiv_proxy: Object adaptation not implemented': 'M2d-P02.subdiv_proxy：尚未实现对象级适配',
 'M2d-P02.transfer_order: Object adaptation not implemented': 'M2d-P02.transfer_order：尚未实现对象级适配',
 'M2d-P02.triangulate: Object adaptation not implemented': 'M2d-P02.triangulate：尚未实现对象级适配',
 'M2d-P02.unsmooth.Options: Dedicated parameters not implemented': 'M2d-P02.unsmooth.Options：尚未实现专用参数',
 'M2d-P02.unsmooth: Object adaptation not implemented': 'M2d-P02.unsmooth：尚未实现对象级适配',
 'M2d-P03.DeleteVertex: Maya vertex topology cleanup adapter not implemented': 'M2d-P03.DeleteVertex：尚未实现 Maya '
                                                                               '顶点拓扑清理适配',
 'M2d-P03.FaceBoundaryBevel: Face boundary selection and native bevel transaction not implemented': 'M2d-P03.FaceBoundaryBevel：尚未实现面边界选择与原生倒角事务',
 'M2d-P03.FlipTriangleEdge: Dedicated triangle-edge eligibility adapter not implemented': 'M2d-P03.FlipTriangleEdge：尚未实现专用三角形边适用性检查',
 'M2d-P03.VertexExtrude: Maya vertex width/length/divisions adapter not implemented': 'M2d-P03.VertexExtrude：尚未适配 Maya '
                                                                                      '顶点挤出的宽度、长度和细分参数',
 'M2d-P03.WedgeFace: Selected-edge pivot wedge adapter not implemented': 'M2d-P03.WedgeFace：尚未实现以选中边为枢轴的楔形挤出适配',
 'M2d-P04.ObjectSculpt: Sculpt context transaction deferred': 'M2d-P04.ObjectSculpt：雕刻上下文事务暂缓开发',
 'M2d-P04.TargetWeld / M3-P-TOOLS.MergeVertexTool: Target Weld and boundary pairing adapter not implemented': 'M2d-P04.TargetWeld '
                                                                                                              '/ '
                                                                                                              'M3-P-TOOLS.MergeVertexTool：尚未实现目标焊接和边界配对适配',
 'M2d-P04.TargetWeld: Full target weld tool deferred': 'M2d-P04.TargetWeld：完整目标焊接工具暂缓开发',
 'M2d-P04.append: Dedicated tool parameters not implemented': 'M2d-P04.append：尚未实现专用工具参数',
 'M2d-P04.knife: Dedicated tool parameters not implemented': 'M2d-P04.knife：尚未实现专用工具参数',
 'M2d-P04.loopcut: Dedicated tool parameters not implemented': 'M2d-P04.loopcut：尚未实现专用工具参数',
 'M2d-P04.sculpt: Dedicated tool parameters not implemented': 'M2d-P04.sculpt：尚未实现专用工具参数',
 'M2d-P04.weld: Dedicated tool parameters not implemented': 'M2d-P04.weld：尚未实现专用工具参数',
 'M2d-P05.ReversePropagate: Reverse and propagate transaction not implemented': 'M2d-P05.ReversePropagate：尚未实现反转与传播事务',
 'M2d-P05.angle.Options: Object sharpness parameters not implemented': 'M2d-P05.angle.Options：尚未实现对象级锐度参数',
 'M2d-P05.angle: Object edge-display/sharpness transaction not implemented': 'M2d-P05.angle：尚未实现对象级边显示/锐度事务',
 'M2d-P05.display: Object edge-display/sharpness transaction not implemented': 'M2d-P05.display：尚未实现对象级边显示/锐度事务',
 'M2d-P05.harden: Object edge-display/sharpness transaction not implemented': 'M2d-P05.harden：尚未实现对象级边显示/锐度事务',
 'M2d-P05.soften: Object edge-display/sharpness transaction not implemented': 'M2d-P05.soften：尚未实现对象级边显示/锐度事务',
 'M2d-P06.MergeBorderEdges: Maya boundary-edge pairing adapter not implemented; Merge by Distance is not equivalent': 'M2d-P06.MergeBorderEdges：尚未实现 '
                                                                                                                      'Maya '
                                                                                                                      '边界边配对适配；按距离合并并非等价操作',
 'M2d-P06.Options: Maya parameter adapter not implemented; main action is not invoked': 'M2d-P06.Options：尚未适配 Maya '
                                                                                        '参数；不会执行正文操作',
 'M2d-UV.PlanarX: UV work is postponed': 'M2d-UV.PlanarX：UV 工作暂缓开发',
 'M2d-UV.PlanarY: UV work is postponed': 'M2d-UV.PlanarY：UV 工作暂缓开发',
 'M2d-UV.PlanarZ: UV work is postponed': 'M2d-UV.PlanarZ：UV 工作暂缓开发',
 'M3-P-MESH.cut_out: Maya Boolean mode not implemented': 'M3-P-MESH.cut_out：尚未实现 Maya 布尔模式',
 'M3-P-MESH.hole_punch: Maya Boolean mode not implemented': 'M3-P-MESH.hole_punch：尚未实现 Maya 布尔模式',
 'M3-P-MESH.slice: Maya Boolean mode not implemented': 'M3-P-MESH.slice：尚未实现 Maya 布尔模式',
 'Separate the active surface along its intersection with another closed shell on a new wire copy.': '在新线框副本上沿两个封闭壳的交线断开活动网格。',
 'Keep only the active surface outside a convex cutter on a new wire copy, without caps.': '在新线框副本上仅保留凸切割体外的活动网格表面，不封口。',
 'Keep only the active surface inside a convex cutter on a new wire copy, without caps.': '在新线框副本上仅保留凸切割体内的活动网格表面，不封口。',
 'Use two closed single shells with uniform positive scales': '请选择两个正等比缩放且各自只有一个封闭壳的网格',
 'Slice on a Wire Copy': '在线框副本上切开',
 'Hole Punch on a Wire Copy': '在线框副本上冲孔',
 'Cut Out on a Wire Copy': '在线框副本上裁出内部',
 'Use two closed meshes. Add intersection edges on a separate wire copy of the active mesh.': '请选择两个封闭网格。在活动网格的独立线框副本上插入相交边。',
 'Use two local meshes with uniform positive scales and no shape keys or modifiers': '请选择两个正等比缩放、无形态键和修改器的本地网格',
 'Split Edges on a Wire Copy': '在线框副本上分割相交边',
 'M3-P-MESH.split_edges: Maya Boolean mode not implemented': 'M3-P-MESH.split_edges：尚未实现 Maya 布尔模式',
 'Matches selected editable objects to the active object in world space; partial matches decompose shear.': '在世界空间将选中可编辑对象匹配到活动对象；部分匹配会分解切变。',
 'Maya command adapter not implemented': '尚未实现 Maya 命令适配',
 'Maya component semantics not safely adapted; retained placeholder': '尚未安全适配 Maya 组件语义；保留占位。',
 'Maya contiguous-edge options are not adapted': '尚未适配 Maya 连续相邻边选项',
 'Maya control state not adapted': '尚未适配 Maya 控制状态',
 'Maya dependency-graph input/output operations are not adapted': '尚未适配 Maya 依赖图输入/输出操作',
 'Maya edge and vertex deletion semantics not implemented': '尚未实现 Maya 边与顶点删除语义',
 'Maya live-surface selection and snapping workflow not implemented': '尚未实现 Maya 实时曲面选择与捕捉流程',
 'Maya menu requires optional meshReorder plugin; Blender vertex-order adapter not implemented': 'Maya 菜单需要可选 '
                                                                                                 'meshReorder 插件；尚未实现 '
                                                                                                 'Blender 顶点顺序适配。',
 'Maya option parameters are not adapted; this does not execute the main action': '尚未适配 Maya 选项参数；不会执行正文操作。',
 'Maya parameter adapter not implemented; main action is not invoked': '尚未适配 Maya 参数；不会执行正文操作。',
 'Maya search/replace naming operation and target scope adaptation not implemented': '尚未适配 Maya 名称搜索/替换操作及目标范围',
 'Maya selection operation is not adapted': '尚未适配 Maya 选择操作',
 'Maya surface remesh is not equivalent to voxel-volume reconstruction': 'Maya 曲面重构不等同于体素体积重建',
 'Maya toggle not implemented; existing Blender bounds commands are one-way': '尚未实现 Maya 切换功能；现有 Blender 边界命令为单向设置。',
 'Maya transformation options are not adapted; main action is not invoked': '尚未适配 Maya 变换选项；不会执行正文操作。',
 'Mesh Deform cage binding; one closed selected cage must enclose the active source. Not a proximity-distance wrap algorithm. Parameters: Edit > Adjust Last Operation and native Modifier properties.': '使用网格形变笼绑定；一个选中的闭合笼体必须包围活动源对象，不采用近距包裹算法。参数位于“编辑 '
                                                                                                                                                                                                         '> '
                                                                                                                                                                                                         '调整上一步操作”及原生修改器属性。',
 'Mirror modifier on the captured Mesh; default X bisect and merge': '在已捕获网格上使用镜像修改器；默认沿 X 轴切分并合并。',
 'Mirror modifier on the captured Mesh; default X bisect and merge; confirmation applies parameters': '在已捕获网格上使用镜像修改器；默认沿 '
                                                                                                      'X '
                                                                                                      '轴切分并合并；确认后应用参数。',
 'Named bookmarks require the source camera': '命名书签需要源相机',
 'Native Blender Text at the 3D Cursor; no Maya Type construction network': '在三维游标处创建原生 Blender 文本；不建立 Maya 文字构建网络。',
 'Native Blender active key / vertex group / lattice operation; indexed topology, group naming and weight semantics differ from Maya deformer nodes.': '使用原生 '
                                                                                                                                                       'Blender '
                                                                                                                                                       '活动形态键/顶点组/晶格操作；索引拓扑、组命名和权重语义与 '
                                                                                                                                                       'Maya '
                                                                                                                                                       '变形器节点有差异。',
 'Native Blender control-point operation; NURBS parameterization follows Blender.': '使用原生 Blender 控制点操作；NURBS 参数化遵循 '
                                                                                    'Blender。',
 'Native Blender custom-normal interaction; not Maya per-vertex normal locking.': '使用原生 Blender 自定义法向交互；不是 Maya '
                                                                                  '逐顶点法向锁定。',
 'Native Blender interaction/parameters; Spin uses the current Cursor and axis, not a Maya selected-edge pivot.': '使用原生 '
                                                                                                                  'Blender '
                                                                                                                  '交互与参数；旋绕使用当前游标和轴，而不是 '
                                                                                                                  'Maya '
                                                                                                                  '选中边枢轴。',
 'Native Blender macro: Esc may cancel only movement while retaining new geometry; one Undo removes the operation. Modal launch is not recorded in Recent.': '原生 '
                                                                                                                                                             'Blender '
                                                                                                                                                             '宏：Esc '
                                                                                                                                                             '可能仅取消移动而保留新几何；一次撤销移除该操作。模态启动不记入最近命令。',
 'Native Blender modal operation; input and cancellation belong to the child operator, not the opening menu.': '原生 '
                                                                                                               'Blender '
                                                                                                               '模态操作；输入和取消由子操作负责，而非打开它的菜单。',
 'Native Blender object and defaults; Maya option parameters are not shared': '使用原生 Blender 对象和默认值；不共享 Maya 选项参数。',
 'Native Blender operation': '原生 Blender 操作',
 'Native Hook with selected point membership, a new empty controller and 0.25 world Z offset; not the complete Maya Cluster node system.': '原生钩挂使用选中点作为成员，创建新空物体控制器并沿世界 '
                                                                                                                                           'Z '
                                                                                                                                           '轴偏移 '
                                                                                                                                           '0.25；不是完整的 '
                                                                                                                                           'Maya '
                                                                                                                                           '簇节点系统。',
 'Native Laplacian smoothing, volume preservation disabled. Parameters: Edit > Adjust Last Operation and native Modifier properties.': '使用原生拉普拉斯平滑，禁用体积保持。参数位于“编辑 '
                                                                                                                                       '> '
                                                                                                                                       '调整上一步操作”及原生修改器属性。',
 'Native Link Object Data replaces compatible selected targets with the active source datablock. Targets become linked instances; object transforms and existing modifiers remain.': '原生链接对象数据将兼容的选中目标替换为活动源数据块。目标成为链接实例，对象变换及已有修改器保留。',
 'Native Smooth by Angle geometry-node modifier; requires the bundled Essentials asset.': '原生按角度平滑几何节点修改器；需要随包提供的 '
                                                                                          'Essentials 资产。',
 'Native bind with Smooth Only initially enabled for observable smoothing; disable it in modifier settings for corrective deformation. Parameters: Edit > Adjust Last Operation and native Modifier properties.': '原生绑定初始开启“仅平滑”以观察平滑结果；若需矫正形变，可在修改器设置中关闭。参数位于“编辑 '
                                                                                                                                                                                                                  '> '
                                                                                                                                                                                                                  '调整上一步操作”及原生修改器属性。',
 'Native four-sided cone at the 3D Cursor; Blender dimensions and topology': '在三维游标处创建原生四边锥体；使用 Blender 尺寸与拓扑。',
 'Native full rotation of a selected NURBS control row about world origin/Z; select a valid open row. Adjust Last Operation exposes axis/center.': '将选中 '
                                                                                                                                                   'NURBS '
                                                                                                                                                   '控制点行绕世界原点/Z '
                                                                                                                                                   '轴旋转一周；需要有效的开放控制点行。“调整上一步操作”提供轴和中心参数。',
 'Native iterative vertex smoothing. Parameters: Edit > Adjust Last Operation and native Modifier properties.': '使用原生迭代顶点平滑。参数位于“编辑 '
                                                                                                                '> '
                                                                                                                '调整上一步操作”及原生修改器属性。',
 'Native mesh smooth flags and angle-derived sharp edges; independent of Essentials assets.': '使用原生网格平滑标记和按角度生成的锐边；不依赖 '
                                                                                              'Essentials 资产。',
 'Native modal duplicate/move. Cancel may retain the duplicate while cancelling movement; one undo removes it.': '原生模态复制/移动。取消可能停止移动但保留副本；一次撤销移除副本。',
 'Native parameter popup returns CANCELLED even when opened; UI-only, not Recent. F9 remains Vertex.': '原生参数弹窗即使已打开也返回 '
                                                                                                       'CANCELLED；仅显示界面，不记入最近命令。F9 '
                                                                                                       '仍用于顶点选择。',
 'Native spherical coordinate cast, radius 1. Parameters: Edit > Adjust Last Operation and native Modifier properties.': '原生球形坐标投射，半径为 '
                                                                                                                         '1。参数位于“编辑 '
                                                                                                                         '> '
                                                                                                                         '调整上一步操作”及原生修改器属性。',
 'Native stretch and volume compensation; Maya squash bounds differ. Parameters: Edit > Adjust Last Operation and native Modifier properties.': '原生拉伸与体积补偿；与 '
                                                                                                                                                'Maya '
                                                                                                                                                '挤压边界有差异。参数位于“编辑 '
                                                                                                                                                '> '
                                                                                                                                                '调整上一步操作”及原生修改器属性。',
 'Native surface shell thickness; not Maya Deform Solidify rigid-region preservation. Parameters: Edit > Adjust Last Operation and native Modifier properties.': '原生曲面壳层厚度；不实现 '
                                                                                                                                                                 'Maya '
                                                                                                                                                                 '实体化变形器的刚性区域保持。参数位于“编辑 '
                                                                                                                                                                 '> '
                                                                                                                                                                 '调整上一步操作”及原生修改器属性。',
 'Native triangular prism at the 3D Cursor; Blender dimensions and topology': '在三维游标处创建原生三棱柱；使用 Blender 尺寸与拓扑。',
 'No recent commands in this session': '本次会话尚无最近命令',
 'Object-mode entry to Blender Vertex Paint. Leaves the supported modeling-hotbox context; paint tools/keymaps and the complete Maya painting workflow are not adapted.': '从对象模式进入 '
                                                                                                                                                                          'Blender '
                                                                                                                                                                          '顶点绘制，离开已支持的建模热盒上下文；绘制工具/键位及完整 '
                                                                                                                                                                          'Maya '
                                                                                                                                                                          '绘制工作流尚未适配。',
 'Object/component similarity dispatch not implemented; vertex-normal filtering is only one criterion': '尚未实现对象/组件相似选择分派；顶点法向过滤仅是一项条件。',
 'One Blender Edit Mesh switch shows selected vertex/edge/face indices together; indices are not persistent Maya component identities.': '一个 '
                                                                                                                                         'Blender '
                                                                                                                                         '网格编辑开关同时显示选中的顶点/边/面索引；这些索引不是持久的 '
                                                                                                                                         'Maya '
                                                                                                                                         '组件身份。',
 'One configured Blender normal modifier; does not provide Maya normal lock state.': '一个已配置的 Blender 法向修改器；不提供 Maya '
                                                                                     '法向锁定状态。',
 'One explicit Blender cleanup operation; does not implement all Maya Cleanup checks.': '一项明确的 Blender 清理操作；不实现全部 Maya '
                                                                                        '清理检查。',
 'Open a new Blender editor window; existing layouts stay unchanged': '打开新的 Blender 编辑器窗口；已有布局保持不变。',
 'Open independent parameters without modifying weights': '打开独立参数，不修改权重。',
 'Opens the native active-item naming panel (space_topbar.py:559).': '打开原生活动项命名面板（space_topbar.py:559）。',
 'Operation unavailable': '操作不可用',
 'Orthographic camera members require the current scene': '正交相机成员需要当前场景',
 'Panel types and instances require the current panel registry': '面板类型和实例需要当前面板注册表',
 'Pastes Blender object-buffer data; not component or animation clipboard.': '粘贴 Blender 对象缓冲数据；不处理组件或动画剪贴板。',
 'Perspective camera members require the current scene': '透视相机成员需要当前场景',
 'Project wire/boundary edges of selected non-Edit objects through the active view; does not create Maya curve-on-mesh dependency data.': '通过活动视图投射选中非编辑对象的线框/边界边；不创建 '
                                                                                                                                          'Maya '
                                                                                                                                          '网格上曲线的依赖数据。',
 'Quick select sets require current scene sets': '快速选择集需要当前场景集合',
 'Recent files require current user history': '最近文件需要当前用户历史',
 'Recent increments require current file history': '最近增量版本需要当前文件历史',
 'Recent projects require current user history': '最近项目需要当前用户历史',
 'Removes native Curve modifiers scene-wide as the adapted wire family. Curve objects remain, including ordinary geometry and shared deform targets. Animated/driven/NLA or override objects are unavailable; surviving modifiers retain their original instances during rollback.': '在整个场景移除作为线变形适配的原生曲线修改器。曲线对象保留，包括普通几何和共享变形目标。带动画/驱动器/NLA '
                                                                                                                                                                                                                                                                                     '或覆盖数据的对象不可用；回滚时保留其余修改器的原始实例。',
 'Removes native Hook modifiers scene-wide as the bounded Blender cluster-like influence adaptation. Influence objects and vertex groups remain; arbitrary Maya cluster nodes are not deleted. Animated/driven/NLA or override objects are unavailable; surviving modifiers retain their original instances during rollback.': '在整个场景移除作为有界类簇影响适配的原生钩挂修改器。影响对象和顶点组保留，不删除任意 '
                                                                                                                                                                                                                                                                                                                               'Maya '
                                                                                                                                                                                                                                                                                                                               '簇节点。带动画/驱动器/NLA '
                                                                                                                                                                                                                                                                                                                               '或覆盖数据的对象不可用；回滚时保留其余修改器的原始实例。',
 'Removes native Lattice modifiers scene-wide. Cage objects remain to preserve other references and shared ownership. Animated/driven/NLA or override objects are unavailable; surviving modifiers retain their original instances during rollback.': '在整个场景移除原生晶格修改器。笼体对象保留，以保护其他引用和共享所有权。带动画/驱动器/NLA '
                                                                                                                                                                                                                                                      '或覆盖数据的对象不可用；回滚时保留其余修改器的原始实例。',
 'Removes native Simple Deform and Wave modifiers used by the adapted Maya nonlinear actions. Unrelated modifiers and influence objects remain. Animated/driven/NLA or override objects are unavailable; surviving modifiers retain their original instances during rollback.': '移除用于适配 '
                                                                                                                                                                                                                                                                                'Maya '
                                                                                                                                                                                                                                                                                '非线性操作的原生简易形变与波浪修改器。无关修改器和影响对象保留。带动画/驱动器/NLA '
                                                                                                                                                                                                                                                                                '或覆盖数据的对象不可用；回滚时保留其余修改器的原始实例。',
 'Removes selected Empty parents, preserving child world transforms and the surviving parent chain.': '移除选中空物体父级，保留子级世界变换与其余父级链。',
 'Renderer entries require the current renderer registry': '渲染器条目需要当前渲染器注册表',
 'Repeats a confirmed native Duplicate and Move as the last redoable operation; unavailable after other operations.': '重复已确认的原生复制并移动，作为上一步可重做操作；执行其他操作后不可用。',
 'Repeats native operator history, separate from AxisMeld Recent. Maya G already uses the identical native Screen repeat_last binding, which remains in place.': '重复原生操作历史，与 '
                                                                                                                                                                 'AxisMeld '
                                                                                                                                                                 '最近命令分开。Maya '
                                                                                                                                                                 'G '
                                                                                                                                                                 '已使用相同的原生 '
                                                                                                                                                                 'Screen '
                                                                                                                                                                 'repeat_last '
                                                                                                                                                                 '绑定，保持该绑定。',
 'Replaces each modifier-free editable mesh with its local bounding box, preserving object transforms. Modifier stacks must be applied first.': '将每个无修改器的可编辑网格替换为其局部包围盒，保留对象变换；必须先应用修改器堆栈。',
 'Requires Object Mode': '需要对象模式',
 'Requires an existing Mesh selection; pointer preselection is not supported for this action': '需要已有网格选区；该操作不支持鼠标指针预选。',
 'Requires modeling view': '需要建模视图',
 'Requires the captured target to be the selected active Object; selection is not changed on open': '已捕获目标必须为已选中的活动对象；打开时不改变选区。',
 'Requires the matching selected Mesh component domain': '需要匹配的已选中网格组件域',
 'Reverse native selected spline direction; surface U/V are not independent Maya direction modes.': '反转原生选中样条方向；曲面 U/V '
                                                                                                    '不是 Maya 独立方向模式。',
 'Rotate selected manifold edges shared by exactly two faces; Blender edge-spin direction.': '旋转选中且恰好由两个面共享的流形边；使用 '
                                                                                             'Blender 边旋绕方向。',
 'Rotate/reverse selected face-corner color data, not UV coordinates.': '旋转/反转选中面角颜色数据，不修改 UV 坐标。',
 'Rotation-order dialog adaptation not implemented': '尚未适配旋转顺序对话框',
 'Saved layouts are registered configuration instances': '已保存布局是注册的配置实例',
 'Scene is not editable': '场景不可编辑',
 'Scene material instances; startup/buildShaderMenus.mel:342,546-549': '场景材质实例；startup/buildShaderMenus.mel:342,546-549',
 'Select Mesh Objects': '请选择网格对象',
 'Select Mesh with faces': '请选择具有面的网格',
 'Select all in the current Blender selection domain': '全选当前 Blender 选择域',
 'Select editable Mesh': '请选择可编辑网格',
 'Select editable Meshes': '请选择可编辑网格',
 'Select editable items': '请选择可编辑项',
 'Select one Mesh domain': '请选择单一网格组件域',
 'Select source + target': '请选择源对象与目标',
 'Select valid targets': '请选择有效目标',
 'Selected Object display only; no preselection commit': '仅改变已选中对象的显示；不提交预选。',
 'Selected Object hierarchy only; no preselection commit': '仅处理已选中对象的层级；不提交预选。',
 'Selected mesh vertices become anchors; at least one unselected vertex is required. Anchors move on local Z after binding. Parameters: Edit > Adjust Last Operation and native Modifier properties.': '选中网格顶点成为锚点；至少需要一个未选中顶点。绑定后锚点沿局部 '
                                                                                                                                                                                                       'Z '
                                                                                                                                                                                                       '轴移动。参数位于“编辑 '
                                                                                                                                                                                                       '> '
                                                                                                                                                                                                       '调整上一步操作”及原生修改器属性。',
 'Selected-shell separation transaction not implemented': '尚未实现选中壳体的分离事务',
 'Selection export flags are format-specific; use Export All and the native format selection settings': '选区导出标记因格式而异；请使用导出全部及原生格式的选区设置。',
 'Selection unavailable': '选择不可用',
 'Selection-constraint dialog not implemented; non-manifold selection is only one filter': '尚未实现选择约束对话框；非流形选择仅是一种过滤条件。',
 'Selects Blender object datablocks marked as assets, not Maya asset containers.': '选择标记为资产的 Blender 对象数据块，而非 Maya '
                                                                                   '资产容器。',
 'Selects the U/V control-grid boundary of selected NURBS points; this is not a surface isoparm domain.': '选择已选中 NURBS '
                                                                                                          '点的 U/V '
                                                                                                          '控制网格边界；不是曲面等参线选择域。',
 'Selects visible selectable Blender descendants; no Maya UFE/DAG nodes.': '选择可见且可选择的 Blender 后代对象；不包括 Maya UFE/DAG '
                                                                           '节点。',
 'Set current viewport backface culling off; not Maya global polygon display': '关闭当前视窗的背面剔除；不是 Maya 全局多边形显示。',
 'Set current viewport backface culling on; not Maya global polygon display': '开启当前视窗的背面剔除；不是 Maya 全局多边形显示。',
 'Set object faces or selected Edit Mesh faces shading; does not subdivide geometry.': '设置对象面或选中网格编辑面的着色；不细分几何。',
 'Sets selected Blender object colors and the current viewport wireframe-color source to Object; the same color is shared by solid Object color mode.': '设置选中 '
                                                                                                                                                        'Blender '
                                                                                                                                                        '对象的颜色，并将当前视窗线框颜色来源设为对象；实体对象颜色模式共享同一颜色。',
 'Shrink across mesh elements or curve and surface control points': '沿网格拓扑或曲线、曲面的控制点缩小选区',
 'Simple Deform uses the object local axis and bounding-box limits. Parameters: Edit > Adjust Last Operation and native Modifier properties.': '简易形变使用对象局部轴和包围盒范围。参数位于“编辑 '
                                                                                                                                               '> '
                                                                                                                                               '调整上一步操作”及原生修改器属性。',
 'Simplified Chinese interface': '简体中文界面',
 'Sound members require current scene audio nodes': '声音成员需要当前场景音频节点',
 'Spline-type conversion, not fitting or shape-preserving rebuilding.': '转换样条类型，不执行拟合或保持形状的重建。',
 'Static native XY wave with speed zero; not Maya axial Sine or animated Wave. Parameters: Edit > Adjust Last Operation and native Modifier properties.': '使用速度为零的原生静态 '
                                                                                                                                                          'XY '
                                                                                                                                                          '波浪；不是 '
                                                                                                                                                          'Maya '
                                                                                                                                                          '轴向正弦或动画波浪。参数位于“编辑 '
                                                                                                                                                          '> '
                                                                                                                                                          '调整上一步操作”及原生修改器属性。',
 'Stereo rigs and camera sets require scene and plugin providers': '立体绑定和相机集需要场景及插件提供器',
 'Subdivision Surface modifier on the captured Mesh; original mesh data remains': '在已捕获网格上使用表面细分修改器；原始网格数据保留。',
 'Subdivision Surface modifier on the captured Mesh; original mesh data remains; confirmation applies parameters': '在已捕获网格上使用表面细分修改器；原始网格数据保留；确认后应用参数。',
 'Surface direction and selected-boundary adaptation not implemented': '尚未适配曲面方向与选中边界',
 'Target-bound Maya operation not implemented': '尚未实现绑定到目标的 Maya 操作',
 'Target-bound UV selection adapter not implemented': '尚未实现绑定到目标的 UV 选择适配',
 'Target-bound parameter editor not implemented': '尚未实现绑定到目标的参数编辑器',
 'Toggle Object and Edit modes on the active mesh, curve, surface or lattice': '在活动网格、曲线、曲面或晶格的对象与编辑模式间切换。',
 'Toggle one current 3D View overlay; mesh measurements/normals are visible in Edit Mesh.': '切换当前三维视图的一项叠加；网格测量/法向在网格编辑模式下可见。',
 'Toggle the current Blender 3D View toolbar; does not reproduce the Maya Modeling Toolkit panel.': '切换当前 Blender '
                                                                                                    '三维视图工具栏；不复现 Maya '
                                                                                                    '建模工具集面板。',
 'Transfer from active source to selected mesh destinations using Blender nearest-element mappings; no UV transfer.': '使用 '
                                                                                                                      'Blender '
                                                                                                                      '最近元素映射从活动源传递到选中网格目标；不传递 '
                                                                                                                      'UV。',
 'Triangle-only edge flip eligibility not implemented': '尚未实现仅三角形边的翻转适用性检查',
 'Two distinct empty transforms are ordered by object name: from, then to; no falloff. Parameters: Edit > Adjust Last Operation and native Modifier properties.': '两个不同空物体变换按对象名称排序：先为起点，后为终点；没有衰减。参数位于“编辑 '
                                                                                                                                                                  '> '
                                                                                                                                                                  '调整上一步操作”及原生修改器属性。',
 'Unavailable mode': '当前模式不可用',
 'Uses Blender native NURBS control points, dimensions and tessellation at the 3D Cursor.': '在三维游标处使用 Blender 原生 NURBS '
                                                                                            '控制点、尺寸与镶嵌细分。',
 'Uses Blender native selection, geometry and parameter semantics.': '使用 Blender 原生选择、几何与参数语义。',
 'Uses active modifier of this type, or the sole matching modifier. Native target and binding semantics; no Maya multi-influence arrays.': '使用该类型的活动修改器，或唯一匹配的修改器。采用原生目标和绑定语义，不提供 '
                                                                                                                                           'Maya '
                                                                                                                                           '多影响数组。',
 'Uses native curve/surface U/V sampling 12; Hull is minimum sampling, not Maya control-hull-only display. No rebuild or topology conversion.': '使用原生曲线/曲面 '
                                                                                                                                                'U/V '
                                                                                                                                                '采样数 '
                                                                                                                                                '12；控制框表示最低采样，不是 '
                                                                                                                                                'Maya '
                                                                                                                                                '仅显示控制框。不执行重建或拓扑转换。',
 'Uses native curve/surface U/V sampling 1; Hull is minimum sampling, not Maya control-hull-only display. No rebuild or topology conversion.': '使用原生曲线/曲面 '
                                                                                                                                               'U/V '
                                                                                                                                               '采样数 '
                                                                                                                                               '1；控制框表示最低采样，不是 '
                                                                                                                                               'Maya '
                                                                                                                                               '仅显示控制框。不执行重建或拓扑转换。',
 'Uses native curve/surface U/V sampling 24; Hull is minimum sampling, not Maya control-hull-only display. No rebuild or topology conversion.': '使用原生曲线/曲面 '
                                                                                                                                                'U/V '
                                                                                                                                                '采样数 '
                                                                                                                                                '24；控制框表示最低采样，不是 '
                                                                                                                                                'Maya '
                                                                                                                                                '仅显示控制框。不执行重建或拓扑转换。',
 'Uses native curve/surface U/V sampling 4; Hull is minimum sampling, not Maya control-hull-only display. No rebuild or topology conversion.': '使用原生曲线/曲面 '
                                                                                                                                               'U/V '
                                                                                                                                               '采样数 '
                                                                                                                                               '4；控制框表示最低采样，不是 '
                                                                                                                                               'Maya '
                                                                                                                                               '仅显示控制框。不执行重建或拓扑转换。',
 'Uses one Blender origin; independent Maya rotate and scale pivots are not reproduced.': '使用一个 Blender 原点；不复现 Maya '
                                                                                          '独立旋转和缩放枢轴。',
 'Uses the Blender viewport measurement tool; no persistent Maya measurement node.': '使用 Blender 视窗测量工具；不创建持久的 Maya '
                                                                                     '测量节点。',
 'Uses the corresponding native Blender operation and file format': '使用相应的原生 Blender 操作与文件格式',
 'Uses the separate Blender solid/wireframe X-Ray setting in the current viewport.': '使用当前视窗分别设置的 Blender 实体/线框透视。',
 'Uses two preselected Blender faces, not an interactive Maya path-picking context.': '使用两个预先选中的 Blender 面，而非 Maya '
                                                                                      '交互式路径拾取上下文。',
 'View unavailable': '视图不可用',
 'Voxel Remesh modifier on the captured Mesh; original mesh data remains': '在已捕获网格上使用体素重构修改器；原始网格数据保留。',
 'Voxel Remesh modifier on the captured Mesh; original mesh data remains; confirmation applies parameters': '在已捕获网格上使用体素重构修改器；原始网格数据保留；确认后应用参数。',
 'Whole-object translation between selected points is not implemented; Selection to Active snaps selected geometry instead': '尚未实现选中点之间的整个对象平移；“选中项到活动项”吸附的是选中几何。'}

# All explanations have Chinese translations; there are no English fallback entries.
UNCHANGED = frozenset()
