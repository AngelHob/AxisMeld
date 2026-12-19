# 贝塞尔菜单与切线手势共用原生约束

Maya 2026 本机 defaultRunTimeCommands.mel 第 8088–8136 行把预设、平滑状态和两侧等长分开。AxisMeld 现有 Shift 右键已区分自动与对齐，主菜单的平滑仍调用自动，解除等长则会意外断开对齐。沿用 [Shift 右键菜单](2026-12-19-bezier-menu-model.md) 与[单次等长](2026-12-18-even-anchor-tangents.md) 的语义。

- 顶部曲线菜单、空格热盒和 Shift 右键使用同一组名称。预设使用自动、自由、矢量，切线平滑和断开分别使用 Blender 对齐和自由控制柄。保留 curve.handle_auto、curve.handle_aligned、curve.handle_vector、curve.handle_free 等全部原生命令及其独立快捷键。
- 等长只改一次，显示“等长一次”。编辑器没有存储持续等长约束，解除等长显示原因并禁用，避免破坏已有手柄方向。旧工具架已保存的解除等长条目仍按原自由控制柄执行，并以真实动作名显示。新绑定不再提供这个误导性的别名。保留手工外观和右键命令。
- 共用已登记的 curve.handle_type_set 和现有编辑器等长操作。改动局限于交互映射和工具架旧键读取，不改曲线算法、控制点结构、参考目录或用户文件。
