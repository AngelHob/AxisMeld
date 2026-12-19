# 顶点色与材质的视窗预览

Maya 2026 的 startup/defaultRunTimeCommands.mel 第 11721–11838 行将 SetMBSOverwrite 至 SetMBSModulate2 映射到 polyChangeMaterialBlend 0–6，SetCMCNone 和 SetCMCDiffuse 映射到 polyChangeColorMatChannel 0 和 3。本实现仅复用原菜单位置，操作的是当前 Maya 视窗的实体顶点色预览，不写网格、材质、灯、世界、渲染或文件选项。

顶栏和空格热盒共用 M3 的九条固定调用与单选态。沿用显示活动顶点色的可见可编辑活动网格要求，仅物体和网格编辑模式，且需活动颜色属性。显式选择任一预览项时先 reset 掉 Flat / Shade Selected 的临时效果，再进入 SOLID + VERTEX，改变对应的单一运行时字段。混合与照明独立，均以当前视图为单位。无有效来源时拒绝，不自动创建数据。旧版未暴露两个字段时禁用九项。

axismeld_vertex_blend 0 为覆盖。1–6 依次为加、材质减顶点、乘、材质除顶点、平均、两倍乘积。活动网格至少要有一个有效物体材质槽才能开启后六项。整个视图按各面的材质槽混合材质视图显示 RGB，支持多材质。空槽或无材质保留原生顶点色。原生端负责数学和回退，不处理材质节点。

axismeld_vertex_lighting 1 为无光照平光，2 为工作室照明近似漫反射。Ambient、Ambient+Diffuse、Specular 与 Emission 不接。颜色集编辑器在覆盖时提供恢复原视窗照明的入口，写回 0，不要求覆盖原生灯光设置。原显示颜色开关关闭预览时也清除此照明覆盖，保留混合选择。勾选只随当前有效视窗及预览状态显示。

待集中验收时观察双视区隔离、混合方向与默认照明恢复、无颜色拒绝、多材质与空槽回退、从 Flat / Shade Selected 切入、另一视图与源数据不变。
