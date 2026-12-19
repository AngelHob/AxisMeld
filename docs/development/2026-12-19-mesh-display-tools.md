# Mesh Display 工具选项格

Maya 2026 的 ModelingMeshDisplayMenu 给 PaintVertexColorTool 配了 PaintVertexColorToolOptions，给 PolygonNormalEditTool 配了启动工具并展开工具属性的匿名选项。保留现有正文和交互键，两个选项格单独派发，不作 Recent 重放。

- color.paint_mode.options 从物体模式进入顶点绘制并展开现有 Tool 页。沿用单选本地可编辑网格，限制单用户、已有可绘制的活动颜色层，避免 Blender 进入模式时创建颜色。只使用当前笔刷，不切换资产、不设置颜色。右侧页分离或布局锁不允许展开时不可用。若进入后没有笔刷工具或不能显示设置，退出本次新进入的模式。成功才登记 paint_return 的 Q/W/E/R 返回会话。已经绘制时仍可通过原有工具设置访问。
- normals.rotate.options 由确认框调用 transform.rotate_normal 的非模态入口。Blender 直接把旋转矩阵作用于局部拆分法线，因此传单位坐标基的 X/Y/Z 轴，角度用原生旋转单位。单物体、顶点选择，沿用 vertex_normal 的隐藏和独显邻面保护，确认时对照来源视口和选择签名。一次撤销，不写物体变换，不模拟 Maya 的持久法线锁。

待验包括画笔与 Q/W/E/R 返回、侧栏锁和笔刷不可用时的退出，以及旋转物体下的局部法线方向、取消、切换选区与撤销。
