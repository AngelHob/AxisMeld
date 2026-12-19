# W/E/R 仅校正 UV 的编辑器路径

由外层限制 Maya 工具的真实手势。网格入口仅在 axismeld_preserve_uv 且场景未开启全属性校正时允许平移、旋转、缩放及轨迹球的 UV 分支。场景开关与滑动校正保持原义。按容器跳过非基础形态、含 CD_MDISPS 或多级细分修改器、没有公开 UV 层的网格。成功分配 UV 校正记录后设置 axismeld_uv_corrected，供重放保护使用。

- 沿用 mesh_customdatacorrect 的原始面副本、镜像顶点、退化面替代、角度权重和 Keep Connected 合并。仅处理 BMesh 面角域非空且非点前缀的 CD_PROP_FLOAT2。层号只在初始化时筛选，禁用连接合并时亦保留插值层表。
- BM_loop_interp_from_face 内部直接调用全层 CustomData_bmesh_interp，没有公开的独立权重接口。编辑器按其投影步骤复用 BM_face_calc_tangent_auto、axis_dominant_v3_to_m3 和 interp_weights_poly_v2，每个面角仅计算一次权重，再把已经应用层偏移的源和目标交给 CustomData_bmesh_interp_n。原生分支继续调用 BM_loop_interp_from_face。初始化的退化面替代与预览遵守同一过滤。
- 取消只拷回原始 UV 坐标，避免全层属性恢复影响其它内容。模式切换先还原并释放旧 UV 记录，避免带入未启用校正的工具。层偏移依赖 BM_mesh_copy_init_customdata_all_layers 与原面角相同的布局。无临时属性，无场景写入，不改内核或自定义撤销。

后续手验多 UV 层与颜色并存、隐藏属性、固定及选择标记、镜像、退化面、取消、模式切换、撤销与原生全属性开关。
