# NURBS 自定义组件显示

本机 Maya 2026 defaultRunTimeCommands.mel 将 ToggleCustomNURBSComponents、CustomNURBSComponentsOptions 分别连到 performDisplayControl 0、1。performDisplayControl.mel 维护作用范围和各组件复选值，支持全部开启或关闭。这里两个身份共用 display.custom_nurbs 一个确认面板，仅作用于来源 Maya 视窗，不更改全部对象或新建对象默认值。

复用当前编辑态的 axismeld_surface_cvs（显示并允许拾取）和 overlay.show_surface_hulls（控制笼），沿用 modeling_common_ops 的原生可用性；不调用隐藏控制点或选择边界操作。其余开关沿用 surface_display 的视窗会话状态、求值缓存与绘制回调，作用于当前活动的单片曲面，切换活动曲面后继续适用。节点交点、片中心由现有原生采样获得，起始线使用已有 U/V 等参线，非物体坐标轴。增加同一批次的开放边界显示，沿求值网格首末行列取样，周期方向没有对应端界。起始线与边界重合处只绘一次。未实现 Maya 专用选择手柄、曲面法线或新增曲线作用域。

弹窗仅改临时参数。按用户需要逐项修改或批量设置可用项，当前无有效采样的已开辅助项允许关闭。确认时重新核对窗口、视区、模式、活动曲面、可用项和初始开关；变化则取消。原生 RNA 和视区辅助状态一起提交，失败恢复，取消无写入。与原有视图显示命令一致不向场景撤销栈压入记录，不修改网格、控制点、选择或动画。

待验单片开口、两种周期柱面、全周期、隐藏控制点、双视区切换、采样失败、叠加层关闭、CV 拾取恢复、点击取消及弹窗期间外部切换。开发期间不执行。
