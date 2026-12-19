# 三维视区虚拟时间滑块

## R4 改键与兼容

默认 K 作为 time.virtual_slider 的可让位默认值，沿用个人配置分层、按住手势识别和冲突显示。可改为普通键或带修饰符的组合，记录真实按下的主键及修饰状态。释放修饰键或其他输入提前结束且不触发点按。非 Maya 面板、其他操作进行中或用户/扩展有效绑定冲突时交还事件。限 Object Mode、Mesh、Armature、Pose、Curve、Lattice 的非模态窗口键表，按住操作不通过普通菜单重放。

保留原生 Mesh K 条目托底，生成时仅在原装裸 K 刀具循环仍存在时授权 KNIFE。按下和干净松开时还要核对用户合并键表中唯一的裸 K 刀具确实启用且未改动。改键后新键只有时间拖动，原 K 照旧；先前已把 K 指派给其他动作的个人配置优先。中键、取消、非相关输入和工具变更都不触发点按。后置实窗覆盖正常与逆序释放、Esc 子帧恢复、网格点按和按住的分流。

Maya 2026 的 startup/hotkeySetup.mel:368、namedCommandSetup.mel:1199 与 defaultRunTimeCommands.mel:20652 按 K 暂用 TimeDragger，松键恢复工具。[官方快捷键表](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-30CACC9D-8FBE-4B85-8A8F-C5ADF32DDD4E) 指定中键。此处仅接 K 加中键。左键仍交还原操作，不以未经确认的组合取代选择。

AxisMeld 的 runtime.load 从 industry_compatible_data.py 读入基准。Mesh 的普通 K 是 wm.tool_set_by_id(name='builtin.knife', cycle=True)，其余 UI 按钮、大纲和动画编辑器的 K 不属此入口。键表只在 Maya 视区绑定 axismeld.virtual_time 的无修饰 K PRESS。仅替换原样 Mesh 绑定时显式给 fallback='KNIFE'，其它使用默认 NONE。跳过个人改键、冲突和模态键表。由键图直接调用，保留真实事件。未使用中键、未被其他输入或环境变化打断的原地 K 点按才在释放时执行旧循环工具动作。

Blender anim_ops.cc 的 anim.change_frame 依赖时间编辑器 View2D，不能在三维视区执行。screen.frame_offset 受循环和子帧修正规则影响。这里复用 rna_scene_api.cc 的 Scene.frame_set，正常求值动画和相机标记，不写关键帧、工具、播放设置或全局撤销。每次按中键记当前帧和鼠标位置，横向一个视区宽度对应一个预览或场景播放范围，按最近整数帧移动。使用 Blender 锁帧范围和帧号上限。不重复求值相同帧。速度为本地适配，不宣称与 Maya 逐像素一致。

可按住 K 连续拖动，中键松开结束当次拖动，K 先松则停在最后目标帧。Esc 恢复 K 按下时的帧和子帧。切源、其他命令改帧、开始播放或工具变化时放弃会话，不覆写外部状态。仅在来源有效时允许取消恢复。无计时器、临时工具和工程数据，失焦立即清理。后置验收包括先后松键、原刀具点按、工作区或工具切换、预览范围、子帧取消和时间轴原生交互。
