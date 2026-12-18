# Mesh Tools · Connect 与 Create Polygon

基线 67f3e4a300c。本机 Maya 2026 defaultRunTimeCommands.mel 第 9457 行的 EnterConnectTool 启动 dR_connectTool，区别于第 11489 行的 ConnectComponents。CreatePolygonTool 在第 8897 行进入 polyCreateFacetContext，具有平面构面设置。固定目录保留原槽位及未实现选项，不重复挂接 Edit Mesh 的连接顶点、Poly Build 的 Quad Draw 与 Append。

Connect 限编辑模式单个可编辑、非共享无形态键网格、非独显、纯边选择。预选同一条四边面带上的对边，确认窗口选择等分切线数，提交前重新比对物体、网格、边端和关联面。用原生 mesh.subdivide 分段，保留原边属性处理和一次撤销。允许面带末端相邻面仅有一条选边，其边界也随之分段。拒绝隐藏邻面、非流形、相邻边和断开的选区。不实现 Maya 滑动手柄、挤压和点面模式。

Create Polygon 限正常物体模式 3D 视图；沿过 3D 游标且平行视平面的平面，在当前集合生成独立单面网格。菜单事件不计作轮廓点。复用 Gesture Polyline 的点击、预览和取消，Enter 只提交已点击点，首点闭合也可提交。有限点数及简单轮廓检查后才调用原生创建，不吸附、不打孔、不替换 Poly Build、无残留临时对象。不影响其它手势或设置全局按键。两项均不进最近重放。

[blender-mesh-connect](https://github.com/radcapricorn/blender-mesh-connect) 支持局部切环，未核实可用的明确许可；本机原生细分已能处理所限定的选择。[BB Poly Draw](https://github.com/riouxr/BB-Poly-Draw) 为 GPL-3.0 的完整扩展，包括绘制、吸附和编辑，提交手势不同。两者均不引入，使用本机原有网格及手势代码。

model18 中 Esc 和自交拒绝均无残留，四角后移动光标再 Enter 只创建四点一面。三个点后切换移动工具也能提交，撤销一次回到原场景。四边面上拒绝相邻边，预选对边切两刀得到八点十边三面，撤销一次回到四点四边一面。north02 另由空白处 Shift 加右键向上启动，三点后点首点闭合，只生成一个三角面，不写最近命令。

空选 Shift 加右键上方直接进入同一个创建多边形手势，原七种图元与选项格保留。边模式的连接工具使用同一分段窗，点和面模式不把其他命令当成对边细分。两项使用 mesh.* 命令，均不按持久工具读取工具槽。
