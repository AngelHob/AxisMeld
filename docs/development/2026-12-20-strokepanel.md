# 蜡笔绘画工具

Maya 2026 的 `startup/defaultRunTimeCommands.mel` 将 PaintEffectsWindow 指向 dynPaintScriptedPanel，`paintEffects/dynPaintMenus.mel` 提供专用绘画菜单。Windows → Modeling Editors 与 Panels → Panel 的 Paint Effects 共用 `window.stroke_paint`。Blender 对应范围明确为已有蜡笔对象的绘画工具，不替换当前编辑器，不引入 Maya 画布、特效笔刷或网格纹理绘制。

- 复用 `window_ghost` 的视区浮面板与 `generate_draw` 的绘制条件、画笔识别和可写图层判断。限活动且选中可见的单用户本地蜡笔，允许物体和绘制模式。图层隐藏或锁定时仍允许打开面板选择其他图层。绘画工具按钮按物体、数据、模式、图层和视区复核，显式操作才切换，退出绘制不受当前图层锁定限制。
- 图层和材质使用 Blender 自带弹层，绘制时显示固定材质状态、资产库及当前工具的原生画笔设置。不为展示创建空图层、材质、笔画或画笔，不自动换成默认铅笔。仅显式进入绘制时由原生 `grease_pencil.paintmode_toggle` 初始化必要画笔和调色板，并沿用 `paint_return` 交接。
- 打开面板本身无写入。RNA 控件与原生模式命令各自使用 Blender 既有更新和撤销路径。
