# 从创建菜单导入 SVG

现有 File → Import 透传 TOPBAR_MT_file_import。scripts/addons_core/io_curve_svg/__init__.py 在已启用时追加 import_curve.svg；scripts/startup/bl_ui/space_topbar.py 按 io_gpencil 构建选项提供 wm.grease_pencil_import_svg。保留这两处及文件拖放，CreatePolygonSVG 与空选区创建菜单复用相同的固定操作器。仅导入为曲线或蜡笔，不承诺 Maya SVG 节点、挤出与建模历史。

仅在对象模式、可编辑本地场景、普通 3D 视区开放。曲线导入器会主动退出编辑态并在场景根下建集合，因此入口预先限制模式。仅当曲线操作器没有注册时才选用可用的蜡笔导入器。曲线已注册但当前无法执行时停用，不能在用户点选后因取消、错误或上下文失效改走另一条路线。蜡笔沿用原生 get_invoke_region 的当前屏幕大视区规则，创建到当前集合。入口应标明实际数据类型，或固定显示两种可能的类型。

按调用即时判断注册与 poll，不启用扩展、不记忆路径、不传入文件名，不读写偏好。只调用一次 INVOKE_DEFAULT，返回原生状态，文件筛选、确认、取消、撤销和解析错误均交给现有导入器。没有导入器时明确禁用。模块内部延迟导入 bpy，纯目录加载不需要宿主。

待集中验收。分别观察曲线优先、无曲线时蜡笔回退、两者不可用、编辑模式禁用、文件框取消与实际确认后原生撤销。检查主菜单与创建热盒类型提示一致。

R5 接通顶栏。原热盒和右键走 adapter，顶栏虽有 file.import_svg 但未列在 menubar_runtime.CORE_COMMANDS，导致标题存在而操作无法触发。仅补该 ID，沿用已审查的导入器和来源视窗核对，不开启新插件。
