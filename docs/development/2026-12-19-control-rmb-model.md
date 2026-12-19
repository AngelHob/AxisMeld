# 控制点右键菜单原生结构

Maya 2026 scripts/others/dagMenuProc.mel 的 maskList 按曲线、曲面和晶格选择不同分量。沿用各域对应方向与物体模式入口，具体域由上层决定。面和 UV 仅为不可执行的占位。已存在的重复方向检查使同一次快照只有一个北项、一个南项。

在顶层 internal 列表下可同时提供 context.control_points 径向和 context.control_menu 列表，也可都不提供。现有 companion_roots 决定顶层根个数和旧序列，保持原样，仅在 companion_root / companion_owner 补内部配对。布局沿用 active_companion_root 和递归节点查找。控制点双根不注册为中心按钮候选，也不允许把含双根的 internal 作为中心入口。

只接受直接叶，按完整行 ID、命令后缀、父级及方向匹配。命令允许暂不可用。仅允许 face、uv 为空命令禁用项，列表允许一条 sep。禁止额外子项、参数和指示器，其他位置的 control.* 一律拒绝，命令不进入普通授权表。操作分发侧仍须核对会话、编辑对象及可用性，并用 control_rmb_allows_command 再判定叶。
