# 创建多边形逐点回退

Maya 2026 defaultRunTimeCommands.mel 8895–8907 的两个入口均启动 polyCreateFacetContext。MEL 说明上下文和共面选项，没有承诺具体回退键。这里依照项目已实现的圆弧、EP 曲线逐点回退与刀具单次按下规则，补足创建多边形对未提交轮廓的修改能力。

editmesh_add.cc 中 axismeld_polygon_modal 使用公共 Gesture Polyline。原生 WM_gesture_polyline_modal 可落点、整条移动、确认或取消，缺少退一步。仅本操作器拦截尚未映射为模态动作的 Backspace、Delete 与 Ctrl+Z，禁止重复、组合键前缀和整体移动中撤点。已绑定的模态事件优先。不改公共键图和其它工具。零点时不透传场景撤销或删除。

多点时直接缩短原生轮廓有效长度，保留鼠标悬停和剩余点。只有首点时通过 WM_gesture_polyline_cancel 注销当前轮廓，继续原模态和十字光标，下一次点击重新建立手势。原生 path 仅确认时生成，SURFACE 的投射也只在确认时执行，已撤点不再参与投射。交接仍按剩余已落点是否达到三点判断，点数上限、闭合、方向、Esc 放弃、最终单次场景撤销均沿用原有入口。

待验包括三点退至两点后切换工具、退空后重画并闭合、表面模式撤掉落空点以及长按不连续退点。
