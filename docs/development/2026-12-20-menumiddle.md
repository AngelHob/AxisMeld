# 菜单标题中键重用

依据 [Maya 菜单操作](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-E3B08515-DBF6-43CD-8274-91ED4F0D3C3B) 的标题中键重用，入口限 Maya 界面的顶栏标题、三维视图 HEADER 与 TOOL_HEADER 标题，以及普通下拉菜单内的子目录。按钮必须由 layout.menu 生成，声明 axismeld_repeat_menu、axismeld_repeat_token、axismeld_repeat_name，且声明的 MT 与原生菜单注册项完全一致。历史查询和命令授权归 Python，原生不接受任意操作器名。

原生菜单在中键按下时已决定滚动，等待合成 CLICK 会太迟。用按下位置实际命中的菜单按钮接收一次无修饰中键，状态随原按钮活动数据释放。标题借用 WAIT_RELEASE；已有下拉链沿用菜单自身的模态分发，不再创建独立窗口处理器。按下不执行。移动超阈值、离开按钮或修改修饰键即使回来也不能重放。失焦、取消、来源失效或菜单被替换不提交。仅匹配的松开将固定 AXISMELD_OT_repeat_menu 及 identifier、source 的独立副本放到原生 AfterFunc 队列，目录先正常收起，随后在原始上下文执行。

不标记的区域、中键平移、可拖入工具架的命令按钮、方向环、弹出面板、搜索和普通左键保持原逻辑。不保存历史或额外全局状态。
