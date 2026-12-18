# 浮动视图面板链接范围修复

build02.log 的 C2668 来自 UI_axismeld_dock.hh 中 blender 的公开声明与 screen_dock.cc 匿名命名空间内的同签名定义。相同问题还使 float_panel 和 return_panel 对 view3d_axismeld_views.cc 不可链接。只在三项公开函数定义前结束匿名命名空间，之后恢复。dock_exchange_panel 保持 static。保留锁、工具页、父子窗口、模态、回收页和工作区检查以及全部调用行为。
