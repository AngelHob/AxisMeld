# R773 单点与胶囊代理的防穿入约束

本机 Maya 2026 scripts/muscle/cMuscle.mel 第 383–394、3873–4000、4050–4115 行把跟随与受驱动变换分开，按 muscleData 连接或断开。这里保留输入和输出之分，输出只是一枚新建、不渲染的 Empty。原物体、原子级、骨骼和选择保持原样。用户可用该空物体的位置作其他控制输入。

- 创建时单选本地物体，在场景根创建十字空物体，世界空间 Copy Location 跟随原点。
- 连接时选该点和一枚 R766 胶囊，在跟随后加 Shrinkwrap 的 NEAREST_SURFACE + OUTSIDE。间距为胶囊局部单位，默认零。使用求值后的实际封闭凸网格，按最近点和法线推到外侧。约束只处理单点，不保证整物体、跨帧路径或多胶囊碰撞。法线、形状或依赖后续被手工修改会影响结果。
- 断开时选已绑定点，可同时选其目标。仅移除带同一随机标识的外侧约束，保留跟随。保留对已失效目标的解除能力。
- 每次确认重取窗口、选区、原生约束、来源与目标身份。连接限定静态本地胶囊和可选的独立端点，排除父子、驱动和额外节点依赖，确认前复核网格封闭、朝向、凸性。只在操作时做昂贵检查。创建及绑定失败撤回新增内容，断开是单步移除，统一原生撤销。

Blender 源码依据为 blenkernel/intern/constraint.cc 的 shrinkwrap_get_tarmat、shrinkwrap.cc 的 shrinkwrap_snap_with_side 及 makesrna/intern/rna_constraint.cc。Limit Distance 只处理球心距离，原生 Shrinkwrap 已能处理此范围，无需其他依赖。
