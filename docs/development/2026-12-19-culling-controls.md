# 实体视图的背面保留辅助线和点

本机 Maya 2026 的实际入口在 startup/initHUDScripts.mel 的 setPolygonDisplayBackCulling 与 startup/buildDisplayMenu.mel 的 toggleSurfaceBackfaceCulling。Keep Wire 与 Keep Hard Edges 互斥，Keep Vertices 独立且与 -bcv 取值相反。现有 display.backface_culling 已控制 Blender 实体视区的面剔除，原生线框和编辑笼没有上述三种独立模式。

在 AxisMeld 的 polygon_guides 上增设 display.keep_wire、display.keep_hard_edges、display.keep_vertices。仅物体模式，沿用“限选中项”或全部可见网格的显示范围、当前视区缓存、复选与重置。不替用户开关面剔除。仅在实体、面剔除已开、叠加可见、无透显、无局部视图或区域裁切时启用。离开条件暂停绘制，已勾选项可以关闭。原生线框、编辑笼、独立启用的其他多边形引导不受抑制，可能同时可见。

对求值网格使用原生三角剖分，透视从局部视点、正交从局部朝向判断背面。沿实际多边形边界找边，不显示剖分对角线。仅保留可见相邻三角形全部背向的边或点，轮廓共享项归前侧，硬边取 sharp_edge。隐藏面、边、点，退化和近切向的不确定元素不补绘。不穿过其他实体。几何数据只随原缓存失效重建，导航时只重新分类及生成受影响的批次。每个视区参与本组的可见物体最多 64 个，顶点、边、面角合计不超过 300000，超限整组暂停，启用时给出提示。无全局绘制、场景属性、拾取、材质或渲染改动。

集中验收时对照开口网格正反面、共享轮廓、硬边标记、镜像缩放、透视和正交、实体遮挡，以及切换视区与重置。本阶段不运行验收。
