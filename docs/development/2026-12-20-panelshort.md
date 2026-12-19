# 当前视区 Alt+4 切换图像空物体

Maya 2026 的 startup/hotkeySetup.mel 第 769、771 行分别为 Alt+1 曲线、Alt+4 图像平面。后者经 namedCommandSetup.mel、defaultRunTimeCommands.mel 的 ToggleImagePlaneOptionCmd 调用 others/createModelPanelMenu.mel 的 toggleImagePlaneOption，作用于当前模型面板。2026-12-19-curve-display-key 已实现 Alt+1，沿用原有 CURVE 类型范围，不含 SURF 和毛发。

本次仅给 display.viewport_image_planes 增加主键盘 Alt+4。复用 Show → Viewport 的 IMAGE_PLANES、image_filter_available 和 axismeld_show_image_empties，限 Maya 工作区及 Maya 预设，空物体总开关须开启。不自动开启总开关，不改变其他空物体、相机背景、网格、可选性、渲染或其他视图。仅映射 Blender 图像空物体。

与 Alt+1、Alt+2 一样由 modeling_registry.keymap_targets 按现有 ALL 模式接入 Object Mode、Mesh、Curve（含 Surface）、Lattice。保留普通 4、数字小键盘、雕刻和其他编辑器的原行为。profiles 的 _PANEL_DEFAULTS 将该项纳入隐式让位，已有个人占键、显式改键、禁用及冲突处理沿用原规则，不改配置文件。后续关注两次切换、同视区菜单勾选、另一视区与同场景普通空物体、总开关关闭和旧配置占键。
