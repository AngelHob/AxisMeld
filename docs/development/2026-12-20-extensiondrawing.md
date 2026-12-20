# R732 视区与拍屏的插件显示范围

Show 下 Viewport 和 Playblast Display 的 Plugins、Plugin Shapes 暂不启用。保留 Blue Pencil 已有的视区批注和拍屏三维标注，不给同一个子项再添加一个相同的分组开关。

## 菜单含义

Maya 2026 scripts/others/createModelPanelMenu.mel 第 1348–1372 行用 checkBoxCategory 创建 Plugins 分组，加入 Blue Pencil、pluginDisplayFilter 查询到的动态过滤器以及独立的 pluginShapes。动态行按过滤器名调用 modelEditor -pluginObjects。第 1160–1195 行的拍屏分组使用相同分类，过滤器排除名单与 playblastShowPluginShapes 分别保存。Plugins 不能解释为是否执行所有插件代码。

## 现有 Blender 绘制入口

- makesdna/DNA_object_types.h 使用固定物体类型。扩展创建的普通网格、空物体和曲线与用户创建的同类对象没有统一的插件形状身份。库来源、对象名、修改器类型或自定义属性存在都不足以推断归属。
- python/intern/bpy_rna_callback.cc 的 Space.draw_handler_add 接收回调、参数、区域类型与绘制阶段，统一经过 cb_region_draw。editors/space_api/spacetypes.cc 的 ED_region_draw_cb_activate 和 ed_region_draw_cb_draw 只登记和分发回调、数据与阶段。没有可用于这里的稳定插件分类或模型形状类别。AxisMeld 的 brush_hold、polygon_display、subdiv_components 和 surface_handles 等也使用这条路径。不能按整个 Python 绘制入口、模块名前缀或 POST_VIEW / POST_PIXEL 阶段过滤。
- editors/render/render_opengl.cc 调用 ED_view3d_draw_offscreen_imbuf。editors/space_view3d/view3d_draw.cc 第 3147 行附近将空上下文传给 ED_view3d_draw_offscreen。draw/intern/draw_context.cc 在 VIEWPORT_RENDER 下据此建立 DRWContext，drw_callbacks_pre_scene 和视图后绘制均跳过依赖交互上下文的回调。原拍屏手柄用独立的原生绘制调用。给不存在的交互回调加拍屏开关没有效果，也不应在离屏线程补调任意 Python。
- modeling_common.py 的 ANNOTATION 和 playblast_display.py 的 playblast.blue_pencil 已承接分组内可明确对应的批注。项目内没找到另一项主动声明为扩展显示过滤器并具备同样拍屏路径的实际功能。

## 可复用范围

[Reflector Ray Visualizer](https://gist.github.com/dval/c1a4780325fdf6b7cd0e7e4605131719) 保存自有回调句柄并单独开关。[MeasureIt_ARCH](https://github.com/kevancress/MeasureIt_ARCH/blob/master/measureit_arch_render.py) 自行准备离屏绘制和输出。这两种做法能管理各自图形，都没有给其它 Blender 扩展补充统一的显示归属。未引入外部代码。

后续只有真实扩展愿意按稳定标识登记分类、在自有回调读取当前视区开关时，才考虑按已登记项目生成菜单。涉及拍屏还需明确提供脱离交互上下文的只读绘制数据。没有参与者时不注册空接口，不改普通视区、原生编辑工具或拍屏。
