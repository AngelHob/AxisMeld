# 旋转与缩放中心（共享工具设置）

Maya 2026 rotateMarkingMenuImpl.mel 第 115–128 行有 Default、Object、Manip、Selection，分别控制 manipRotateContext 的 useObjectPivot、useManipPivot 与 useCenterPivot。scaleMarkingMenuImpl.mel 第 146–156 行为独立的缩放操纵器保存前三项。commonSelectionConstraintsOptionsPopup.mel 使用 polySelectConstraint 与 xformConstraint 的持续状态。保留原选择和变换约束灰项，不以一次性选环或滑移冒充约束。

E、R 的伴随列表保留 center 位置。父菜单明确标记共享工具设置。原 default、object、manip 三行按位置显示 Blender 质心点、各自的原点、3D 游标。旋转的 selection 行使用边界框中心，缩放在前三行后补同名行。两端最后补活动元素。标识只为保留位置，界面直接使用真实原生枢轴名。各自的原点按 Blender 当前操作与编辑元素分组，3D 游标只作中心引用。不会移动游标、物体原点或模拟 Maya 独立操纵器状态。

两份列表共用 modeling_common.SETTINGS 中的 pivot.median、pivot.individual、pivot.cursor、pivot.bounds、pivot.active，通过已有 m3_setting 操作与单选态读写当前场景 ToolSettings.transform_pivot_point。影响当前场景使用该工具设置的变换，在标题栏、旋转与缩放菜单同步可见。不注册额外命令、快捷键、历史或自定义存储。公共白名单与快照由主线合入。

待验从标题栏依次切换五个原生中心，E、R 各只勾同一项。菜单选择活动元素和游标时应保留原游标位置、物体原点与其余变换选项。仅开发候选，不运行验收。
