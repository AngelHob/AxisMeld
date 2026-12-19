# 热盒菜单标题与选择遮罩图标

R3 的 r3-nav01/space-zh.png 中，建模热盒使用“表面、形变”，主菜单使用“曲面”，Maya 工作区词典给出“曲面、变形”。视区按钮行是“着色、照明”，热盒对应项是“着色方式、光照”。component0.png 中大部分子环都显示工具图标。

space_axismeld_menubar.py 使用 AxisMeld Maya Workspace，space_axismeld_view.py 的双语视区标题提供 Shading 与 Lighting 的用词。热盒根 ID 为 modeling.*、pane.*，没有进入 hotbox_display_label 中 maya.* 的翻译分支。仅将对应建模标题送入已有工作区词典，两个视区标题送入 AxisMeld Maya 专用词典。继续由同一函数量字与绘制，关闭界面翻译或缺少翻译时保留原回退，不改原生 Blender 的翻译。

mask_menu.py 中的点、参数点、线、面、控制行列、枢轴、选择手柄和其他项分别采用已有语义图标。对菜单和禁用项使用固定 ID，对可执行项使用固定命令映射，保持同命令各入口一致。已具备的顶点、边、面图标不换。沿用热盒的图标槽、勾选和子菜单指示，不改方向、尺寸、可用条件和分派。视区 Lighting 顶层用灯光图标替代文件夹。

待后置验收为中文与英文热盒、关闭翻译、两种遮罩与五个子环的窄窗和视区边缘显示。
