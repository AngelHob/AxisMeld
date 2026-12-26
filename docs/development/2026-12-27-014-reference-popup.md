# 0.1.14 · 四边形绘制参考弹窗

首次实窗回放中，修改菜单命令已返回，但截图未出现参考弹窗，绘制观察器没有收到任何按钮。保留原脚本及点击断言。

原生 invoke_popup 经 wm_operators.cc 的 wm_operator_ui_create 进入 uiTemplateOperatorPropertyButs。它在 interface_template_operator_property.cc 中先做 WM_operator_repeat_check。wm_event_system.cc 要求普通操作符有 exec 回调，否则不会构建按钮。参考弹窗缺少 execute，只有子操作符提供了它。

沿用 camera_background.py 的处理方式，为弹窗自身补只读 execute，原视图有效时完成，过期时取消。保持仅 invoke 弹出窗口，名单变更仍只由带来源与身份校验的子操作符执行。无需修改 Blender 原生模板、菜单派发或测试观察器。

需由主线使用原 axismeld_014_references_ui.py 复验弹窗截图、实际添加按钮、搜索确认、过时操作拒绝及新低模入口。
