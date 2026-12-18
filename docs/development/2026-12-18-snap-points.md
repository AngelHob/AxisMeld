# Modify → Snap Align Objects → Point to Point

本机 Maya 2026 的 defaultRunTimeCommands.mel 第 2692–2731 行区分单点、两对点、三对点及选项。snapPointToPoint.mel 和 snapPointToPointGiven.mel 按选中顺序取末两点，以它们的世界位置差平移第一点所属的整个物体，默认不移动父级。snap2PointsTo2Points.mel 含起点、居中和终点模式及旋转，snap3PointsTo3Points.mel 还要求有序平面及第二次旋转。后两项与选项框保持不可用。

Blender 的 transform_mode_snapsource.cc 在现有变换中交互设置基点，Selection to Active 在编辑模式移动几何，均保留原功能。随附插件中未找到直接对应。GitHub [Mesh Align Plus](https://github.com/egtwobits/mesh_mesh_align_plus) 按[许可头](https://github.com/egtwobits/mesh_mesh_align_plus/blob/master/mesh_mesh_align_plus/__init__.py)为 GPL-3.0-or-later，单 [align_points.py](https://github.com/egtwobits/mesh_mesh_align_plus/blob/master/mesh_mesh_align_plus/align_points.py) 已约 923 行，另依赖几何、GUI 和异常工具。本适配不引入插件或其代码。

只支持两个独立静态网格同时编辑且各选一个可见顶点。跨 BMesh 没有可依赖的全局点击顺序。弹窗以活动物体为固定目标、另一物体为移动源，明确列名并可交换。取消或上下文、点位、物体变换失效均不写。排除父子、共享、驱动、动画、刚体、约束、变形、锁定、自动插帧、局部视图和关闭全局撤销等情况。

使用世界变换求两点位置差，确认后仅写无父级源物体的原生 Object.location，不切换模式或设置吸附。无最近重放，不接受跳过对话的执行。沿用原生 UNDO。ed_undo.cc 对 Object ID 的修改申请前置 MemFile，editmesh_undo.cc 支持该步骤，需实际窗口验证一次撤销和重做能恢复物体位移与双网格选区。

接线后用已有生成器更新建模白名单。保留 axismeld_maya_snap_binding_test.py 对错误绑定和 Selection to Active 的保护，仅更新旧占位行期望。定向检查旋转、非均匀缩放的两网格，交换方向后应仅源平移、两点重合，撤销后源和选区恢复，吸附设置不变。
