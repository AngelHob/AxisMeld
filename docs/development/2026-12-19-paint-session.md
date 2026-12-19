# 从 AxisMeld 进入绘制的本次窗口凭据

仅为 AxisMeld 物体入口成功切入雕刻、顶点绘制或权重绘制后的 Q/W/E/R 提供判据。Blender 自行进入不登记，普通按键、模式与笔刷不在本改动中处理。无计时器、工程属性、文件字段或 Python 对象缓存。

- Window.axismeld_paint_session(action='CHECK') 返回布尔值。SET 由明确的 AxisMeld 入口在所有操作成功后调用，替换唯一凭据。CHECK 是只读查询，CLEAR 仅在当前凭据匹配时移除。调用者不能凭模式本身补登记。下一工具应先 CHECK，退出成功自动清除，失败而仍在原模式时保留。
- 仅主线程真实当前窗口、工作区、屏幕、场景和视图层，与真实活动物体一致。记录窗口身份、WM/屏幕/工作区/场景/物体/网格会话编号、层名与层及其运行时和根集合身份、模式与本次 SculptSession。保存的地址仅用于比较，不解引用。更换窗口不借用，关闭其他窗口不清除。
- sculpt_ops.cc 的 object_sculpt_mode_enter/exit、paint_vertex.cc 和 paint_weight.cc 最终都进 mesh_paint.cc 的 mode_enter_generic/exit_generic。两端都对同一物体撤销凭据，覆盖相同模式重入与地址重用。正常笔触、PBVH 刷新不重置。窗口释放、同窗族切场景或视图层、成功换工作区均按持有窗口清理。首次 SET 时登记原生 LOAD_PRE、UNDO_PRE、REDO_PRE，任何撤销包括笔触都保守清理，不从历史恢复。
- 仅操作生命周期和读取真实上下文。view layer 没有独立 ID，本机窗口切换入口先行清除，额外按名称与运行时身份防止同名误取。脚本若主动调用 SET，视为显式认领，接口不用于权限控制。

待验三种模式、普通手动重入、退出失败、撤销重做与无 UI 读档、父子窗口、关闭无关窗、工作区/场景/视图层来回切换。开发阶段未运行验证。
