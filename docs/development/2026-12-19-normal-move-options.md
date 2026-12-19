# 修改 > 变换工具 > 沿法线移动选项

Maya 2026 的 startup/defaultRunTimeCommands.mel 用 MoveNormalToolOptions 切换到 $gMoveNormal 并打开 toolPropertyWindow。保留现有 transform.shrink_fatten 交互正文。在旁边用 transform.shrink_fatten.options 提供一次确认的原生数值操作，不模拟持久工具或 U/V 切向操纵器。

沿用 transform_components 的单网格编辑安全范围，允许相连的选中组件。以网格局部坐标给出有符号距离，正值顺法线。原生 transform_convert_mesh.cc 在面模式优先取相邻选中面的法线，其他模式使用顶点法线。均匀厚度用原生 use_even_offset 的壳因子近似补偿夹角，不保证世界距离、无穿插或自动生成厚度。共用顶点只移动一次，相邻面的形状可随之改变。

菜单轮询不扫描网格。打开与确认时核对来源视区、对象、网格、纯选择域、选中元素与顶点位置，拒绝局部视图、隐藏邻接、孤立点、无效法线、残余选点、面属性校正、自动合并、镜像、柔选择、共享数据、形态键和修改器。确认后仅调用一次原生 EXEC，关闭吸附、镜像和比例影响，外层负责单步撤销。取消、失效或零距离不写。待验不同域、相邻选面、负距离、均匀厚度、弹窗期间选区变化、撤销与正文不变。
