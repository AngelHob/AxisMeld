# 参数点定位标记的显隐

Maya 2026 startup/defaultRunTimeCommands.mel 的 HideMarkers 和 ShowMarkers 调用 hideShow -posMarker；buildDisplayMenu.mel 只列出 positionMarker。Blender 的 view3d_curve_measure.cc 使用临时视区绘制，释放时报告读数，没有可持久管理的定位物体。保留现有普通 Locator 和全类型 Empty 入口。

本入口限定为 parameter_actions 的 LOCATORS 成功创建的独立静态参数点。按创建场景和物体的会话身份登记，不依据名称或显示样式猜来源；普通 Empty、复制件、端点控制器、静态测距箭头和时间轴标记均不登记。只记标量，最多 4096 条。不保存隐藏属性，不改几何、集合、渲染状态和全局过滤。

物体模式在当前视层复用已有确认名单、来源快照、集合可达性和原生 hide_set 回滚。新隐藏仅从单一普通视区操作，新增同层视区后仍能确认恢复。恢复仅处理本功能在同一视层实际隐藏的记录。手工隐藏的可见候选不入名单，依赖图观察到手工显示后撤去恢复资格；同次更新前的显示再隐藏无法从最终值判断，因此每次都明确列名确认。撤销、重做、重开、身份失效或超出登记容量时，不再自动认领。大纲视图仍可管理原物体，界面提示失效边界。
