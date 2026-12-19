# 当前视区仅使用选定灯光

每个 SpaceView3D 的 ViewCache 分别保存材质预览和 EEVEE 渲染视口的选择过滤开关，默认关闭。四分视图共用同一 Space。只缓存开关，绘制时再取实际选中的灯光。缓存随原有场景或视区拓扑重建时保留视区选项，原生撤销清空整个 ViewCache、销毁视区或重新读取文件时回到关闭。不保存到工程，不持有物体引用。

ED_view3d_axismeld_selected_lights(view, rendered) 只在 Maya 键图且相应原生场景灯光开启时返回过滤状态。设置接口同名追加 _set(view, rendered, enable)，关闭不分配缓存。调用侧检查 Maya 布局与引擎，先开启 use_scene_lights 或 use_scene_lights_render，再启用相应 axismeld_selected_lights 或 axismeld_selected_lights_render。绘制侧仅对对应 Maya 交互视口生效，不进入拍屏和最终渲染。

原生两个场景灯光开关保留 SDNA 和默认值。在关闭的 RNA 更新里按屏幕内嵌 shading 地址定位真正所有者，只撤销该模式过滤。场景 display.shading、临时副本和别的视区不处理。直接绕过 RNA 的内部标记写入不参与此重置。

两个临时属性均不可动画，采用与原生开关相同的 NC_SPACE | ND_SPACE_VIEW3D | NS_VIEW3D_SHADING，沿 space_view3d.cc 的 ED_render_view3d_update 和区域重绘路径刷新，不标脏场景数据。绘制侧仍需将过滤状态纳入采样失效条件。
