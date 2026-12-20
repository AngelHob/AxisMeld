# R648 大纲显示菜单连续勾选

按 [Maya Outliner 显示过滤](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Basics/files/GUID-2EDE871D-ECA9-4D9F-90DF-FCA1FFF492F8.htm)，在 Maya 主窗及同工作区分离大纲的视图层模式中，按住 Ctrl 可连续左击多个物体类型，下一次普通勾选关闭菜单。

只处理 OUTLINER_MT_axismeld_show 中带 axismeld_outliner_show='1' 的七个 SpaceOutliner 类型过滤布尔行。核对弹出菜单来源区域和当前可见空间身份，仅在 do_but_TOG 原生左键释放激活时记录一次意图。按钮执行、RNA 更新和通知保留。有效应用后只跳过这一击的 RETURN_OK，不设置永久 BLOCK_KEEP_OPEN，不接管拖放和键盘。Esc、失效和取消仍走原生退出流程。

普通标题下拉默认不重建。interface_layout.cc 对这些属性按绘制时的布尔值选择静态复选图标，故在原生应用后重读 RNA 并刷新这一行的图标，沿用 button_activate_exit 的区域刷新。无须重新弹出菜单、添加计时器或缓存按钮指针。
