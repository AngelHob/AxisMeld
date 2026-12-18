# 通过命令在当前键图查找快捷键

Maya 2026 hotkeyEditorWindow.mel 把编辑器交给原生 hotkeyEditorPanel。AxisMeld 的可视键盘已有精确按键、修饰键、范围和按下/松开提示，runtime.current_diagnostics 也已提供潜在冲突信息。缺口在名称搜索。移动工具的 keymap item 只给出 axismeld.command，显示标签 Move Tool，实际身份 transform.move 在 properties.command，Maya 命令 MoveTool 在 CORE_BINDINGS。原过滤器无法按后两种标识找到用户重新绑定后的条目。

沿用 Keymap 的名称搜索，AxisMeld 预设补充不区分大小写的注册命令 ID、Maya 命令名、英文标签与项目中文翻译。只认 command_operator 对应的注册动作或明确声明的 HELD_GESTURES。Maya 名称只取显式映射和无歧义的建模命令，排除禁用映射，不执行命令或用户脚本。可视键盘悬停附带命令 ID。名称栏保留原搜索并提示示例。

只缓存静态命令别名，不缓存 RNA、默认按键或执行结果。始终读取合并后的活动键图，保留不同模式、禁用行、按下与松开以及原生编辑和恢复。键图显示分组只表示候选上下文，不保证操作器 poll 成功或在模态手势中优先。其他预设、按键筛选、个人配置和快捷键行为不变。
