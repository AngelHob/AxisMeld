# R185 已放置切片的 Ctrl+Shift+右键菜单

保留 tools.knife 根、来源视区、松开提交和普通八向菜单。原生 KnifeMenuState.slicing 为真时，从本次快照构建五向菜单。北、东、南分别为仅切割、提取面、删除面，用 Result 的 0、1、2 表示单选。西为 Flip 翻转一侧，西北沿用 Through 穿透。side_available 为假时只允许仅切割和穿透，其余三项灰显并提示单个网格、无隐藏几何及穿透要求。

构建与提交共享同一组候选和启用条件。松开必须命中此次菜单的真实可用节点，核对方向、来源和命令，再清理热盒，沿用 EDBM_knife_menu_apply 重新读取状态并比较，包括新增的 slice_result、flip_side 和 side_available。结果及方向由刀具本次切片保存，菜单不写工作区、快捷键或其他持久设置，不主动执行几何操作。
