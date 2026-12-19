# 编辑 > 关键帧 > 捕捉关键帧

Maya 2026 defaultRunTimeCommands.mel 的 SnapKeys 使用 performSnapKeyArgList。该脚本默认处理时间，倍数为 1。仅接 common.edit.keys.snap_keys 正文，明确为本窗口曲线编辑器选中键吸附到最近整数帧。原选项格、动画专业菜单和 Scale Keys 保留原状。图表中普通缩放会受枢轴、手柄、归一化与比例编辑影响，不能替代 Maya 的时间和值范围设置。

复用 R5 edit_keys 目标检查、选中通道、独占动作、热盒释放调度、确认框和一次撤销。screen_context.cc 的 editable_fcurves 与 graph_edit.cc 的 snap_graph_keys 使用相同过滤。仅调用 graph.snap(type='NEAREST_FRAME')，不改帧、过滤器或选择。原生处理会重算全部可见可编辑曲线的手柄，因此不允许该域跨出当前物体动作槽。隐藏曲线不参与。确认框列出选中键的原帧与目标帧。支持全选控制键，全部已在整帧时直接提示并不执行。

keyframes_edit.cc 用 floorf(t + 0.5f)，对浮点加法按单精度取整。fcurve.cc 中 BKE_fcurve_merge_duplicate_keys 也识别只选了手柄的键，并可能删除未选键。故拒绝只选手柄、无效帧、原有或预计相邻时间差不超过 0.01 帧、冲突或换序。实际执行前再次检查，快照含可编辑域的键位与选择，防止弹窗期间插键或改变过滤后误执行。栈上只读检查不生成临时动作，复用原有数量限制。

原生合并逻辑在同一曲线上逐键遍历保留列表，最坏耗时随键数平方增加。吸附另限每条可编辑曲线最多 4096 键。已在整数帧的选择仍可查看命令，调用仅提示，不改数据。

待验使用 R3 私有窗口覆盖隐藏键、负半帧、碰撞、越过未选键、确认期间改选、热盒派发及撤销。
