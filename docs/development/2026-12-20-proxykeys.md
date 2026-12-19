# R277 独立平滑代理组合键

本机 Maya 2026 startup/hotkeySetup.mel 第 707–709 行的 Ctrl 加反引号、波浪号、Ctrl 加波浪号对应 SmoothingDisplayToggle、SmoothingDisplayShowBoth、SmoothProxy。沿用 Blender ACCENT_GRAVE 加 Ctrl、Shift、Ctrl+Shift 三组按下事件。当前 Industry Compatible 的 Object Non-modal 裸键承担 object.transfer_mode，AxisMeld 在它前面处理按住微调及中键拖动。三组组合键只在 Maya 物体模式的 3D 窗口处理，不改裸键、鼠标键修饰、释放或失焦清理。

- Ctrl 切换本会话原件与配对线框预览，Shift 同时显示两者。沿用当前场景、视层、单选、来源身份和已登记代理签名。
- Ctrl+Shift 采用 mesh.smooth_proxy.options。原菜单正文 mesh.smooth_proxy 直接执行 CREATE，保持不变。键盘走同一操作器的 CREATE_OPTIONS，沿用网格预算、目标复核、确认、失败清理和原生撤销。取消不写入。普通数字预览、Page Up/Down 和独立代理互不替代。
- 复用 interaction_key_free 的合并键图冲突检查及现有按键分派的模态门控。仅对三个命令的反引号组合增加保护，保留用户此前设为其他按键或鼠标的旧配置。与现有默认键冲突时隐式绑定让位。仅允许带 Ctrl 或 Shift 的对应组合进入配置，不扩大其他命令的键型。无新操作器或常驻 UI。
