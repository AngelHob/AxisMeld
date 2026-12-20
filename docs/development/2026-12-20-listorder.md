# R567 显示层与动画轨道中键拖排

沿用 Blender 按钮的 HIGHLIGHT → WAIT_RELEASE → EXIT 状态。仅 Maya 侧栏（含分离窗）中明确携带 axismeld_order_kind（LAYER 或 TRACK）、axismeld_order_key、axismeld_order_stamp 的可用按钮接管无修饰中键按下。保留原单击、双击、右键、滚轮和 Alt 中键滚动。行键和同一列表版本由 Python 提供，名称按钮单独标记。

仅在垂直移动超过原生拖动阈值后提供反馈。使用原生按钮命中和上下区裁剪，重取按下位置和当前指针下的有效按钮。要求同区同块、同类型、同版本且行键不同。窗口坐标上半行表示屏幕顺序的前方，下半行表示后方。按钮缓存绘制完毕后在原裁剪范围内绘制主题色插入线，重绘重新命中，不跨事件保存目标按钮。没有滚屏、跨面板投放或浮动副本。

松开中键时按同一条件重新取落点，交给原生 AfterFunc 以 EXEC_DEFAULT 执行 axismeld.row_reorder(kind, source, target, stamp, before)。Python 复核真实数据及权限并负责排序与撤销。原按钮一律取消，空白、同一行、失效、修饰键、Esc、失焦及其他按键中断均不提交。此交互不改集合归属或动画设置。
