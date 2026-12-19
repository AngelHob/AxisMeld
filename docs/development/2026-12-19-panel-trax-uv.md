# Panels · Trax 与 UV 编辑器

基线 126a8b4a214。默认 3D 面板组已从 space_axismeld_layout._GROUPS 提供 UV 与非线性动画，Windows 的 editor.uv、editor.nla 则另开窗口。热盒的 maya.pane.panels.panel.trax_editor、uv_editor 仍是两个未绑定的固定叶项。保留全部现有入口与位置，不再追加面板按钮。

- Trax Editor（非线性动画）与原 Time Editor 共享 Blender NLA_EDITOR。显示同一原生轨道和片段，不转换 Maya 数据，也不模拟两个独立编辑器。
- UV Editor 直接使用 area.ui_type = 'UV'，显示 IMAGE_EDITOR 的 UV 子模式。热盒遇到本区历史已有其他模式的图像编辑器时禁用，避免把原有图像、绘画或渲染结果页改作 UV。已有 UV 页仅复用，保留图像和固定状态。无选中网格仍允许查看，不进编辑模式，不写贴图或几何。保留原生面板菜单明确切换子模式的能力。

沿用 viewport_actions.PANEL_ROWS 和 PANEL_EDITOR_LABELS，Python 快照及原生解析只接受对应 ID、直属父项与空子列表。热盒调用 dock.hotbox_change_panel，在松键后复核源窗口、工作区、区域、布局锁和预期历史页。切换、返回均用现有 change_panel，取消或来源失效不动其他页签及浮窗。没有其他尚灰且能直接等义对应的面板。

待验两条路径的区域身份、历史返回、锁定和已有非 UV 图像页保护，真实鼠标取消与跨窗焦点由独立交互验收覆盖。

合并时复核到 Panels 的 Time Editor 和 Trax Editor 同样对应一个 NLA 区域。两项同时存在、命令与原父项一致时，在运行时合为“Time / Trax（非线性动画）”。Windows 的对应行另开窗口，保留两处的功能区别。原行 ID、位置和单独派发照旧。
