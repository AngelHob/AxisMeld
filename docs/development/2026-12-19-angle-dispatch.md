# R58 · Q/W/E/R 选择约束的角度选项格

四个工具的伴随根为 tools.select_menu、tools.move_menu、tools.rotate_menu、tools.scale_menu。原 selection_constraints 列表的 angle 正文继续使用 selection.constraint_angle 和 radio。仅其唯一子项 angle.options 可打开 selection.constraint_angle.options，不带指示器和子项。不可用时保留命令身份并设 enabled=false。原生解析同时约束列表、正文、子格和命令的双向身份，拒绝挂到其它工具、其它行或普通菜单。

沿用 hotbox_menu.cc 的 split_options。选择正文仍在原手势中同步设置并重新待命。选项弹窗须先退热盒，提交前核对伴随菜单所属工具及来源窗口、区域、场景和模式，再走既有 cleanup、dispatch 与按键释放保护。生成表 view3d_axismeld_tool_commands.inc 同时表示同步重入能力，不在其中注册新选项，解析器仅对严格绑定的本行放行。Python 为选项返回空指示状态并自行检查面域和执行条件。

仅改 view3d_axismeld_hotbox_model.cc 与 view3d_axismeld_hotbox.cc，不变更选择算法、偏好、事件绑定或布局。
