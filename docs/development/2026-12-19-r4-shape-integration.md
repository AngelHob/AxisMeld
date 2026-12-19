# R4 曲线连接和蜡笔转换接线

曲线参数由 `curve_join_entries` 和 `curve_join_options` 提供，蜡笔当前帧转换由 `stroke_convert_entries` 和 `stroke_convert` 提供。`modeling_shapes`、`modeling_common` 与对应操作器模块注册命令。`maya_options` 按菜单行和 Maya 命令名核对正文与选项。连接时不移动和笔刷转 NURBS 仍保留原入口。

窗口脚本沿用 R3 的 cases() 与 api。单个工厂启动的 Maya 工作区可逐项执行。只清理本次构造的 ID 并恢复先前选择。曲线检验连接副本、局部偏移、原件、取消和无效接边。曲面检验两列实际合并与权重。圆角和拟合分别核对几何与两级 U 采样。蜡笔用两层可见、一层隐藏和另一帧，正文与选项分别断言可见层、当前层、开闭、管面、半径、偏移及源数据保护。用例不生成菜单清单，不重复旧正文及压力测试。
