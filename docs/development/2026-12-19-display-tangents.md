# 多边形切线与背面显示

Maya 2026 buildDisplayMenu.mel 719–724 调用 polyOptions -displayTangent。initHUDScripts.mel 1135 起把三项背面选项分发到 setPolyDisplayBackCulling，buildDisplayMenu.mel 588 起按保留线框、保留硬边、常规剔除及背面顶点组合生效。Blender overlay_prepass.hh 的面剔除、预高亮朝向筛选与显示硬边均不提供这种独立控制。GitHub 检索未找到能与现有渲染及选择分离的同义小实现，三项保留灰，不引外部代码。

display.tangents 接入现有按视窗 polygon_guides、重置和叠加图层，不改普通网格与编辑网格数据。Mesh.calc_tangents 会写临时层；BM_mesh_copy 会重排源索引。因此仅在私有数组上复用同一 bke::mesh::calc_uv_tangent_tris_quads，按角从法线、切线和手性计算副切线。红色为切线，绿色为副切线，方向经物体线性变换后按法线显示长度归一。镜像保留方向，隐藏面不出线。原有深度和透视策略不变。

仅一个普通编辑网格、活动贴图坐标已存在、最多 100000 面角和 100000 顶点。三四边面统一平面着色或统一平滑且无锐边。不接受自定义法线、退化坐标、在编辑态显示的修改器、局部视图、裁剪、奇异变换。菜单仅查常数级条件，执行启用时先构建并缓存，失败说明原因。依赖图几何更新、撤销、重做和编辑状态变化沿用原失效机制，切换活动贴图层另入键；普通导航不逐帧生成。禁用或重置无需再满足几何条件。后续集中核对手性、隐藏与重绘、触发拒绝和其他显示项共存。
