# MASH 实用工具中的变形副本

Maya 2026 MASHCreateUI.mel 的 MASHaddDeformer 连接 Waiter.outputPoints 与变形器，MASHaddBlendDeformer 生成可调 Blend，MASHinitStrings.mel 指引将改形后的网格作为目标。MASHaddJiggleDeformer 接入时间，现有 deform.jiggle 已用 Blender Soft Body Goal 实现弹性控制，菜单复用原确认框与命令，不另注册。

## 实际提供的两种当前帧快照

- AddMashDeformer → mash.deform_points。活动静态网格为基底，同时选中一个 AxisMeld 分布。复用 distribution_cache._sample 读取真实实例平移或散点输出，依次核对行列与原排列。要求点数等于基底顶点数，按索引把分布世界坐标转到副本局部坐标。实化输出、云实例、额外节点栈不支持。按索引映射可能造成面折叠，确认前说明。
- AddMashBlendDeformer → mash.blend_mesh。两个静态网格，活动者为基底，另一物体为目标。用 transfer_attributes._topology 比较有序边、面与面角索引并排除隐藏组件。采用目标局部坐标以忽略副本摆放位置。与形态键目标工具一样，点的语义对应由用户保证。
- 两者均只向全新独立网格写入 Basis 和一个相对形态键，滑块默认 0.5。源物体保持选择、活动、数据及层级。新物体链接到当前场景根，初始禁止渲染。没有实时连接、MASH 衰减或专用模拟。只读菜单阶段不复制网格，弹窗和确认时复查同一视区、选择、求值帧、变换、拓扑与坐标。只允许本地单用户、无跨场景或实例共享的输入，基底与混合目标不能有父级、动画、物理、约束或修改器。失败仅清理本次新建数据，不完整清理保留撤销。
