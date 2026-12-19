# R299 图表编辑器指针保形插键

[Autodesk 动画热键](https://help.autodesk.com/cloudhelp/2024/ENU/Maya-KeyboardShortcuts/files/GUID-0639ADA0-EBE5-4703-A874-92C80E4A0516.htm) 与本机 Maya 2026 scripts/startup/hotkeySetup.mel 369、namedCommandSetup.mel 1312、defaultRunTimeCommands.mel 20700 将 I 作为临时插键工具，中键按指针所在时间操作所选曲线，不移动时间指示器。项目使用 industry_compatible_data.py 991 的 S 插键菜单，保留。editor_keys 在 Maya 键图的 Graph Editor 主区域登记 axismeld.graph_insert 的 I PRESS，负责冲突让行。

沿用 virtual_time 的临时模态与区域保护。中键松开时取 View2D 指针横坐标，保留亚帧，不读鼠标高度。一次手势只提交一次。提前松 I、Esc、右键、离开窗口、来源视区或曲线选择改变均不提交。不占用普通中键和其它编辑器。原生内部操作器独占一步撤销，Python 只做交互和失效判断。

graph.click_insert 按活动曲线写鼠标 Y，graph.keyframe_insert 用当前帧，animrig 的 subdivide_nonauto_handles 会略过全自动区且普通插入会重算手柄。新增 graph.axismeld_insert_preserve，沿用图表选中、可编辑、可见且去重过滤和已有原生 BKE_fcurve_bezt_subdivide_handles。限本地非共享动作、无 NLA、驱动、修饰器、采样、禁用及离散数值。全部曲线写前先规划；区间外及同帧已有键跳过，有不支持的在途片段则整体取消。

允许恒定、线性和贝塞尔曲线内部插值。沿用左键插值、场景新键类别和曲线自身求值。贝塞尔仅在临时相邻键上做原生切分，拒绝不可靠或需要再次裁剪的结果。改变的自动与矢量内侧手柄固定为自由手柄，新增切线对齐，其余键与既有选择不改。只发原生依赖更新，避免全曲线重算手柄改变其它段；以后用户再编辑时仍遵从原生手柄重算。无独立算法或数据格式。
