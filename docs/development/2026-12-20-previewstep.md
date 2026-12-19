# R274 主视区已有平滑预览逐级调整

本机 Maya 2026 startup/hotkeySetup.mel 712–713 将 Page Up、Page Down 绑定到 SmoothingLevelIncrease、SmoothingLevelDecrease。startup/defaultRunTimeCommands.mel 5847–5857 调用 others/changeSmoothingLevel.mel。普通多边形的 changeSmoothingLevelPoly 116–128 逐级调整 smoothLevel 0–4，连接代理和传统细分另走专用分支。

AxisMeld 的数字 2/3 经 smooth_display._switch 建立或重新启用单一视区 SUBSURF，1 停用但不删除。subdiv_smoothness 已通过同一 _target 识别本会话签发的精确状态，包含同一路径生成的独立细分笼。本次为这个既有操作器增加相对步长，仅在现成目标上按控制笼 0、粗 1、中 2、精 3 步进。0 只关闭视区显示，重新向上从 1 开始。不更改控制笼样式、渲染级别、源几何和设置。影响该物体所在各视区，可撤销。沿用现有角点预算、简化限制和独占场景保护。独立 smooth_proxy 使用成对物体、节点和另一套严格签名，不接管它或用户修改器。不自动创建预览，不扩展第 4 级。

两个 M3 命令使用 interaction_keys.MODELING 和 STRICT_FALLBACKS，不加入数字键的屏蔽清单。仅 Maya 主视区物体或编辑网格模式，空闲工具也可用。沿用已合并键图的冲突让位、个人改键、禁用、模态和长按重复保护。无已有兼容预览、超出级别或超预算时不改变物体。未命中可用操作时按原分发返回 PASS_THROUGH。保留 Ctrl 翻页、变换比例编辑半径、雕刻、曲线和其它编辑器原生键。
