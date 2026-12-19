# 通用操纵器选项

Maya 2026 startup/defaultRunTimeCommands.mel 的 UniversalManipOptions 顺序执行 setToolTo $gXformManip 和 toolPropertyWindow。正文 transform.universal_tool 已激活 Blender 的 builtin.transform，保留原快捷键及正文。新增 transform.universal_tool.options 调用 axismeld.universal_options，模式同正文，无撤销、无重放。菜单工具交接沿用 adapter.is_tool_target 的 W/E/R 选项分支。

先用 property_navigation.menu_panel 检查当前 Maya 预设与工作区的 3D 主区域工具页，再用正文的工具目标解析确认当前模式存在该工具。拒绝分离页、锁定下需要展开侧栏、无活动工具及原生预设，不重排其他工作区或修改原生预设。已激活则跳过切换，否则用 W/E/R 相同的非循环设置器。显示工具页使用既有 show=True 路由，已打开时不关闭，保留原生工具页原有的返回记录及锁定限制。若显示失败且仍处于本次激活的工具，尝试恢复原工具。

展示 Blender 组合操纵器的原生设置，不仿制 Maya 参数。待验顶部与热盒、连续点击、返回原页、锁定与浮窗、无该工具的模式及原生预设。
