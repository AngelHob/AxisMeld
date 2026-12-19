# 着色 · 当前视区包围盒

本轮保留灰项。Maya 2026 的 others/createModelPanelMenu.mel 第 2454–2456、2601–2603 行对指定 modelEditor 设置并回读 displayAppearance boundingBox。对应 maya.pane.shading.bounding_box，无 RTC，是与其他着色方式互斥的单选项。Display → Object Display 中已有的物体包围盒、几何转包围盒均不能代替它。

## 能复用的部分与缺口

* draw/intern/draw_context.cc 第 1496 行起按视图着色选择 Workbench 等引擎，只有线框、实体、材质预览和渲染等现成路径。workbench_engine.cc 第 169–179 行依据物体显示类型和可见性画实体。临时写 Object.display_type、show_bounds、display_bounds_type 或求值物体会跨视图生效。将视图改为 Wire 也仍会显示真实边。
* draw/engines/overlay/overlay_bounds.hh 第 64–94、137–152、211–224 行提供求值几何的局部边界、世界矩阵、立方体线框、深度测试与物体选择 ID。当前路径读取物体的 dt、dtx 和 boundtype，附加显示还可能同时画刚体碰撞形状。不能只强制 draw_bounds 为真。overlay_instance.cc 第 536–561、649–710 行还会提交实体深度、线框和附加内容，overlay_outline.hh 第 145 行仍按物体类型判断轮廓。仅加 POST_VIEW 绘制会留下原模型的遮挡及命中。
* editors/transform/transform_snap_object.cc 第 860、875、1212 行按物体显示类型处理射线、表面及投影吸附。隐藏图形批次不会自动禁止不可见三角形吸附。已有曲面控制笼在第 702 行按视图过滤，适合借用其作用域，不适合复用其仅限活动编辑物体的判断。
* GitHub 的 [bbox-tools](https://github.com/synathena/bbox-tools) 与 [blender-bounding-box](https://github.com/thanhph111/blender-bounding-box) 均标示 GPL-3.0。前者的 Draw BBox 生成并设父级的网格，后者按世界或活动物体坐标创建边界网格。两者都会新增场景对象，未引入源码或依赖。

## 可落地的受限方案

后续可将入口明确标为「网格包围盒（当前视区）」并限定 Maya 物体模式、普通实体视图、叠加开启、非透显、非独显。只处理原始和求值类型均为 Mesh、无实例和粒子、无特殊前置绘制的普通对象；其余对象保留原显示。无有效边界时保持原状，不用虚构的单位盒。每次只改变来源 View3D 的运行态，四分视图共享同一 View3D，首版宜拒绝。选择其他着色、切模式、切场景、分窗复制或失效时清除临时状态，不恢复陈旧状态。退出操作始终可达。

1. 参考 view3d_axismeld_views.cc 的运行期视图记录，在 DRWContext 仅对交互视口、选择与深度通道捕获一致的条件。显式排除视窗渲染、图像输出、引擎渲染、缩略图和离屏绘制。按 workbench_state.cc 第 109 行的历史失效方式单独记录切换，防止静止 TAA 重用旧实体帧。
2. 对同一候选，在交互 Workbench 分发处跳过实体。在 Overlay 的 object_sync 预通道前只提交原生 OB_BOUND_BOX 及允许的原点，复用 select_id 和裁剪，保留不可选对象的选择限制。不要替换 Object 指针、修改 dt 或绕过物体可见性。采用原生线框点击，盒内空白不构成实体遮挡，不能承诺整盒内部均可选。若要求阻挡盒内后方对象，需另做深度和拾取策略，不能仅复用该线框。
3. 所有射线、吸附、点选和框选使用同一视区候选条件，确认各自的深度与选择缓存均失效。对盒内真实表面禁用吸附；不能拦截的操作须先退出该临时模式。原生对象中心选择保留。菜单、热盒同时回读同一状态，实体与包围盒不得同时勾选。

这需要编辑器运行态、视区分发、叠加选择、Workbench 历史、吸附及菜单共同配合，超出单个菜单适配。暂不注册任何新入口。后续集中验收以双视图同一网格、空白与盒边拾取、前后遮挡、切换后静止画面、原视图与输出不变为准；本轮仅做源码调研。
