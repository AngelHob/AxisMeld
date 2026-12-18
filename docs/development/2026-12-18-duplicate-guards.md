# Ctrl+D 交接的输入边界

run01 在三次落刀后直接 Ctrl+D，模态仍为 Knife 且未复制。control01 显式 Q 后通过。这里依赖同一份 axismeld_knife_duplicate_handoff.py 的几何真值、记录与窗口夹具，另建三个单独进程的可选场景。每次仅执行一项。

- empty 清空三角面及全部下层选择。在预览中按 Ctrl+D 后刀具、选择与拓扑均不能变化。menubar_runtime.py 的 available 与 is_tool_target 用现场捕获视窗检查空选禁用，以及失效令牌拒绝。只核菜单资格，不替代真实菜单点击。
- override 保留三角面选择，在 Mesh 层停用原始 Ctrl+D 后将 Ctrl+D 设为 mesh.select_all（用户增量键表重建时会把新项放在末尾）。wm_event_system.cc 的 wm_tool_binding 应按实际生效项判断，不得按键码强制交接。和 empty 一样再 Q 确认三次落点完整，Ctrl+Z 回到操作前。随后空闲时再按 Ctrl+D 应全选，排除覆盖根本未生效的假通过。
- move 沿用 axismeld_tool_handoff_events.py 中的临时 F15 启动真实 translate，Y、1 将三角面沿 Y 平移 1，四边面不动。普通数字输入不触及 transform_ops.cc 对完整表达式与鼠标拖动的保护。Ctrl+D 后仅产生一个独立整物体副本，原物体仍编辑，选区不变。依次撤销复制、移动，再依次重做，逐次比对实际状态。

在 Windows 用 python -I -B -X utf8 axismeld_duplicate_guards.py --case empty --blender <exe> --output <新目录> --fixtures <仓库 tests/python> --driver <原 axismeld_knife_duplicate_handoff.py>。驱动也可放在同目录。复用隔离用户目录及私有桌面，记录脚本与宿主摘要、每阶段状态、进程退出和前台监控。只用本次临时键位，不保存偏好。离线检查无法验证实际事件优先级。

## 当前工具的自定义模态键

另设两个独立的新用户配置。modal 新增一条多切割的 Ctrl+D 取消，remap 把原生 Esc 取消改绑 Ctrl+D。读取用户实际生效的模态键、用户修改标志和编辑网格中仍可用的复制，再画折线。第一次 Ctrl+D 应按明确的当前工具绑定放弃切割，不创建物体；离开模态后再次按键才复制未切网格。这样区分普通 Mesh 键表被覆盖与模态工具内部重绑。没有改动过的原生模态键继续执行各工具已有规则。

### 已复现的面板内优先级冲突

在即时动作可以交接后，modal02 的自定义取消已匹配（ID -27，用户新增、用户修改均为真），Ctrl+D 依然提交多切割并生成副本。修改 wm_event_tool_handoff 的键盘交接判定。在活动模态键表完成事件匹配和可用性判断之后，若命中用户新增或用户改过的模态绑定，把事件留给当前操作器。鼠标显式选择菜单、相机导航、普通原生默认键、无效和已禁用的映射沿用原规则。保留即时编辑之间的原生分步撤销，禁止根据 Ctrl 或 D 字面值猜测。


## 开发版 29 的历史对照

首次测试曾因驱动向 new_modal 传了不支持的 head 关键字而中断，修正后 modal02 才取得修改前的有效失败证据。开发版 29 的 modal29（ID -27）和 remap29（ID 1）按键均先取消切割，原对象维持 7 点 7 边 2 面，第二次按键仅开始整物体复制。direct29 的旧版默认键会提前完成多切割，仅作为已替换行为的样本。交付以[刀具内复制](2026-12-18-knife-duplicate-handoff.md)为准。单独控制组 empty01、override01、move01 覆盖无选择、普通 Mesh 键表覆盖与变换接管。测试只写私有配置，不改实际用户热键。
