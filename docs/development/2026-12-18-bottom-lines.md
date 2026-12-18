# Windows → UI Elements 的命令行和帮助行

沿用状态行和工具架的 WORKSPACE_BARS。主菜单与热盒现有 ToggleCommandLine、ToggleHelpLine 复选项通过 display.command_line、display.help_line 调用 screen.axismeld_bar，现有 UI Elements 子菜单也读取同一状态。沿用来源、主窗、布局锁和可编辑检查。不增加快捷键、历史重放或撤销步骤。

工作区 axismeld_hidden_bars 增加 8（COMMAND）和 16（HELP）。当前预设已经保存整型，恢复掩码从 7 扩至 63，包含范围滑块。保留旧三位含义与默认显示，不读写全局状态栏偏好。Blender 兼容布局仍在 draw_statusbar 入口返回。

命令行指底部已有的控制台、搜索命令、信息入口及其分隔线，不执行 MEL。帮助行仅指 AxisMeld 活动工具和悬停按钮说明。原生 uiTemplateInputStatus 的提前报告也依赖 axismeld_active_tool，因此隐藏帮助时仍传空工具字符串，另用布局局部标记阻止悬停说明。变换数值、模态键位、原生鼠标提示、进度、报告和统计保留，原生状态栏区域始终按用户设置绘制。

实测底部命令行和帮助行独立修改相应位，保留其他开关。命令入口收起和恢复已对照截图。变换、临时报告及跨窗口组合归 L03。
