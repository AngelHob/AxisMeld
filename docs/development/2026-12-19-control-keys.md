# 控制点编辑的 F8 和 Alt+D

Maya 2026 的 startup/hotkeySetup.mel 第 285、66 行分别为对象与组件切换及清选。沿用 AxisMeld 现有 selection.toggle_component 和 selection.clear 的实际用户绑定。在 Maya 预设、Maya 布局的三维窗口内容区，Curve 键图涵盖 EDIT_CURVE / EDIT_SURFACE，Lattice 键图对应 EDIT_LATTICE。F8 在编辑态返回物体模式，在对象态复用普通右键的控制顶点或晶格点操作进入编辑，要求单个有效对象。两端共用同一选择范围，不切换编辑目标。Alt+D 走现有 adapter 的 curve/lattice.select_all(DESELECT)，不切模式。两者都由原生操作负责撤销。右键里的扩缩、反选、关联样条、进出模式同样让 Blender 原生操作拥有撤销。

在 mask_return 现有补充分发里跟随主绑定和禁用，不改原物体、网格键图，不替换模式中的原生键。若用户直接改了原生键图，则尊重显式补充项重绑，并避免主绑定变动后残留旧快捷键。触发前核对当前活动编辑对象、视区、插件与合并键图，已有模态操作、重复按键、冲突和其他工作区均放行。保留原 Armature 与 Particle 的退出行为。

H 不扩展。本机 others/toggleVisibilityAndKeepSelection.mel 将组件限定为 filterExpand 34/32/31，恢复依赖 HiddenFacesSet。曲线和曲面保留 Blender 自身 Ctrl+H、Shift+H 与 Alt+H，不新增跨视图控制点隐藏。待验时关注用户禁用和改键、控制点操作中按键、曲面与晶格退出和原生撤销。
