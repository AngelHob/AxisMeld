# 防止拖动缩放翻转

Maya 2026 scaleMarkingMenuImpl.mel 和 manipScaleValues.mel 读写 Scale 工具上下文的 preventNegativeScale。AxisMeld 的 R 菜单保留已有槽位，建议实际名称“拖动缩放不翻转 / Prevent Flip While Scaling”。本功能仅限制当前 Maya 视窗鼠标手势产生的负倍率，不约束最终对象属性，也不修改用户已有的负缩放。默认关闭，SpaceView3D.axismeld_prevent_negative_scale 为不可动画、不保存的 runtime.flag 第 9 位。

Blender 的自由缩放 INPUT_SPRING_FLIP 会根据起点方向改变正负，轴柄走 INPUT_CUSTOM_RATIO。使用原生 MouseInput.post 接住这两个回调输出的倍率并取绝对值，在原生捕捉、数值解析、轴约束、矩阵与重做记录之前处理。经过中心后按距离重新放大，精确零值仍允许，不添加最小比例、不改变已有吸附步长和自动合并语义。镜像物体保持初始轴的符号关系，约束与其他求值结果不由此功能保证。

仅限使用 Maya 键位的主布局，3D 视窗中由原生 Resize 直接发起的物体和编辑网格手势。排除带 value 的调用、宏、非交互、重做、只影响位置或原点以及其他数据域。脚本仅用 INVOKE_DEFAULT 无 value 打开真实鼠标手势时，后续手动拖动仍属交互。程序直接指定数值、工具中的明确数字输入及原生镜像命令保持原有行为。按启动时设置决定，不注册常驻监听。若在同一变换中切去移动或旋转，回调必须立即无效。已有 post 回调不覆盖。

待统一验收自由缩放和轴柄过中心、原有负比例物体、负数键入、编辑网格、步进吸附、取消和重做、两窗状态及普通 Blender 布局。此批仅交付候选。
