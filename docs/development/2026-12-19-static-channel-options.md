# 删除静态变换通道选项

Maya 2026 的 others/performDeleteStaticChannels.mel 在 378–406 行按 Use Channel Box 获取 channelBoxSyntax，缺少可用行时警告。只接 DeleteStaticChannelsOptions，保留正文工作流、默认范围和确认。驱动、层级、形状、控制点与全场删除仍不可用。

复用当前 3D 视区的 dock._channel_token、_channel_view 和 channel_actions.fields。以可见高亮行的 RNA 路径和分量与所选物体的安全候选相交，不跨视图借用行号，不将四元数下标复用到欧拉。启用时若无匹配，阻止提交，绝不放宽。关闭时仍按原有安全范围。

热盒松键、弹窗确认复核源、选择、当前帧、动作、曲线和通道盒过滤与高亮快照。弹窗只存纯数据，切范围清掉旧确认并同步显示物体、轴、通道与将移除的空组，预览按页展示。确认时重算交集，只把最后一批精确匹配的候选交给原有 clear，一次撤销。原位选项的父行、RTC、选项 ID 和命令在 Python 与 C++ 分别约束。

待统一验收时用两物体同组的恒定位置 X、Y，只高亮 X 并观察 Y 和组保留。切换范围、清空行、打开后更改来源均不得沿用旧确认。
