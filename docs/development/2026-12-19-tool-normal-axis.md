# W/R 的 Normal 方向和 W 的 Update [UVN] Triad

暂不启用三个菜单项。保留主环 Component、沿法线推拉、表面滑移及已有方向设置。没有改动内核、菜单、场景或键图。

## 目标行为

本机 Maya 2026 scripts/others/manipMoveProperties.mel 第 35 行与 manipScaleProperties.mel 第 24 行分别设置工具 mode 3。manipMoveValues.mel 第 164–181 行仅在 mode 3 显示 interactiveUpdate。[Move Tool](https://help.autodesk.com/cloudhelp/ENU/MayaCRE-Basics/files/GUID-9BCE8B23-6DA6-4C7F-B897-7E25D6E8A865.htm) 和 [Scale Tool](https://help.autodesk.com/cloudhelp/ENU/MayaCRE-Basics/files/GUID-487B6A23-E135-45E2-94F1-B0D59D6B6F33.htm) 要求以曲面 U、V 和法线指示方向。W 默认依据移动后的表面更新手柄，关闭时保留原曲面方向。这里的 U、V 是曲面方向。工具约束的 Along Normals 属于另一设置。

## 可复用部分和缺口

- scripts/modules/axismeld/tool_hotbox.py 已用 NORMAL 表示 Component。普通变换共用一组轴。transform_constraints.cc 的 setUserConstraint 可在 checkUseAxisMatrix 通过时按元素使用不同矩阵，但 transform.cc 第 2436 行将其局限于独立原点和特定类型，排除了 OB_SURF。
- transform_convert_curve.cc 第 358 行仅为 pntsv == 1 的单向样条控制点建立局部矩阵。transform_orientations.cc 第 1313 行同样限制了多点方向计算。二维 NURBS 曲面缺少可直接使用的逐点参数切线。
- transform_convert_mesh.cc 第 754、1470 行按连选边面分岛，单独点使用 transform_orientations.cc 的 createSpaceNormal，由固定参考轴和顶点法线构造正交基。即使法线相同，曲面 U 方向仍可不同。切换独立原点还会改变缩放中心。不能将其作为 W/R 的逐点曲面方向。原生轴矩阵在初始化时建立，也没有现成开关让变形中手柄跟随新曲面。
- GitHub 检索 Blender 顶点切向手柄和 NURBS 控制点方向，找到的 [Y.A.V.N.E.](https://github.com/fedackb/yavne) 编辑顶点法线，[Copy2](https://github.com/elfnor/copy2_blender_addon) 在组件位置复制对象，均没有对应交互。不引入依赖。

## 恢复开发的最小条件

优先单个二维 NURBS 片的少量控制点。需要明确控制点到参数位置的对应、可拾取的三轴和逐点变换，区分原始与更新后的曲面方向，并能在退化或撤销时无损还原。未解决这些条件前，不增加无效果开关。仅做源码与公开资料调研，运行验证后置。
