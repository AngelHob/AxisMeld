# Q/W/E/R 世界对称（变换）

## 依据与范围

Maya 2026 目录 scripts/others/commonReflectionOptionsPopup.mel 第 15–24、42–82 行中，World 和 Object 切换 symmetricModelling 的 about，X/Y/Z 设置单个 axis，只有另一个总开关打开时调用 SymmetrizeSelection。沿用 2026-12-19-symmetry-options.md 的选择约定。Q/W/E/R 四个菜单都能设置，选中“世界（变换）”不改选择，不主动扩选，不承诺 Maya 的自动对称拾取或其它建模操作。

scripts/modules/axismeld/symmetry.py 的物体和拓扑实际写 Mesh.use_mirror_topology，各轴独立写 Mesh.use_mirror_x/y/z，支持多物体。现有灰项由 tool_hotbox.py 的 mirror 和 symmetry.decorate 共同产生。保留原位置、所有原命令与网格属性。原生 EDBM_select_mirrored（editmesh_select.cc:144）会改选择，EDBM_verts_mirror_cache_begin_ex（editmesh_utils.cc:1331）查询局部坐标，不能直接用。把变换方向切 GLOBAL 不会移动镜面。不要临时改物体原点、烘焙矩阵、写入镜像修改器或先把 BMesh 转世界再还原。

GitHub 现有 [Symmetric Edit](https://github.com/yamahigashi/BlenderSymmetricEditMode) 依托 Mesh 镜像轴处理建模操作，[Auto Mirror](https://github.com/blender/blender-addons/blob/main/mesh_auto_mirror.py) 面向镜像修改器。这里必须保留现有两侧拓扑并且拖动时实时可逆。使用已有编辑器变换数据和 Blender 内置 KD 树，不添加插件或运行库。

## 最小接口及职责

1. 视区。DNA_view3d_types.h 的 View3D_Runtime 复用 axismeld_display_options 的空闲第 6、7 位。axismeld_view_options 已占满。由 axismeld_world_mirror_axis() 读取 0 至 3，不扩展 DNA 结构，独立于 HUD、颜色混合和灯光选项。rna_space.cc 映射 SpaceView3D.axismeld_world_mirror_axis 为 LOCAL/X/Y/Z 枚举，0 表示关闭覆盖，1–3 对应世界 X/Y/Z，无动画、仅触发视区重绘，沿用其它 runtime 字段的清零和复制策略。不写工作区、工程或偏好。
2. 菜单。symmetry.world 复用四个 tools.*.symmetry.world 的 W 槽，移除相应灰项登记，按现有 tool_actions 和固定白名单派发。首次开启优先沿用当前唯一局部轴，否则默认世界 X。世界模式下三轴单选，选中当前轴不改变；再次点“世界（变换）”关闭覆盖，原局部多轴和拓扑原样恢复。物体/拓扑项若显式选择，沿用既有命令并在成功后退出覆盖。不要借“物体”按钮作为唯一退出路径，它会关闭原拓扑。关闭世界覆盖不应要求当前网格可写、处于支持的选区或有有效配对。选项弹层清楚标注视区世界轴与网格局部设置各自范围，显示“恢复网格设置”。HUD 若已显示对称读数，在 Maya 编辑网格时标出“世界 X · 变换”，不要误读 view3d_draw.cc:1686 的局部位。
3. 变换入口。仅编辑器层，在 transform.cc 的 initTransform 调用 create_trans_data 之前确认来源，锁存到 TransInfo 的临时轴，不在每帧查询视区。复用 transform_mode_resize.cc:275 附近的 Maya 键图、screen_maya_layout、VIEW_3D WINDOW 与真实模态事件门控。再核对当前 builtin.move/rotate/scale 工具、对应 TRANSFORM_OT_translate/rotate/resize/trackball 以及编辑网格容器。排除非 W/E/R 命令、宏子步骤、执行脚本、自动确认、Shift 拉伸、滑移和特殊工具。若工具另有入口，按实际操作器单独确认，不靠 TFM_TRANSLATION 一项判定。普通 Blender、物体模式、其它工具与非交互调用均走原代码。只允许已锁存的手势在平移、旋转、缩放、轨迹球之间切换，防止 transform.cc 的模态切换复用世界配对到滑边或法线操作。
4. 配对。transform_convert.cc:856 仍按旧逻辑读局部位。仅在 transform_convert_mesh.cc 的 createTransEditVerts 开始，检查唯一容器和条件，成功时仅替换本次 tc 的三个镜像位。在原始配对调用点选择独立 helper 填 TransMirrorData，复用原有构造、属性校正、取消和释放。失败必须在分配岛、距离数组及变换数据前报告并返回，使 initTransform 的 data_len_all == 0 路径正常清理。不要改共享 transform_convert_mesh_mirrordata_calc 的局部或拓扑分支。原生 T_NO_MIRROR 明确禁止镜像时不可强开。非目标调用不拦截。
5. 写回。把本次轴传入 mesh_transdata_mirror_apply，世界分支处理完直接返回。保留 recalcData_mesh 的吸附、镜像、属性校正顺序及取消路径，不引入 Python 模态、二次提交或另一次撤销。取消由 transform_generics.cc:865 的 restoreTransObjects 同时恢复原点和镜像点。需要操作器调整重做时，隐藏的 SKIP_SAVE 参数仅在本次世界手势确认时写入轴及目标身份，明确的原操作重做须复核来源、所有者及条件，不能在普通 EXEC 中根据活动视图猜测世界轴。若不能识别可靠的调整重做，先限制该操作的参数重放，普通撤销/重做沿用几何快照。

## 世界匹配与镜面

使用启动时 tc.mat 的世界矩阵 M，线性部分 A。拒绝奇异、非有限及往返精度不足的矩阵，不采用 transform_convert.cc 中零缩放容错逆。使用双精度计算世界坐标和增量，沿用编辑网格阈值 0.00002，明确单位是世界单位。可直接用 BLI KD 树一次建索引，必要时按局部包围尺度判断 float 精度是否足够。网格隐藏点不参与匹配，不得向其写入。仅在开始时按选中顶点做半径查询，要求镜像候选唯一、反查互为唯一，禁止多个源占用同一目标。重合导致多解、缺配对或只命中隐藏点时取消并提示。半径回调遇到第二个候选即可停止，不为每点保留候选表。

以世界轴 k 的零平面为镜面。每对只有一个端点被选时以它驱动，双选时固定正侧驱动，另一侧标 TD_SELECTED 保留原生中心计算，绝不重写 BM_ELEM_SELECT。不同对可由不同侧驱动。世界面内点只作自身约束，不添加自己的镜像映射。不要照搬 transform_convert_mesh.cc:1224 的局部象限、1688 的局部缝线比较或 2039 的局部坐标翻号。

设原位置 p0，当前主点 p，原镜像点 q0。以 d = A(p - p0) 计算世界增量；镜像点写 q0 + A⁻¹(d - 2d[k]e[k])。面内点写 p0 + A⁻¹(d - d[k]e[k])。这样旋转、非均匀缩放、负缩放及平移均以同一世界镜面为准，允许阈值内的原始残差保持不变，零拖动不重排顶点。可预计算 A⁻¹e[k] 和 A 第 k 行。主点起点必须来自稳定的 td.iloc 或显式保存的每对起点，不能从 q0 反推。镜像点的 td_mirror.iloc 仍为自身局部原位。面内点不要让局部零轴逻辑再执行一次。世界约束不保证局部刚性分组与原标记相同，首版对镜像变换的 PARTIAL_TYPE_GROUP 降级为完整更新，避免法线或三角化沿错误假设跳过。

## 失败边界

首版只做单个本地可写、单用户编辑网格。无效目标、共享或多编辑、组件独显、活动形变笼和 Mirror 裁剪冲突时，在目标变换开始前提示并取消，不自动改设置或悄悄回落到物体镜像。软选会让 use_select=false，未选双侧都参与数据构造，需要另定主侧与权重，因此先拒绝。自动合并和拆分会按 tc.data_mirror 追加几何操作，首版先拒绝。原生隐藏点按可见范围保护；普通隔离若无法可靠区分组件独显，可以先拒绝整个局部视图。提示明确“退出局部视图 / 关闭衰减或自动合并，或在对称菜单取消世界（变换）”。不为普通非 W/E/R 操作改变任何原生规则。

后续统一验收重点为偏移旋转和非均匀缩放、负缩放、两侧混选和缝点、重复及隐藏候选、取消和撤销重做、恢复原多轴拓扑、双视区不同轴与普通 Blender 布局。功能开发阶段，运行验收后置。

## 编辑网格候选

world.patch 仅修改 transform_convert_mesh.cc。依赖入口提前锁存 TransInfo.axismeld_world_mirror_axis，0 原生，1–3 世界 X/Y/Z。操作身份、模式切换、参数重放、菜单与 HUD 由入口层处理。无需扩展其它公共结构。文件内 TransCustomDataMesh 保存 WorldMirror，逐对源起点与原生 data_mirror 同序，清理回调一并释放。KDTree<double3> 只在创建时存在，省略平行镜面的共同平移，正反查询各至多接受一个可见点，缝点在面上的投影也须唯一。映射失败释放临时表并交回原生空数据取消流程。

首版拒绝所有局部视图、编辑笼、实时 Mirror 裁剪、比例编辑、自动合并或拆分、禁镜像、共享或不可编辑对象、不可逆及精度不足的矩阵。普通形态键继续服从 Blender 的锁定检查。实际原生伪逆与正向矩阵乘积须接近单位阵。使用局部增量及预计算的 A⁻¹e 与 eᵀA，初始化后不再查邻点。超出浮点范围时取消并调用原生 restoreTransObjects。取消与交互期间均强制 PARTIAL_TYPE_ALL，重算法线与三角化覆盖所有受影响顶点及镜像点。尚未编译或运行。
