# Alt+P 切换当前自由视图投影

基线 97910fa376b。本机 Maya 2026 scripts/startup/hotkeySetup.mel 第 275 行将 Alt+P 交给 NameCameraModeToggle，namedCommandSetup.mel 第 459–461 行对应 CameraModeToggle。沿用已有热盒 View → Camera Settings → Perspective/Orthographic 的 view.persportho 适配。仅在建模模式的单个未锁定自由视图调用 Blender view3d.view_persportho。相机视图、四分屏和锁定视图放行，不改相机投影、场景或键位首选项。

runtime.py 加载 Industry Compatible，其已有 Object Mode、Mesh、Curve、Lattice 和 3D View，未继承 Blender 默认物体 Alt+P 清父级或网格 Alt+P 戳面。在此预设中 P、Shift+P 仍按原语义处理，文本编辑器 Alt+P 运行脚本不动。B 已在对象及编辑键图切换相应比例编辑，不另注册，不接管变换模态的 B。

把 6、7 的局部视图派发范围复用于 Alt+P，保留原 SHADING_KEYS 定义和回退策略。只在 Maya 的 3D View WINDOW 写入绑定，受原有 axismeld.command.poll 限制。加入 profiles 的可让行默认项，旧配置中的显式占用优先，同层两个显式绑定仍应报冲突。不新增命令、操作器或菜单行。

建议主线核验两次 Alt+P 复原、第二视区保持、相机和四分屏放行、个人改键及取消绑定、文本编辑器和兼容预设未变。
