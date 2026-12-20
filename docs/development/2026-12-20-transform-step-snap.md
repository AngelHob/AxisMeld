# R610 · W / E / R 的独立步进吸附

按本机 Maya 2026 脚本 others/manipMoveProperties.mel、manipRotateProperties.mel、manipScaleProperties.mel 的模式和 [移动工具](https://help.autodesk.com/cloudhelp/ENU/MayaCRE-Basics/files/GUID-9BCE8B23-6DA6-4C7F-B897-7E25D6E8A865.htm)、[旋转工具](https://help.autodesk.com/cloudhelp/2025/ENU/Maya-Basics/files/GUID-C2D0F80C-812B-465D-A634-DB6ECFABFCB3.htm)、[缩放工具](https://help.autodesk.com/cloudhelp/2027/ENU/Maya-Basics/files/GUID-487B6A23-E135-45E2-94F1-B0D59D6B6F33.htm) 的相对步进概念。Blender 已提供原生增量、数值输入、约束和变换回写。只在输入量化前使用视区参数，保留原本的场景吸附与调整上一步。

## 范围与取舍

- 每个视区三种工具分别保留开关、最后的参考方式和正步距。默认关闭。缺省值为 1 个场景长度单位、15 度、0.1 倍，以后可直接输入。移动距离存内部长度，旋转存弧度，缩放的相对步距以 1 为基点，使 0.3 步长第一次放大到 1.3，无位移时不跳到 0.9。
- 物体或网格编辑中的交互 W/E/R 与同类 Shift 手柄拖动。独立轴心、模拟器、快捷数值、非三维编辑器、已有强制吸附、特殊滑移、宏、重放、非 Maya 界面不接管。目标吸附与 Live 先于常驻步进，按住的临时键沿用当前顺序，投影中心优先级不变。按 Ctrl 仍能临时反转。
- W 相对量化位移，绝对量化有效坐标轴的目标中心。E/R 的绝对通道仅处理当前已有可证明的单物体、单本地轴情形。若姿态或多目标没有单一通道，则以相同步距按相对量处理，保留原变换空间。数字、取消、负值限制与撤销仍由原生变换管理。
- [R270 的分析](2026-12-20-relativesnap.md) 指出场景目标没有统一的绝对/相对含义。现在只有使用过独立步进的工具才用它的明确参考方式。J 临时反转开关，Shift+J 还反转相对/绝对，松开恢复。首个 J 按下锁定该次组合，连发不改模式，Shift+J 不再把步距额外缩成精调值。未配置时保留旧 J 和用户映射。

D-07 / MB-17 待验。含四种开关/参考组合、释放顺序、0.3 倍率、角度单位、轴向自由切换、显式数字、滚动、临时吸附覆盖、变换类型切换和两个窗口。
