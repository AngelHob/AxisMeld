# 视口热盒三个直达项

在 viewport_actions.insert_lists 内按固定父级插入扩展项，不改变 Maya 参考树和原有视窗按钮。ID 使用 panel. 加命令。沿用 VIEW_CONTROL_ROWS 约束及原生热盒返回来源视区流程。重新检查来源窗口、场景、视图层、活动空间和 Maya 键图布局，不接受其他编辑器。菜单只含静态标签与当前勾选，运行时重新读状态。

- maya.pane.show.isolate_select 下 display.isolation_previous。仅物体模式且当前视区存在可返回的手工独显历史时可用。沿用 space_axismeld_view.py 的来源令牌和 axismeld.isolation_recall，不传书签或成员，不改独显实现。
- pane.shading 下 view.preview_material。复用数字键 6 的准入条件，执行同原生视口顶栏只设置 shading.type 为 MATERIAL，保留两组场景灯光、选定灯光过滤及世界开关。数字键 6 原命令仍按其规则关闭场景灯光。
- pane.lighting 下 view.scene_world。材质预览使用 use_scene_world，渲染视口使用 use_scene_world_render。与顶栏一样不切模式，不改场景世界、灯光或渲染引擎。实体和线框下禁用。

材质预览为单选，使用场景世界为勾选。两者沿用原生 RNA 通知。C++ 固定授权和翻译由集成侧处理。
