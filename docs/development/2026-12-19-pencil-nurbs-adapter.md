# R67 · 将 Grease Pencil 笔画转换为可编辑 NURBS 管面

Maya 2026 [转换流程](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-EFD71EDB-35BA-49B5-B742-6CF36A9B1B5C)及[转换选项](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-552A2ED3-172D-4476-A689-B711B25EFD8A)用于确定 Modify > Convert 入口。保留现有笔画转网格与曲线。这里的输入为 Blender Grease Pencil，不承诺还原 Maya 笔刷、动画或笔触材质。

- 原生曲面控制点和现有写入器足够表达分段直线与圆形截面。参考 [Sverchok 的路径扫掠节点](https://github.com/nortikin/sverchok/blob/master/docs/nodes/surface/nurbs_sweep.rst)与 [nijiGPen](https://github.com/chsh2/nijiGPen) 的适用范围。单次转换不引入整套节点和绘图插件。
- 共用 stroke_convert 的活动层、帧与可见性规则。接受一条静态开放折线，沿用现有的截面方向传递与 surface_loft 写入。半径采用显式固定值，转弯以相邻切向平分面斜接。急折、退化段以及会穿过相邻斜接的半径在生成前拒绝，不对远处自交作保证。
- 选择源对象，另建本地 Surface 副本，保留原对象及其图层。独立选项框和普通命令共用同一计算。继续默认排除复制结果的渲染，避免和原笔画重叠。

待验只列入 R67，无整包或格式兼容任务。
