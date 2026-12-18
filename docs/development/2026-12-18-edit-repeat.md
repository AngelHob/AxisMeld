# 热盒 Edit → Repeat

本机 Maya 2026 的 hotkeySetup.mel 396–397 行和 defaultRunTimeCommands.mel 981–994 行分别将 G 对应 repeatLast、最近命令对应 recentCmdWin。Shift+G 带鼠标位置，另有语义。AxisMeld 的 runtime.py 读取 industry_compatible_data.py，G 已绑定 screen.repeat_last。保留所有键位。

热盒注册表已有 edit.repeat_native，位于 Blender 扩展分组。仅在热盒 convert 命中 common.edit 下的 maya.common.edit.repeat 和 RepeatLast 时将其移到原灰行。复用稳定 ID m3.edit.repeat_native 和 used_commands 去重，保留 M3 poll、原生上下文、重放防护和 replayable=False。screen_ops.cc 的 repeat_last_exec 查找最后一个不依赖光标的已注册操作，调用后仍返回 CANCELLED。不要据此二次执行或报告成功。验证应使用无害的可撤销动作，观察实际变更次数和撤销，不以返回码判定。调整上次操作、撤销重做、热盒最近列表均保持分离。

顶栏保留原生 Repeat 和 Adjust Last Operation，扩展分组中重复的两行只在生成可见菜单时省略。旧 ID 和目录对象保留在 _NODES、工具架许可和动作映射内，旧页无需迁移。原生按钮不增加 RNA 参数。仅在这两个菜单按钮上写入固定 UI 上下文，由工具架事件同时核实上下文名和原生操作器名后使用旧按钮 ID。中键拖入和 Ctrl 加 Shift 点击沿用原有投放流程，不接受任意上下文字符串作为命令。原生 Blender 菜单无此上下文。保留 G、工具架、最近列表和原生历史。

开发窗口 switch10 重复创建确实多了一个物体，但一次撤销没有回到重复前。screen.repeat_last 本身不拥有撤销步骤。WM_operator_call_py 在 is_undo 为 false 时会增加 op_undo_depth，嵌套操作无法按原逻辑记账。常规重复和 Shift+D 的外层命令以及内部 screen.repeat_last 都允许被重复的原生操作自行记账。不手动推栈，不给外层操作器增加 UNDO，不伪造成功。原始 G 键继续走原生路径。

merged01 的截图显示历史子菜单从 x=357 开始，测试在 x=340 按中键，实际位置是父菜单。崩溃记录显示 handle_menus_recursive 在子菜单将事件退回父级时仍通过旧按钮读取已释放的 active。在 handle_menu_return_submenu 之后、继续处理原事件之前重新获取当前活跃按钮。正常结束和不需要转发的事件保持原路径。工具架原生按钮若无操作参数则没有源下标。

switch12 验证重复创建只增加一个物体、一步撤销回到上次结果。原生复制位移后按 Shift+D 生成下一份，再撤销回上份。merged02 沿用 merged01 的父菜单中键轨迹，确认无崩溃且不向工具架写入。Ctrl 加 Shift 点击重复、中键拖入调整上一步操作均保留旧键，读回临时配置核对按钮顺序，场景物体数不变。保留首次中断和修复记录，未上传崩溃文件。

FrameSelected 在 Maya 运行 fitPanel -selected，包含子级。原生 view3d.view_selected 只按已选对象取范围，缺少等义开关。保留原行，避免临时改选。
