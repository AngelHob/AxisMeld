# 2026-12-19 网格悬停预选

Maya 2026 commonSelectOptionsPopup.mel 分别调用 selectPref 的 psh、preSelectClosest、preSelectBackfacing。前两项由 Q/W/E/R 的 Select 子菜单共用。背面项维持原状。AxisMeld edit_preselection 是提交前的临时实选，悬停不能借用。Poly Build 的原生 gizmo 还会取得手势优先级并根据修饰键绘制删改预览，也不适合作为常驻工具。

每个 View3D 的 runtime.flag 增加两位，仅通过隐藏且不可动画的 RNA 开关暴露。默认不显示，最近组件默认开。仅编辑网格、单一选择域、AxisMeld Maya 布局的选择和移动旋转缩放工具。沿用 Blender 实体视图深度测试。最近打开用原生选择容差，关闭用点边紧贴容差和面直接采样。该范围受本视窗像素容差限制，不能隔空寻找任意远的组件。透显、背面专用设置、混合域、裁切区和专用工具不扩展。

以区域 UI handler 只观察鼠标并固定返回 CONTINUE，沿用 EDBM 各单域 nearest_ex，禁用循环及选中偏置，避免 unified_findnearest 写入鼠标循环状态。使用编辑笼的对应坐标和 EDBM_preselect_elem 绘制蓝色点、线或面轮廓。未确认的组件独显映射不画。只留单次描边的坐标快照，不持有网格指针。区域的 draw_overlay 在视区合成时绘制，失焦、移出、视图变化、进入模态、离开编辑、布局切换或数据失效时清空。无持续操作器、键图、历史写入或额外计时器。

待集成确认点边面命中与空白、最近开关、隐藏与遮挡、双窗移出和失焦、切模式、菜单和原生变换及撤销。确认仅悬停不动选择、活动项、历史和工具。性能关注大网格的原生选择缓冲成本和非启用视窗的空回调。
