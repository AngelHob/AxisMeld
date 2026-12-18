# 两条开放折线的三维交点与分段 · 2026-12-19

## 命令含义与映射

本机 Maya 2026 startup/defaultRunTimeCommands.mel 第 7895、7923、7937 行经各自 ToolScript 进入操作。others/performAlign.mel 第 27–48 行涉及位置、切向和曲率连续，原生对齐手柄只作用单个 Bézier 点，不能代替两曲线对齐。AlignCurve 保留灰项。

others/intersectCrvPreset.mel 第 95–150 行按各曲线参数创建定位器，有历史时还会重算。选取其无历史、无方向投影的空间点用途，明确命名为“标记折线静态交点”。单个交点只建一个普通空物体，避免重叠图标。它不追随路径，不启用路径动画。others/cutCurvePreset.mel 第 508 行起允许保留原件、所有片段、互相切割。采用这一组合，命名为“在交点分割两条折线副本”，输出四个独立 Poly 物体。

## 实现取舍

Blender curve.split 依赖编辑选择，Geometry Nodes 的 Trim Curve 节点按长度或比例截取，都不求两条线的交点。使用 mathutils.geometry.intersect_line_line 和 intersect_point_line（source/blender/python/mathutils/mathutils_geometry.cc），对有限线段再检查参数、并行退化、最近点距离和唯一性。切割只拆分线性点序列，保留未切点，按交点参数插值半径与倾角，不建立临时节点、修改器或历史。沿用 Blender 5.x SplinePoint 的三维 co。保留源物体变换及该样条实际材质，四个新对象只含片段数据，不复制来源标签、自定义属性、动画和其它材质槽。原件保持可见，选择交给新结果。中途失败只回收本次新建项并恢复原选择，回收不全须保留撤销入口。

仅普通物体模式，当前可写集合，两条静态、可见、无厚度的开放 3D Poly，各单样条 2–65 点。热盒只预检输入，执行时最多比较 4096 对线段。限定一个严格内交点，使用局部归一化坐标核算，允许较短线段长度的百万分之一以内浮点误差，世界距离上限 0.00001 Blender 单位。拒绝多交点、端点接触、包围盒重叠且接近平行的歧义、退化或精度不足。无视图投影、闭合、Bézier 或 NURBS 降采样，保留全部原有命令和快捷键。

## 已查看的上游实现

- [Blender Curve Tools intersections.py](https://github.com/blender/blender-addons/blob/main/curve_tools/intersections.py) 文件头为 GPL-2.0-or-later，依赖 bpy、mathutils、mathematics、curves、util 与 scene.curvetools。使用 Bézier 采样及相应设置，不能直接作为纯 Poly 线段限定接口。
- [operators.py](https://github.com/blender/blender-addons/blob/main/curve_tools/operators.py) 同文件头许可，操作器还需要 properties、surfaces、internal 等模块。[cad.py](https://github.com/blender/blender-addons/blob/main/curve_tools/cad.py) 同文件头许可，第 71–86 行从活动数据获取选中的 Bézier 段，调用 internal.bezierMultiIntersection。均未引入、下载或注册。此处只在本机 Blender 原生 API 上做适配。

待统一验收含旋转和非均匀缩放的非中点交叉、近距异面和多交拒绝、四段方向与原材质、用户原件及单次撤销。开发阶段不运行验证。
