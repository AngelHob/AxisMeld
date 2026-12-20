# 关系编辑器的共用入口

沿用本机 Maya 2026 WindowMenu.mel 的 CharacterSetEditor、DeformerSetEditor、DynamicRelationshipEditor 和 RenderPassSetEditor 对应位置。顶栏、热盒、菜单搜索、分离菜单共用同一份标识、目标与可用性。“面板 → 面板 → 动力学关系编辑器”沿用同一个力场权重弹层，保留布局和现有原生属性入口。

| 原位置 | 可直接编辑的 Blender 关系 |
| --- | --- |
| Character Sets | 场景自定义插帧集及其通道路径，保留姿态选择集的独立入口 |
| Deformer Sets | 活动网格的现有修改器和顶点组遮罩，不修改权重 |
| Dynamic Relationships | 活动物体已有模拟系统的效应器集合和力场权重 |
| Render Pass Sets | 当前视图层的原生渲染通道，随引擎变化 |

不引入外部库，不模拟未实现的 Maya 求解器。保留单独开发文档和原热盒父项、身份及目标失效限制。待集中验证 BI-H01 / RET-02 / RET-16 / MB-17。
