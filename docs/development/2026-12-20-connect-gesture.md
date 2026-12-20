# R423 · 连接工具的选择预览、参数手势和落面

[官方操作](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-86D1DC81-4016-4508-9AAF-956D9F8DF6A4.htm)要求先选组件、看到虚线，Shift 追加、Ctrl 移除，Ctrl+Shift+右键切参数，中键横拖改值，Enter 才落面。选一条边可连接整条并排边。[选项](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-2CC9A2F6-A3CA-436E-A39E-187B35BFAB46)包括 Slide、Segments 和 Pinch。本机 Maya 2026 的 modelingToolkitProperties.mel 给出滑移 0.01–0.99、段数 1–50、收拢 -0.99–10。只确定中心默认 0.5、一个分段及参数含义，不假定相同的内部数值曲线。

## 原生复用

Blender 的 BM_mesh_esubdivide 和已有 mesh.axismeld_connect_components 已处理选中对边、相邻四边面带、选择域与失败恢复。[blender-mesh-connect](https://github.com/radcapricorn/blender-mesh-connect)也以局部切环为核心。现有原生路径具备相同基础，不增加插件。只在当前连接工具使用新边带规划，保留原等分入口。预览和提交共用同一份方向和比例计算。仅调用 Blender 原有的切边、插值和连接 API，不改变 BMesh 的公共算法。保持现有只处理可见的单个本地网格、无对称、无形态键和有效四边面带的限制。

## 设计

- 工具不包办选择，继续使用原生选择和框选。单边可扩展到可见的规则并排边。多边/多面保持原来显式选择语义。点路径保留原工具的两种算法。只为可信的计划绘制虚线，不把直线当作跨多面寻路的结果。
- 原生入口新增仅供工具调用的非默认参数，预览读取当前工作区工具属性。滑移沿按稳定顶点索引定向的对边，从一端到另一端。收拢以中点均匀分布为基线，正值向组中心集中，负值向两侧扩展，间隔不得归零。默认位置直接走既有等分。沿真实比例插值数据，拒绝方向冲突和退化后恢复。
- Ctrl+Shift+右键选择滑移、分段或收拢。中键横拖实时改变预览值，松手保留参数，Esc / 右键取消拖动。Enter 或“连接”才把虚线变成真实编辑，保留快捷键改绑、Alt 导航、其它工具和用户原生菜单。按钮与回车走同一路径，参数用当前工作区的工具属性，不写场景自定义字段。

记录 MB-17、BI-H01、D-07、RET-23、TS-08。工具继续开发，测试和验收后置。
