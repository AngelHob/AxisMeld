# 整网自由面角法线

Maya 2026 startup/defaultRunTimeCommands.mel 第 11943、11951 行展开组件后调用 polyNormalPerVertex -fn 或 -ufn。Blender 没有逐角锁位。Mesh Display 的 Set to Face、Average 和选项已通过 modeling_mesh.py 的 NORMAL_OPTIONS 接入。保留已有命令和剪贴板。GitHub [stash_vertex_normals](https://github.com/pixelbutterfly/stash_vertex_normals) 方向是暂存与恢复法线，没有发现兼容本项目的持久逐角锁定接口。

仅在物体模式将两行明确改名为“存储整网自由面角法线…”和“清除整网自由面角法线…”。只支持单选、活动、可见、本地可编辑、未共享、无修改器及形态键的完整网格。组件隐藏、动画数据、同名异构层或选区改变拒绝。整网意味着所有面角，不读取编辑模式残留选择。对话框列出网格、对象、角数、数据范围和后果。每次提交重新核对来源、网格身份、拓扑、位置、法线内容及层身份。禁用重放及无确认执行。

1. 仅在没有 custom_normal 的情况下存储。mesh_data.cc 的 Add Custom Normals Data 初始化空的 INT16_2D，无法保存当前局部向量。复用 node_geo_set_mesh_normal.cc 的 Free 模式存储约定，将 Blender Mesh.corner_normals 复制到 CORNER/FLOAT_VECTOR 的 custom_normal。mesh_normals.cc 第 490 行直接读取该域。只接受有限、近似单位的向量。写失败只移除本次创建层。
2. 清除仅处理确切的 CORNER/FLOAT_VECTOR 自由法线，明确包含外部导入或手工建立的同类数据。复用 Blender mesh.customdata_custom_splitnormals_clear，限定目标网格并在确认前后排除短整数、点、面及其他域。保留锐边和光滑标志。删除后使用 Blender 自动计算，支持原生撤销。
3. 不承诺后续操作维持自由法线。bmesh_mesh_normals.cc 第 1879 行起的 bm_lnorspace_ensure_from_free_normals 会将浮点向量转入法线空间。editmesh_tools.cc 的 RESET 还会清空内部法线剪贴板，不能用于安全局部解锁。

待验阴影保持、改变局部顶点后向量、确认取消、同名替换、共享数据、隐藏面、跨场景改选、原生撤销和重做、保存重开、锐边与剪贴板不变。未进行测试、编译或验证。
