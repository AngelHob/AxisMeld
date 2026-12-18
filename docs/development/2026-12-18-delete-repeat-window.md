# 安全删除后在独立显示范围重放

Maya 配置从 industry_compatible_data.py 的 km_screen 继承 G → screen.repeat_last。Screen 的 repeat_last_exec 从后往前选 REGISTER 且不依赖光标的操作器，WM_operator_repeat_last 设置 OP_IS_REPEAT_LAST 后直接执行。外层 repeat_last_exec 无论内层结果均返回 CANCELLED，因此不能单凭返回码判断是否删除。

1. 私有窗口实际载入 Maya 键位，记录 Screen 的 G 绑定。M91 网格普通视区先真实 DEL 删除上边界 (6,7)，预期只损失 ArtistFACE 106。记录操作器历史及按原生条件筛出的最后一项。
2. 依 ArtistFACE 重新定位 100、101、107、108 并开启左侧独立显示。直接以 BMesh 选择 ArtistPOINT 102 与 110 之间的共边，避免人为添加新的注册操作器。核实最后可重复操作器与安全删除后相同、当前范围外已选数仍为零。两次删除之间不插入撤销点。
3. 默认发送真实 G，另用新目录指定 `--route operator` 直接调用 screen.repeat_last 对照。用 Python profile 钩子只观察删除操作器 execute 的进入和返回，记录来源、is_repeat_last、is_repeat 及确认属性是否非空，结束时移除钩子。必须实际进入重放才判定结果。
4. `--baseline` 要求额外删除 101 和 102，一次撤销只恢复到安全删除后的 13 面。默认候选要求拒绝危险重复，保持选区、几何和范围，一次撤销直接回到 14 面。若结果与预期不同也先保留真实状态和一次撤销记录，不能将未执行判为防护通过。

外部 Python 参数使用 `--blender`、`--fixtures`、`--window-helper` 及独立 `--output`。只覆盖未确认过的安全删除转到新面范围，不包含 AxisMeld Recent 或其他操作器。


## 已确认过的历史命令

`--safe-next` 从另一个方向检查。第一次删除时只显示 0、1、7、8、13 号面，选中 6、7 两端组成的边，仅相邻 6 号面处于范围外。按 Delete 后先验证未变再 Enter 确认。重新建立 0、1、7、8 号面范围后，把目标切换到只关联可见 0、1 号面的共边，按 G 应直接执行。此时旧确认摘要存在，也不应阻碍本次安全操作。一次撤销恢复 13 面。
