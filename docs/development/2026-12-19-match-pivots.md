# 匹配枢轴位置

本机 Maya 2026 的 defaultRunTimeCommands.mel 通过 performMatchPivots 0 调用 performMatchPivots.mel。默认同时启用 matchRotPivot、matchScalePivot，关闭 matchPivotOrient，执行 matchTransform -piv。ZeroPivot 使用 xform -ztp，BakeCustomPivot 依赖操纵器的自定义轴。Blender 的单一原点无法表示两套偏移或自定义轴，这两项和独立方向选项继续保留原状态。已有 Center Pivot、变换中心与 Origin to 3D Cursor 不变。

Modify → Match Transformations → Match Pivots 仅适配双选独立静态网格。活动物体为参照，确认窗显示两端及位置语义。原件世界几何维持原位，非活动物体的局部顶点和位置通道随 Blender 原点改变。依赖局部坐标的程序材质可能变化。没有设置新的模式、坐标系或键位，不做重复命令。

调用前和确认时核对视区、物体和网格身份、矩阵与选择。禁止共享、关联、子级、动画和自动关键帧、约束、形态键、修改器、刚体、退化变换、局部视图及无撤销等情况。项目外部引用等昂贵检测只在操作时执行。仅在原生 object.origin_set 调用期间借用当前场景的游标位置，finally 恢复。通过上下文覆盖限制 selected_editable_objects 到非活动物体，保留真实选择、活动物体和游标方向。object_transform.cc 的 ORIGIN_TO_CURSOR 分支调用 mesh_translate 并对位置作反向补偿。外层操作负责一步撤销。

待集成时由主线程刷新现有覆盖表，移走旧 MatchPivots 灰行。待验含带旋转及非等比缩放的静态网格对齐、世界顶点容差、游标及选区恢复、取消与一次撤销，另查共享、动画和确认中切换活动物体时拒绝。未进行验证。
