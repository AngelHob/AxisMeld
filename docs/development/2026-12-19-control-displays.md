# 单视区曲面控制点和晶格点 · 2026-12-19

## 映射

本机 Maya 2026 defaultRunTimeCommands.mel 中 ToggleCVs 对应 toggle -controlVertex，ToggleLatticePoints 对应 toggle -latticePoint。接入 Display → NURBS 的 Surface Control Points 和 Display → Animation 的 Lattice Points，限传统 Surface 或 Lattice 编辑态。ToggleHulls 继续单独管曲面笼线。普通曲线、相机、网格、对象模式均不参与。

selectiveCvsDisplay.mel 的 ShowSurfaceCVs 关闭选中曲面的选择性显示，依赖此前的局部隐藏。此处不改变任何点隐藏标记，保留原灰项。编辑点和曲面参数原点各有独立含义，不能用控制点或物体原点代替。

## 显示和选择

使用 View3D.runtime.flag 中两个默认零的隐藏位，独立于存盘的叠加层和笼线开关。RNA 正向读写，每视区在同一菜单取消勾选或重新勾选。已关闭时即便总叠加层关闭也允许重新勾选，恢复后仍尊重总开关。重开文件不保留隐藏位。仅在 AxisMeld Maya 预设和主工作区生效，切换到原生布局或键位立即绕过这两个标志。

绘制和鼠标选择共用编辑器判定。只跳过原生点批次，保留线和表面。点选、框选、套索、刷选在已有选择预清空前跳过，曲面关联选择和最短路拾取也排除不可见控制点。已有选区、全选及键盘编辑、工具、数据隐藏、对象级选择不变。不会为显示切换编辑模式或打开总叠加层。

待集中验收双视区分别开关，切 Blender 预设和切回，笼线及选中标记独立，鼠标操作不误选或清空，菜单和热盒勾选一致，旧工程初次打开点可见。本阶段只准备源码。
