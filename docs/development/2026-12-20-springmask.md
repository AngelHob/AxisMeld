# R715 物体模式的刚体弹簧空物体拾取

Maya 2026 的 startup/buildSelectComponentMM.mel 第 95–96 行切换 springComponent。Blender 没有该粒子弹簧组件域。此处明确标为“刚体弹簧空物体”，仅匹配 OB_EMPTY 上类型为 RBC_TYPE_6DOF_SPRING、约束已启用且线性或角度至少一轴弹簧开关为真的物体。按原生 rigidbody.cc 的六个弹簧启用位识别，不判断约束对象配对、模拟世界运行状态、弹性系数或求解结果。

复用图像空物体遮罩已有拾取过滤入口，仅在 Maya 主布局、Maya 键图、物体模式生效。SpaceView3D.axismeld_pick_spring_empties 默认为真，负逻辑占 runtime.axismeld_display_options 的空闲 bit 4，不新建 DNA 字段，不写工程。仅放开本项，空物体总开关、图像空物体等独立限制仍生效。

点选和框选在 GPU 解析深度前应用两项并集。中心、重叠菜单、套索、刷选、资产与父级提升复用相同判断。选择手柄保留原始显示和避让位置，仅在命中时拒绝被屏蔽的弹簧。开关不改已有选择，替换点选照原生清选，区域选择清选逻辑与原图像遮罩一致。吸管、显隐、渲染、拍屏、模拟、大纲和主动选择命令不变。Python 菜单、预设与重置由主线接入。
