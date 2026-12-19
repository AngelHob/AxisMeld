# Windows → General Editors · 显示层编辑器（集合）

本机 Maya 2026 的 startup/WindowMenu.mel 和 defaultRunTimeCommands.mel 使用 DisplayLayerEditorWindow，显示或置前独立层页或通道盒，并切到显示层标签。AxisMeld 的通道盒与层编辑器共用标签，定位该标签无法保证滚动到层列表。原通道盒、拖出找回和热盒东区行为保持不变。

window.display_layers 在原 3D 视区调用 wm.call_panel。只用 HEADER 浮层容器，无常驻侧栏和自建层状态。顶部标明当前视图层及已有的新建集合按钮，不放视图层增删或切换控件。复用 VIEW3D_PT_collections.draw 和 VIEW3D_PT_axismeld_layers._draw_collection 的递归、集合成员、选中状态、颜色、显隐与菜单。保留 Blender 多集合、局部集合和当前操作器可用性。新建、改名和成员调整仍按原生集合共享范围生效。

顶栏和热盒复用捕获的窗口、屏幕、场景、视图层、区域，热盒释放后再调用。要求真实 Maya 预设与工作区的 3D 主区域，执行和面板 poll 均核对。无来源时不寻找其他窗口，通道盒已脱离也不改变它的停靠状态。打开不改布局、选择、活动视图层和数据，锁定布局时可用。后续写操作沿用原集合按钮和撤销。

待验窄窗、长列表、空场景、层级集合、多重归属、Shift 追加、局部集合、链接集合、双视区、浮窗与锁定布局、热盒释放和失效来源。开发阶段未实测。
