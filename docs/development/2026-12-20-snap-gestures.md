# R577 · 捕获状态行目标和临时按键

- 只在 Maya 3D 视图 WINDOW 开始一次交互时取状态行目标。AxisMeldSnapKeys 的 fallback 默认 None，不占按键栈名额，不把真实释放误判成解除按钮。
- 实际按键优先，末键释放后恢复 fallback。变换与放置共用解析。没有配合的工具保持空 fallback，按原有逻辑处理。
- UI 只认 RNA 中公开的枚举。关闭及无效上下文都返回 None，原生 ToolSettings 不用写入或还原。
