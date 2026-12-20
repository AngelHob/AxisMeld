# R617 · 多切割笔画内的历史快捷键

[Autodesk 多切割快捷键](https://help.autodesk.com/cloudhelp/2024/ENU/Maya-Modeling/files/GUID-21E402B5-1ABF-4DD3-A9CE-8B7957F6DF2B.htm)列出 Z / Shift+Z。Blender 已有 Knife Tool Modal Map 的 UNDO 和 Z_AXIS，笔画中 Z 约束深度轴。保留它，Ctrl+Z 撤销，Backspace / Delete 按原规则退点。接入 [笔画历史](2026-12-20-kniferedo.md) 的 REDO。

只在 Maya 预设生成 Knife 模态图时加入默认的 Shift+Z 和 Ctrl+Y，跟随编辑菜单默认 Redo，禁用或重绑时取消这两个别名。Ctrl+Shift+Z 对应 Blender 默认的重做组合。每个按键均让已占用的模态项或其它用户命令优先，不从用户自定义键图复制其它动作。工具状态条只在有可重做记录时显示当前绑定。

状态仅属于一次笔画。自由拖画、切片、穿透、视角改变等无法证明当前落点一致的情况不重放，不退回全局场景。保留切割过程中 Ctrl+D 复制未切物体和确认后的一次撤销。

D-07 / MB-17 待验。连续退空再恢复、改中段点再撤销重做、撤销后另选一点、与原生 Z 轴和 Ctrl+D 并用、旧的自定义按键图。
