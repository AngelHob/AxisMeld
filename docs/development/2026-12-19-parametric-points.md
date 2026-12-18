# NURBS 曲面编辑点与片中心

Maya 2026 scripts/startup/buildDisplayMenu.mel 的 Display → NURBS 下 Edit Points 和 Patch Centers 分别调用 ToggleEditPoints 和 ToggleSurfaceFaceCenters。沿用 2026-12-19-surface-display.md 区分控制点、参数节点、片中心、等参线。本批仅处理当前 Maya 视区中选中的活动单片传统 NURBS 曲面，不扩展曲线、拾取或场景存储。

## 求值约定

Spline.axismeld_surface_samples(patch_centers=False) 只读返回展平的 (x, y, z, u, v)，U 快变，局部空间，参数为原节点向量的数值。原生 Curve.splines 已通过 BKE_curve_nurbs_get 取得编辑态 Nurb。以 BKE_nurb_makeFaces 相同的开放有效域 [knots[order-1], knots[count]] 遍历非零跨度。编辑点为两个方向不同节点的笛卡尔积，含首尾，连续重复节点只取一次。片中心为各非零跨度的参数中点组合，不代表面积质心。

沿用 curve_surface_copy.cc 的 bke::curves::nurbs::calculate_basis_for_point 和双精度有理加权，每方向只求一次基表。节点不单调、内部不连续、跨度无可表示中点、控制点隐藏、权重或坐标无效时整组返回空。只接开放非 Bézier、两轴阶数 2 至 6、每轴至多 256 个控制点且总数不超过 4096 的曲面。采样与显示分辨率无关，不使用离散求值网格、估算节点或新建几何。

## 显示与保护

沿用 surface_display 的源视区键、叠加、局部视图、裁剪与遮挡限制，形态键、修改器、曲面数据动画不启用新显示。物体变换只取当前求值矩阵。两类点与已有起始线可单独开闭，共用一个按需注册的绘制回调和有界本地坐标缓存。几何更新、撤销、重做、换文件清缓存。关闭时不要求原物体仍可见。不会改全局偏好、场景、选择或控制笼。显示点按真实曲面深度绘制，低分辨率弯曲处可能被离散面遮挡，透显可查看。

待集中验收：夹持双线性面四角和参数中点、非夹持加权三次曲面与精确等参线交点、U/V 分辨率不同时结果不漂移、隐藏及重新显示、两窗独立、控制点移动和撤销、与起始线共存及关闭。当前仅开发。
