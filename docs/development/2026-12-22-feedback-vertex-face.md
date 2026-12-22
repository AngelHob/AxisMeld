# 顶点面 · 试用反馈 12

[原图](https://raw.githubusercontent.com/AngelHob/AxisMeld/5bd16d6fcd8dbbedd9b66299e4e51fca6fa15adc/0.1.2/vertex-face-display.png) 中大面上的蓝色方块与对应顶点相距较远。[Maya Select 菜单](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-D1BBC051-0EE7-4A91-B4FF-2A369764EC8B) 说明 Vertex Face 和 Alt+F9，未指定标记像素、形状和颜色。下面的形状与颜色是此次可读性设计。Blender 的 [原生选择域](https://docs.blender.org/manual/en/5.4/modeling/meshes/selecting/introduction.html) 和本树 rna_scene.cc 的 mesh_select_mode 只有点、边、面。继续按 (面索引, 顶点索引) 临时选择，不向文件增加第四种模式。

- 保留 [原快捷键](2026-12-19-material-corner-keys.md)、命令 ID、SW 方向和转换命令。入口统一为 Vertex Face / 顶点面。状态栏精简，保留现有鼠标组合、1/2/3、回车、Esc、取色与赋色。
- 标记从顶点向面内移，平面凸四边形沿面内对角线，凹多边形和非平面四边形仍限定在关联三角形内。按 UI 缩放限制屏幕偏移，使用齐次权重还原世界点，同一点用于深度、绘制和点击。洋红圆点配深色短尾，尾尖朝向对应顶点。黄色放大表示选中，悬停改变轮廓，保留选中填色。
- 复用几何快照、BVH、视图变化检测、原有遮挡与 X-Ray 规则。拾取空间分格，悬停只绘制单个标记，不扫描全部面角。维持 16,384 面角上限。测试包含斜视立方体、正面遮挡、X-Ray、缩放、高 DPI、凹面、选中切换、取消和转换。自动检查与实体鼠标体验单独记录。
