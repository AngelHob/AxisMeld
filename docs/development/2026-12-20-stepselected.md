# 以已选关键帧为起点换选并跳帧

Maya 2026 startup/hotkeySetup.mel 390–391 及 defaultRunTimeCommands.mel 236–252 通过 selectNextOrPrevKey 取最后选择的键时刻、找相邻键、重新选键并更改时间。Blender 的 screen.keyframe_jump 从当前播放头出发，不负责换选。这里限定所有可见选键的中心必须位于同一时刻，不推测最后点击顺序。

- 仅 Maya 3D 内容区物体模式，单个可见活动对象。同窗口只接受一个实际展开的 Graph 或 Dope Sheet 键编辑器，常驻 Timeline 不作为通道来源，不跨窗口找目标。沿用 edit_keys 的本地独占动作、未播放、无 NLA、有效槽位与撤销保护。排除驱动器编辑器、多个候选、共享及不可写动作。
- 通过 Blender screen_ctx_sel_edit_fcurves_ 提供的 visible_fcurves 和 selected_editable_fcurves 判断实际选中且可编辑的通道。只在有选中中心的曲线中按时间取严格小于或大于起点的最近键时刻，选中参与通道在目的时刻的全部键及其手柄。保留隐藏通道、其它对象、通道自身选择。拒绝孤立手柄、其它对象同时可见的选键、歧义键序或超出范围。边界不绕回，不落入逐帧或普通跳键。
- 内部操作器同步重读原视图和编辑器。复用 scale_keys 的通道保护，限制同 edit_keys 的可见键规模。仅写控制点及手柄选择位，再以 Scene.frame_set 跳帧，保留子帧及锁定播放范围。失败恢复原选择与时间。无按键注册、持久缓存或曲线 update，不改插值与时间坐标。

待验包括偏离播放头、同帧多通道、子帧、边界、隐藏选择、单独手柄、双编辑器、共享动作和 NLA 拒绝。
