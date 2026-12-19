# 软选择颜色反馈的可用条件

Q、W、E、R 的选择子环共用 selection.soft_color。Maya commonSelectOptionsPopup.mel 的 Color Feedback 是独立勾选项。AxisMeld 在移动、旋转或缩放时画出软选择权重点，不改顶点色。半径已有原生 VIEW3D_PT_proportional_edit 的 proportional_distance，与 B 手势的 proportional_size 指向同一字段，无需第二个控件。

现有单一提示无法解释普通实体网格在关闭叠加层、进入局部视图、打开透显或网格对称后为何不能开启。已勾选的视图仍可关闭，旧提示却继续描述正常效果。保留 transform_constraints.cc 的 axismeld_soft_colors_supported 为唯一准入判断。仅当原生拒绝时，从当前视区和编辑对象读出第一个明确障碍。对求值网格、透明度等无法直接确定的情形给出通用要求，不遍历材质或顶点，不切换任何设置。已开启但暂停时保留勾选，提示可以关闭。

四环共用一次快照内的判定，真实操作仍在执行前独立检查。静态英文句子交由现有 TIP_ 和中文词表，沿用原键位、开关、方向和原生颜色绘制。候选用例在单个编辑立方体上切换叠加层与透显，检查四处同一原因、暂停、关闭及拒绝重新启用。图形与编译留给集中验收。
