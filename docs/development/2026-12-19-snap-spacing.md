# W 的保持间距与 X 网格

Maya 2026 本机 scripts/others/translateMarkingMenuImpl.mel 44–46 行和 drInit.mel 3408–3412 行连接 manipMoveContext -snapComponentsRelative。关闭 Keep Spacing 允许组件各自吸附，修改 snap_source 只能更换整组参考点。

SpaceView3D.axismeld_keep_spacing 为当前视窗运行时开关。V3D_RUNTIME_AXIS_DISABLE_KEEP_SPACING 占 bit 11，零值保持已有行为。仅支持 Maya 布局中 W 工具直接鼠标平移的单编辑网格。开着时仍用原生整组位移。关掉后，只有 X 是最高优先临时键且原生 snap_grid 成功时，才在现有平移循环内把每个已选点按本次位移后的世界位置舍入到网格。沿用 transform_snap_object.cc 的四舍五入、transform_snap.cc 的网格步长和精细步长、view3d_snap.cc 的本地/世界空间转换。用世界校正向量回写本地，保留全局单轴和双轴约束，正交轴视图保留深度。不同点可以落在同一位置，不焊接。状态栏仍表示参考点位移。

保留非全局轴约束、修改器、形态键、镜像、软选择、自动合并、局部独显、多物体编辑、数值输入、宏、Shift 挤出、普通执行脚本和其他编辑器的原路径。X 松开或被 C/V/J 接管时按原始坐标重算，既有临时吸附栈、Live、面投影与场景设置不变。只在平移操作器被交互确认后记录实际三轴网格步长，供原生 F9 调整该次操作。隐藏属性不进入下次默认值或普通 EXEC。Repeat Last 沿用原生位移，常规撤销重做由编辑网格快照承担。不增加一次额外吸附命令或撤销。

只考虑原生 Move 左键或中键拖动。多目标吸附、带有效旋转法线、手动编辑吸附源和强制目标走原生。对于调用 INVOKE 并实际驱动同一手势事件的自动化，按真实手势处理。

待验包括开关和双窗、负坐标、轴向正交深度、世界单轴/平面、物体旋转缩放、松键和键间优先级、数值、柔选、取消、撤销及 F9。未编译或实测。
