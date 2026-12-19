# Windows → Relationship Editors · 选中物体的关系

基线 b46d74af317。Maya 2026 的 LayerRelationshipEditor 和 PartitionEditor 分别调用 relationshipEditor.mel 的 displayLayers、partitionMembership。Blender 集合可以多重归属，AxisMeld 分区只约束本地物体快速选择集。保留整棵视层树的 window.display_layers 和管理集合分区结构的 selection.object_partition。新增入口展示按当前选择统计的直接归属和互斥关系，不创建 Maya 显示层或更换工作区。

仅在 Maya 物体模式的来源视区、活动物体也在选区内时打开。沿用 OBJECT_WINDOWS 顶栏身份和热盒松键后延迟检查。确认窗默认查看，列表显示当前可见非根集合，或已有分区中的对象集；一行一个目标。计数为选中物体中的直属数和该行总数。集合按唯一 ID 遍历一次直接链接，分区由 quick_sets._candidates 一次扫描所有标签再按槽取成员。列表只读快照，无逐帧全场景遍历。不完整、来源绑定、互斥冲突、链接或删空不允许写。源损坏不猜测。

只有显式添加或移除并确认才写。重新解析来源、工作区、场景、视层、选择及成员，旧窗口不跟随选择。集合复用 layer_edit 原生链接与根集合保护，可能影响其他场景和渲染。快速集用 quick_sets.edit 原子修订，不移动其它集成员。一次撤销。独立 R3 用例覆盖入口无副作用、取消、过期、增减、冲突保护。
