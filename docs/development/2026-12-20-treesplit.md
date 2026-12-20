# R655 大纲等分和单栏还原

参考 [Maya Outliner 窗口布局](https://help.autodesk.com/cloudhelp/2025/ENU/Maya-Basics/files/GUID-4B9A9A3A-83C5-445A-95D5-64104BC47406.htm)，提供三个可独立 poll 的 screen 操作。axismeld_outliner_split_horizontal 上下等分，axismeld_outliner_split_vertical 左右等分，axismeld_outliner_single 保留发起侧并恢复单栏。

在 screen_edit.cc 使用原生 area_split、screen_area_join_exact 及已有布局清理。普通窗口与同工作区分离窗均要求 Maya、正常屏幕、布局未锁定、大纲视图层、无折叠或额外停靠页。屏幕切换、文件选择、编辑、拖放及模态操作时拒绝。按 UI 单位预留两侧可操作尺寸。原区域保留原有编辑器历史。新副本仅保留自己的大纲和区域，搜索、过滤、滚动分别编辑。不会合并历史或把旧页签当副本。

仅分割成功后，两份 SpaceOutliner_Runtime 共享一个不可随区域复制的配对记录。以屏幕会话 ID、窗口 ID、两侧区域身份及方向校验。查找只检查当前屏幕确实存在的区域，令牌内区域值只用于比较。配对失去一个持有者即可重新分割，文件重载不重建配对。单栏须仍为原始两侧、同方向完整共边、两侧均为有效视图层大纲，被移除侧必须只有一个 SpaceLink；不调邻区猜测、不裁切或吞并其他面板。用户操作过导致失配时仍可使用原生布局工具。保留布局操作原生通知，无额外撤销或个人设置。
