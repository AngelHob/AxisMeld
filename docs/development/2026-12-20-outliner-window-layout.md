# R658 大纲 · 显示菜单里的窗口布局

Maya 的 [Outliner 菜单](https://help.autodesk.com/cloudhelp/2025/ENU/Maya-Basics/files/GUID-4B9A9A3A-83C5-445A-95D5-64104BC47406.htm)和安装版 `createOutlinerPanelMenu.mel` 里的 Window Layout 将方向操作放在 Display 下。AxisMeld 在 Maya 视图层大纲的“显示 → 窗口布局”提供上下等分、左右等分。新增“单栏（保留本侧）”只收回当前成对的相邻大纲，当前侧的搜索和展开状态继续使用。

- 走 R655 的三个区域操作，绘制时使用窗口区上下文交给各自 poll 决定可用性。工作区锁、拖放、输入中、全屏或过小的区域不提供有风险的操作。
- Blender 原生任意位置切分、合并、复制到新窗口等仍放在“面板 → 区域选项”。原生大纲、非视图层显示模式和非 Maya 工作区保留原菜单。
- 分栏用两个真实的 Blender 区域，布局会随工程保存。本次会话中的配对关系不会存入工程，重开后可用原生区域合并入口。

待功能开发完成后统一处理 D-07 / RET-19 的双栏、锁定和多页签场景。
