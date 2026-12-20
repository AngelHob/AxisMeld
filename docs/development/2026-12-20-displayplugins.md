# Show 的插件形状与插件分组

## 决定

保留 maya.pane.show.viewport 与 maya.pane.show.playblast_display 下的 plugin_shapes、plugins 四个禁用入口。当前可识别的 Blue Pencil 子项已有独立实现。本次没有新增可独立控制的插件类别，避免用一个同义开关重复该行为。主菜单、热盒与拍屏不需要接新命令或状态字段。

## 来源和边界

Maya 2026 scripts/others/createModelPanelMenu.mel 第 1348–1372 行将 Blue Pencil、pluginDisplayFilter 注册项与 pluginShapes 纳入 Plugins 分组，每个动态项由 modelEditor -pluginObjects 按名称单独控制。第 1160–1195 行另存拍屏开关和动态过滤器排除名单。Plugins 有实际分类和成员，不能解释成是否运行插件。

沿用 R732 的分析，并对照当前主仓：

1. Blender 的物体类型是固定枚举。插件可创建原生物体，不能从网格、空物体、节点组名或自定义属性反推插件专属图形。draw/intern/draw_context.cc 的 axismeld_targets 能查原始物体 UID，render_opengl.cc 能传递类型、角色、叠加和目标快照。它们只能筛确定的对象或原生绘制通道。把整个插件创建的物体加入隐藏名单还会藏掉用户几何，且无法控制独立的屏幕绘制。
2. python/intern/bpy_rna_callback.cc 的 Space.draw_handler_add 只接受回调、实参、区域类型和阶段，交给 ED_region_draw_cb_activate，通过共同入口 cb_region_draw 绘制。没有注册形状类别、插件过滤器名或能安全判断所有权的字段。brush_hold、face_corners、intermediate_source、parameter_pick 等项目交互也依赖相同回调，无法按阶段或 Python 来源批量跳过。Gizmo 和全局叠加同样承载原生编辑操作。
3. render_opengl.cc 使用 ED_view3d_draw_offscreen_imbuf，space_view3d/view3d_draw.cc 对应离屏路径没有交互上下文。draw_context.cc 的 drw_callbacks_pre_scene 在 evil_C 为空时返回，POST_VIEW 同样有上下文条件，三维标注则走独立的 ED_annotation_draw_view3d。拍屏调用任意交互 Python 回调将引入区域、线程及生命周期问题，不能靠保存一个布尔值让这些回调出现。
4. modeling_common.py 的 ANNOTATION 与 playblast_display.py 的 playblast.blue_pencil 分别控制视区批注和离屏三维标注。尚无其他扩展在这两条路径明确提供独立显示类别。

## 可借鉴的公开实现

[Blender Archimesh 的 HintDisplay](https://github.com/blender/blender-addons/blob/master/archimesh/achm_main_panel.py) 保存自身 POST_PIXEL 回调的句柄，自行负责添加和移除。它不能辨认其它插件，也不适合把全局句柄装卸作为每视区的过滤行为。[MeasureIt_ARCH](https://github.com/kevancress/MeasureIt_ARCH/blob/master/measureit_arch_render.py) 通过其专用绘制逻辑输出标注，依赖该插件数据。两者均不提供通用插件归属表。没有引入第三方代码。

未来可由实际扩展显式提供持久的过滤器标识和形状类别，自己在交互绘制时读本视区的过滤状态，且仅对能生成只读离屏数据的类别开放拍屏选项。没有真实参与方之前不注册空接口，也不改变现有插件生命周期。
