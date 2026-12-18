# E 工具菜单的自由旋转

Maya 2026 的 rotateMarkingMenuImpl.mel 第 132–134 行与 manipRotateValues.mel 第 80–84 行都读写 manipRotateContext.centerTrackball。resources/MayaStrings 的 kCenterTrackballAnn 说明该项允许在操纵器内部空白处拖动。Rotate Center 另有独立的枢轴设置。

Blender 的 transform_gizmo_3d.cc 已将内部填充圆盘 MAN_AXIS_ROT_T 设为背景命中并绑定 TRANSFORM_OT_trackball。外圆 MAN_AXIS_ROT_C 和三轴环走普通旋转。保持现有默认开启，按视区用 SpaceView3D.axismeld_free_rotate 读取或恢复开关。负向位存在 View3D.runtime.flag，不持久化、不参与动画、不复制一套旋转算法。

只在 Maya 键位、Maya 布局、内置旋转工具、可编辑活动网格的物体或编辑模式生效。关闭时在原生非模态绘制准备中隐藏填充圆盘，并忽略该圆盘可能遗留的高亮键图。其他轴柄、选轴中键、Alt 导航、Shift 轴柄、原生 Trackball 命令及已开始的变换不变。关闭后空白区沿用底层工具键图，不保证禁用一切旋转。菜单沿用原有 Free Rotate 行，不引入快捷键。

待统一实窗验收。比较同一内圈空白点开关前后操作者，覆盖鼠标未移动的旧高亮、外圈和三轴、持轴中键、Alt 中键、Shift 轴柄、Esc、双视区以及切回普通布局。
