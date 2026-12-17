# 姿态模式空格与集合入口窗口验收

在隔离 Windows 桌面串行执行 python -B tests/python/axismeld_pose_hotbox.py --blender <候选> --output <新目录>。仅使用候选脚本及现有 axismeld_hotbox_geometry_fixture 坐标算法。禁止联网、自动执行和写入个人配置。输出 events.log、截图和 result.json。每条路径使用真实窗口事件，不直接调用热盒的执行函数。

1. 双骨架一起处于姿态模式，保留同名骨的独立选择和原生集。短按 Space 启动、再短按停止。用 animation_playback_pre 和 post 回调核对精确次序，排除重复切换。长按检查主热盒 modal、截图和无播放，Esc 后松键不得改动选择、集合、工具和历史。
2. 长按 Space 按实际快照标题和菜单几何逐层进入窗口 → 关系编辑器 → 集合。要求观察到一次固定命令派发及 Sets 页签，核查真实选择和历史后关闭。再从创建 → 集进入快速创建，验证仅取活动骨架所选骨骼。日志不以截图存在代替菜单效果。
3. 分别在隔离的插件和用户键表添加测试用 Space 操作器。长按时测试操作器须收到一次按下，热盒与播放不得启动。移除冲突后验证热盒恢复。编辑骨架和 Blender 原生预设下的姿态模式仍应在按下时启动播放，长按不显示热盒，松开后保持播放，再次按键停止。
4. 任一用例失败、进程崩溃、抢前台、缺少监测采样或退出异常均保留为失败。该脚本不验证实体键盘自动重复和第三方插件的内部行为。

## 原生优先级和可复跑对照

依据 space_view3d.cc 中 view3d_main_region_init、wm_event_system.cc 中 WM_event_add_keymap_handler 及 wm_handlers_do_keymap_with_keymap_handler，Pose 键表在主热盒之前。Frames 又早于 3D View Generic 和 3D View。处理器按尾插顺序匹配，WM_HANDLER_BREAK 终止后续匹配。groups-20261217/review_attr/space/a01/bindings.json 仅证明初始键表，插件条目可能有正 ID，未做窗口派发。不能只凭插件标志推断插件有优先权。

以 --baseline 在 native03 运行本脚本，原生姿态空格应在按下时切换播放。插件和用户的 Pose 项应先收到事件。插件的 3D View 项在原生 Frames 后面，Frames 开启时不收到；停用 Frames 时收到一次。候选重复同一对照，允许保守让回 Frames 或按正常热盒长按等待，但不允许后序键表越过 Frames。完整日志打印实际胜出的处理路径。基线不执行新热盒专有断言。

另外，Frames 停用时不得补播，改键时只有新键触发。反向播放属性要保留，对照起始帧和播放中的帧值。停用或改键 AxisMeld Hotbox 时 Space 恢复 Frames 按下即播放。每项调整只临时修改隔离窗口的 user 合并键表，重新取当前条目，恢复预设，核查正常行为。候选另用 WINDOW_DEACTIVATE 事件检查等待短按期间失焦不会补发播放，核查实际热盒再次可用。该事件是窗口队列模拟，不宣称操作系统发生前台焦点转移。
## 属性恢复

pose-hb-base01 的真实窗口已验证后序 3D View 未越过 Frames，停用 Frames 时收到一次。反播也实际生效，但设置 properties.reverse 后 is_user_modified 仍为假，整张键表的 restore_to_default 没有清除这次临时属性。wm_keymap.cc 的 WM_keymap_restore_to_default 只在存在用户差异表时执行重建。测试先断言初始 reverse 未显式设置，再改为真并核查播放方向，结束后显式 property_unset，最后照常恢复键表并检查原始值和未设置状态。保留首轮失败日志。

## 验收补充

主热盒的实际菜单点击需要一次创建、一次撤销恢复两个骨架、一次重做恢复新组，组内容、活动骨和原工具均需核对。切换活动骨架后才松开按键、动画播放中长按取消、关闭布局标识的普通视图和自定义 0.1 / 1 秒阈值各自单测。事件来自隔离窗口，按键在队列中发送。循环中不修改用户预设文件，恢复活动骨架、标签与阈值。阈值说明需同时提及姿态播放与视图切换。

所有对照用例采用原生播放回调计数，先前 11 项基线独立保留。长按显示时可以进行已支持的菜单操作，不触发播放，不向历史添加集合的名称或标识。
