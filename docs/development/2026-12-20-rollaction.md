# R359 胶片枢轴参考点

沿用 R332 的视区辅助线机制。将 View → Camera Settings 中原有的 `maya.pane.view.camera_settings.film_pivot` 映射到 `view.film_pivot`，显示 Blender 相机视图滚转所用的窗口区域中心。相机画框平移后，该位置仍是视区中心。它与移轴后的光轴和输出画框中心分别标示，不提供自定义枢轴。

- 在 `viewport_actions.VIEW_GUIDES` 中登记布尔属性 `SpaceView3D.axismeld_film_pivot`，勾选和执行共用当前视区的同一值。仅切换显示，不更改滚转、相机数据或工程设置。
- 开启条件与 Film Origin 一致，要求 Maya 布局和键图、非全屏活动视区、单视图透视或正交相机、叠加和相机辅助线。绘制暂停时，原入口仍允许清除已开启的标志。宿主缺少该属性时不可用。
- `COMPOSITION_GUIDES` 和 `panel_repeat._CAMERA` 均已展开 `VIEW_GUIDES`，继续沿用原有的相机范围和重复操作保护，不另设路由。
