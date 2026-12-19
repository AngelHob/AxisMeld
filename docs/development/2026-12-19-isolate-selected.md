# Shift+I 按选区独立显示

Maya 2026 的 startup/defaultRunTimeCommands.mel 中 SelectIsolate 按当前选择是否为空决定开启或关闭。others/createModelPanelMenu.mel 的 enableIsolateSelect 按面板的自动加载策略处理。AxisMeld 将此命令与 Ctrl+1 的无条件切换分开，保留 Ctrl+1 的空视区能力。

* 仅在 Maya 布局和键位的来源三维窗口执行。普通视区空选消费按键，不申请 Local View 位。物体首次进入沿用 Ctrl+1 的原生参数，不重新取景。当前层只有视区不可见的选择时拒绝创建空视图。
* 物体重载使用 axismeld.isolate_members 的 LOAD，包含大纲中选中的当前层物体，沿用现有历史、书签检查和自动加载规则。仅接受当前窗口、场景和视图层仍有效且明确设置了新物体加载策略的会话，包括明确关闭策略的情况。普通 Blender Local View 或切模式后无法确认归属时保留原状。
* 编辑仅支持原生面独显可用的单网格纯面模式。按 BMesh 顺序读取实际选面，调用与书签相同的 axismeld_restore_faces。已有局部视图须具备有效面蒙版，外层整物体书签沿用 changing_faces，面书签随会话更新失效。原生拒绝附加成员、失效拓扑等情况时不退出重进，不降级为整物体独显。
* 只有明确空选且范围有效才关闭，沿用不重构取景的 localview。无隐藏、选择、工具设置和书签目录写入。不另设撤销步、处理器或快捷键。公共键盘层负责保留用户改键及原生预设，已接管的事件不向下重放。

待集中验收双视区、自动加载开关、书签后重载、空选连续按键、跨场景失效和普通 Local View。开发阶段未运行。
