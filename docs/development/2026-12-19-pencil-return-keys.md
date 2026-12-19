# R64 · 从蜡笔绘制返回物体工具

沿用现有 paint_return 的 axismeld.return_tool 和 Window.axismeld_paint_session(SET/CHECK/CLEAR)。仅从物体模式经 Generate 成功进入绘制时由入口登记，已从 Blender 进入的绘制模式不自动认领。RNA 物体类型 GREASEPENCIL，物体及上下文模式均为 PAINT_GREASE_PENCIL。上层仍需检查 Maya 界面、对象、选择、可见性以及是否空闲。物体模式切换成功后继续走原有工具与长按入口，保留已完成笔画。

原生窗口登记保留已有网格 SculptSession 的全部要求。蜡笔没有该指针，改用物体和数据的不同 session_uid、精确模式及原窗口、场景、工作区、视层等既有标识。蜡笔模式切换（含 back）及直接模式退出时清除该物体登记，不能切回同物体后误继承。窗口退出、撤销、重做和重新打开文件沿用现有失效处理。无新增持久化、RNA 或监听器。

AxisMeld 的 industry_compatible_data 继承 blender_default.Grease Pencil Draw Mode，未修饰 R 是 transform.rotate。仅在这条确切的原生后备前插入返回候选，保留原命令并在调用时复核默认与用户映射。用户、插件冲突或重绑优先，Draw 后面的 Brush Stroke 和 Fill Tool 键图也参与冲突判定。键位来自既有四项工具配置，不改 Space 或原生键图。

draw_ops.cc 中的蜡笔笔画注册独立 modal，paint_stroke.cc 在真实释放、Enter 或 Space 时走原生完成分支。不会合成这些事件，也不代替用户提交或取消。绘制时继续保留笔刷操作，结束后再按工具键。此处仅做空闲交接。
