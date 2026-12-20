# R791 笔画管状副本与外侧约束

## 对照

- Maya paintEffects/paintEffectsMeshQuality.mel 的 Tube Sections 是管状截面分段，startup/buildDisplayMenu.mel 的 paintEffectsDisplay -me 切换网格表示。已有 stroke_convert 是固定半径静态网格或中心线，stroke_nurbs 是单根等半径曲面。这里保留逐点半径，在独立 3D POLY 曲线上使用原生 ROUND 完整倒角，源笔画不变。curve_bevel.cc 的 curve_bevel_make_full_circle 使用 4 + 2 × bevel_resolution。选中该副本可继续调分段、半径倍率和封口。显示只切换该副本 Object.display_type 的 SOLID/WIRE，不改全局显示偏好。无树叶、花瓣等生成器。
- paintEffects/makeCollidePaintEffects.mel 向笔画连接碰撞表面。MOD_grease_pencil_shrinkwrap.cc 允许在蜡笔指定图层上调用 Blender 原生收缩包裹，shrinkwrap.cc 的 OUTSIDE 按最近表面法向区分内外。只对点作外侧约束，无动态反应，不保证线段、笔宽、自交或凹角无穿透。只接受单连通、流形、一致朝外的静态网格；复用 distribution_dynamics._closed 和 distribution_copy._geometry。保留渲染可见性，明确新增修改器对该图层各帧、渲染都生效，移除即可恢复。
- setLineModifierFillObject.mel 要求 lineModifier.inputMesh 及 occupyAttraction。GitHub 检索的[蜡笔填充工具](https://github.com/wlk-r-dev/blender-manual-4.5/blob/main/grease_pencil/modes/draw/tools/fill.md)属于二维封闭区域，不对应体积吸引，保灰。

## 保护

复用原视区延迟派发和确认，重新读取来源、选择、拓扑与参数。只在物体模式及全局撤销可用时操作。创建限定当前帧可见实线折线、均匀变换，副本放在世界 X 侧并选中，排除渲染，不复制材质，不持有依赖。调参仅接受带本工具版本标志且独占、无动画的可编辑圆管副本，原生几何预算为 100 万截面顶点。失败只回收新增对象和数据或恢复旧参数。
