# Mesh Tools 的活动形态键工具

基线 126a8b4a214。Maya 2026 的 startup/PolygonsBuildToolsMenu.mel 361–401 将这四行列入 Shape Authoring，defaultRunTimeCommands.mel 10732–10795 的选项格先激活对应工具再显示属性。参照 [Sculpt Target Tools](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-E8B40C4F-9AFD-49C4-B1BC-E2B13A75D730.htm)。现有 14 项 Blender 雕刻笔刷与常用 Mesh Tools 已有同源选项入口。新增两对专用 M3 标识，复用原调用参数、工具设置与来源保护，不把目标工具加入普通物体转雕刻的白名单。

* Smooth Target 只在雕刻模式、当前本地单用户网格仅由一个相对 Basis 的非基形以完整值显示时可用，不写滑块或固定状态。排除锁定、遮罩组、修改器、动画、动态拓扑和相对依赖。Blender sculpt.cc 的 ShapeKeyData 同步写入依赖键，因此必须排除其他引用当前键的形态键。正文激活原生 Smooth，选项另显示 Tool Settings。激活不自动落笔，后续手动切键仍适用 Blender 的原生行为。
* Mask Target 限物体模式，用已有 deform.paint_blend_shape 的独立顶点组遮罩与确认框，选项确认后打开 Tool Settings。绘制 0 隐去变形、1 完整显示，保留真实 Blender 权重画笔手势。按已有策略仅接显式指派、未锁定且不与其它形态键共用的组，不自动创建。提示保留原入口对组其他用途的警告。
* 不以多级细分位移擦除、通用雕刻遮罩或纹理克隆替代 Erase/Clone Target。Amplify 等仍遵循既有 sculpt-followup 取舍。

待验为 R3 私有窗口中的两个独立选项流程。覆盖错误上下文、相对依赖、锁定、取消、激活工具与原数据保护，不修改首选项或模拟笔划。
