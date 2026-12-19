# 着色菜单中的平滑线框

Maya 2026 的 createModelPanelMenu.mel 把 Shading → Smooth Wireframe 同时交给 hardwareRenderingGlobals.lineAAEnable 与当前 modelEditor。Blender 在 space_userpref.py 的抗锯齿面板中分别提供叠加层、编辑模式两项全局设置。rna_userdef.cc 标明编辑模式边线平滑需重启生效。

视窗菜单与热盒原位置共用一个轻量面板，标题为“平滑线框（首选项）…”。清楚标注影响全部视窗、编辑模式设置需要重启。入口不代表某一项的勾选状态，不直接改变任何设置。面板两项控件直接使用原生首选项，保存规则也跟随 Blender。不切换抗锯齿级别，不自行保存首选项。

沿用热盒既有面板释放后启动机制，只认原静态行、父菜单以及白名单面板，不从菜单快照接受面板名。其余着色菜单与首选项原入口保留。
