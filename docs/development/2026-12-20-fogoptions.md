# R370 硬件雾选项

Maya 2026 的 `scripts/others/hwFogOptions.mel` 在 hwFogUpdateLinearControls 中按衰减模式切换起止距离和密度，hwFogOptionsOptions 分开编辑颜色和 Alpha。当前视区只支持片元深度，弹窗显示该范围，不提供无效的逐顶点选项。

- `view.hardware_fog` 反映当前 SpaceView3D 的启用状态。仅 Maya 布局和键图、活动 3D 视区、实体着色可开启和编辑。已开启但暂时切走实体着色时，正文仍可关闭。多个分区共用一个 SpaceView3D 时共用其雾设置。
- `view.hardware_fog.options` 打开原生确认弹窗。未开启时也能编辑，勾选启用才开雾。线性使用起止距离，指数和指数平方使用密度，保留停用模式的参数。恢复默认只重填弹窗，含默认关闭，仍可继续编辑。取消不写回。
- 沿用 panel_views 的 menubar_runtime 来源令牌，确认时回原窗口与区域，复核工作区、视区、着色、所有雾参数与可写性。只写有差异的视区属性，启用位最后应用，异常恢复原值。不改场景 World、相机、渲染和用户偏好。
