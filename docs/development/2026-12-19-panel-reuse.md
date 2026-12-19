# Panels · 复用非线性动画、链接库与工作区管理

- Panel > Time Editor 映射 panel.time_editor，沿用 Windows 的 Nonlinear Animation 对应关系，用现有面板转换切到 NLA_EDITOR，受布局锁、来源校验和原生面板历史限制。3D 视图菜单已有该编辑器，不再新增。Trax 保留原状态。
- Panel > Reference Editor 映射 panel.reference_editor，明确标注链接库独立窗口。调用 file_references 的固定 EDITOR 路径，不覆盖已打开的大纲，不派发其他文件命令。无链接库禁用。3D 视图菜单复用原有顶栏操作器与来源令牌。
- Saved Layouts > Edit Layouts 映射 panel.edit_layouts，打开 AXISMELD_MT_general_workspace 现有工作区菜单，沿用动态列表、保存恢复及操作器各自的确认和权限。明确管理的是工作区，不将 Maya panelConfiguration 实例写入快照，不在新命令中直接切换、保存或重置工作区。

热盒严格检查三个固定 ID、各自直属父菜单与无子项，不扩展 File 权限。链接库和工作区菜单沿用现有松键后回调，来源视图、工作区、窗口、场景、视层或模态状态改变时拒绝。仅在主工作区提供布局管理，已有待恢复任务时不再调出。未修改摄影机、脱离面板及原布局操作。

待验当前面板进出、空库和已链接库、松键和取消、锁定与待恢复工作区、变更行身份或父级后的拒绝。仅开发，验证后置。
