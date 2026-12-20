# R727 · 创建节点图和按组打开编辑窗口

依据现有主菜单采集，“创建 → Bifrost Graph”位置接入 Blender 自带 node.new_geometry_nodes_modifier 操作。只在原三维视区的物体模式，针对选中、可编辑、可见的当前物体。原生操作增加修改器与独立节点组，不替换既有节点。标题标明几何节点，保留 Blender 撤销。它没有把 Bifrost 文件转成 Blender 数据。

窗口中的原 Bifrost 图编辑器位置沿用已有几何节点编辑器 action，原菜单标识用于工具架与用户配置，去掉重复的自动补行。原 Bifrost 浏览器与 LookdevX 位置分别提供“几何节点修改器组”和“着色器节点组”，搜索当前文件实际存在的组，以名称、类型、库和会话身份复核，打开固定到该组的独立原生节点窗口。原来跟随活动材质的着色器编辑器与全库资产浏览器保留。复用现有新建窗口和失败回收逻辑，绝不改源区及已有固定窗口。

原生依据为 scripts/startup/bl_operators/geometry_nodes.py 的 NewGeometryNodesModifier 和 rna_space.cc 的 node_tree_set / space_node_node_geometry_nodes_poll。仅在菜单条目存在处替换，不在未采集到的热盒中凭空新增插件章节。

待集中验证 RET-02、RET-23、BI-H01。含旧工具架 ID、不同工作区、重名链接组、关窗、取消、撤销和只读对象。
