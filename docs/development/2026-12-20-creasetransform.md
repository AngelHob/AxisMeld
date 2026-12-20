# 折痕工具的原生变换

沿用 creasegesture.md。仅 transform.edge_crease 和 transform.vert_crease 增加显式选项 axismeld_crease_mode（默认 NATIVE）与 axismeld_extend_selection（默认关闭）。两者不作为下次普通命令的默认值。由折痕工具传入 ABSOLUTE 或 RELATIVE 和 release_confirm。原生命令和倒角权重仍使用原来的弹簧输入及计算。

- 在 create_trans_data 前记录本次模式和扩展请求。工具仍要求本地可见的单编辑网格，局部与独显不接入。扩展只在边域从已选可见边两端沿正折痕可见边广度遍历，遇隐藏点或隐藏边停止。每个顶点至多展开一次，不写 BM_ELEM_SELECT 和历史。没有旧边折痕层时没有额外传播。所有参与项使用原生 TransData 的 val、ival。
- 仅这两种模式用 INPUT_HORIZONTAL_RATIO。横移半个区域宽对应 1，保留原生精调、步进、数值输入和松开确认。绝对从全部有效参与项的平均初值出发，数值键直接指定目标；相对从零出发，数值键指定各自增量。首个有效输入前不统一不同的折痕值，无有效输入确认走取消。范围为绝对 0 到 1，相对 -1 到 1，最终各项限于 0 到 1。
- values_final 保存最终目标或有符号增量，非模态重放直接使用，不再叠加平均值、吸附或鼠标位移。取消按原生恢复初值后移除仅此次新建的折痕层。无额外操作器、选择写入或撤销。
