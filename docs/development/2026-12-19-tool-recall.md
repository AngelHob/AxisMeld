# 返回最近工具与操纵器快捷键

参考 [Autodesk Maya 工具与操作快捷键](https://help.autodesk.com/cloudhelp/2025/ENU/Maya-KeyboardShortcuts/files/GUID-8370FB55-6BE6-4571-872B-F8291A187EC0.htm)、[2026 快捷键总表](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-30CACC9D-8FBE-4B85-8A8F-C5ADF32DDD4E)、本机 Maya startup/toolbox.mel 和 Blender 的 industry_compatible_data.py。既有工具箱已监听工作区工具变化，G 已走 Screen 的操作历史，S、Shift+W/E/R 已使用 Blender 的关键帧入口。保留这些路径。

- Y 取本窗口、工作区、屏幕和模式对应的最近工具槽。主工具、固定工具箱入口和临时按住的工具保持该槽。只重激活可用的内置工具，不回放参数或网格操作。二维编辑器和没有有效记录的场景沿用原生入口。主窗口及分离视区可从各自来源使用，原生工具仍由工作区共享。
- T 在已选物体有共同的会话默认操纵器时调用现有 Show Manipulator Tool。未指定时保留 Blender 原 T。Ctrl+T 仍为通用变换。
- [Insert](2026-12-19-insert-pivot.md) 和 D 分别使用同一原生操作器的切换与按住属性。快捷键编辑器和冲突检查通过实际属性区分，禁止用键名猜测操作身份。
- [=、Shift+= 和 -](2026-12-19-manipulator-size.md) 作用于本视区的变换操纵器。保留数字键盘缩放、文本输入和其他编辑器。调整键重新绑定时别名一起让出。查看与复位倍率收在原生操纵器弹出面板中，保留标题栏宽度。
- 旧配置优先。用户已有绑定覆盖新增默认键，禁用新绑定时原生后备仍存在。工具交接沿用真实键图与既有确认逻辑。原生模态已有的 Y 轴、T 选项等优先，不能一次按键既修改轴又触发新工具。

未增加工具历史存储、常驻输入监听或工程属性。开发完成后分开记录无历史、切换回来、连续工具、模态轴、键位冲突、子窗口、枢轴退出以及原生布局的结果。
