# Shift+G · 在指针处重复创建网格基本体

Maya 2026 hotkeySetup.mel 第 397 行和 defaultRunTimeCommands.mel 第 21433–21437 行把 Shift+G 交给 RepeatLastActionAtMousePosition。用 [autoPlace](https://help.autodesk.com/cloudhelp/2025/ENU/Maya-Tech-Docs/CommandsPython/autoPlace.html) 确定落点后重复命令并移动。Blender 的 Shift+G 在其他模式或预设仍有用途，普通 G 也有原生的 screen.repeat_last。只在 Maya 预设下的三维视区物体模式补这一组合，保留原输入、改键和冲突让行。

使用 Blender 的 context.active_operator 读取最近一次有撤销记录的操作。只接受已知的原生网格基本体，直接向同一创建操作器提供已记录的尺寸和朝向，替换 location，仍在物体模式创建。没有合格记录时不向更早的记录回溯。绝不先运行任意上次操作再移动选中物体。Blender 原生创建持有单步撤销，无自动复制、切模式、改光标、重放脚本或二次移动。

优先读取本视区的 Make Live 目标，要求仍为可见的静态网格，以原生射线投射在它上面，未命中不创建。无目标时按世界地面投射，贴近水平的正交前/侧视图沿对应世界原点平面落点。拒绝视区外、遮罩、投射退化、镜头裁切外、局部视图、不可编辑集合、隐藏和禁拾取的网格。已有交互工具会话和快捷键前缀不得被打断。

后续 MB-17 / D-07 关注旋转缩放的立方体、平面和圆锥，连续重复与逐步撤销，正交与透视、Make Live 命中和移开、不支持的最近命令、插件同键和普通布局。
