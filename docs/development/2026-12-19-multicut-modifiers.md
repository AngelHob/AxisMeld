# R22 多切割临时步进和暂停吸附的交接

Maya 2026 modelingToolkitPluginInitStrings.mel 的 Multi-Cut 中点、沿边吸附与 Snap Step % 对应本项目 2026-12-19-knife-affordance.md 已实现的边步进。沿用项目的 Ctrl 步进、Shift 临时忽略，不另占 V 或更改首点设置。

industry_compatible_data.py 的 Knife Tool Modal Map 仅 Shift 开关允许其它修饰键。wm_eventmatch 对 Ctrl 松开仍核对 Shift 和 Alt。因此刀具内先按 Ctrl、再按 Shift、先松 Ctrl，步进关闭事件丢失，IGNORE_SNAP_OFF 恢复吸附后仍会量化。反过来在 Shift 暂停期间按 Ctrl 也漏掉步进开启。按住 Alt 导航时先松 Ctrl 同样可能遗漏关闭。

仅在 AxisMeld 刀具已启用边步进、原生键图未匹配的左右 Ctrl 事件中处理。当前模态键图同侧默认开关须仍成对启用且未经用户修改。只在 Shift 暂停期间接收额外按下，松开已开启的步进允许 Shift 和 Alt。复用原 MIDPOINT_ON/OFF 更新路径。原始事件、键图和用户改键不写，避免旧键位差异在左右同名动作间错位。保留原有单布尔开关语义，不增加双侧 Ctrl 同时按住的计数，不拦截导航操作器已消费的事件。

待验：长边非等分位置交错按放左右 Ctrl 与 Shift，按住 Alt 松 Ctrl，Alt 先按时不触发步进，改键及 Blender 预设保持原状，Ctrl+D 后 Q 仍合并撤销。
