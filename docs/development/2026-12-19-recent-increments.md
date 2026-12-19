# File · Recent Increments

Maya 2026 startup/FileMenu.mel 的 buildIncrementalSaveMenu 从场景增量目录构造列表。AxisMeld 只筛选 Blender 的 G.recent_files，保留最近使用顺序。不枚举文件夹、不解析文件内容判断来源，无法证明某条路径一定由增量保存产生。菜单明确说明按当前文件名筛选，未保存、无结果各有提示。

按 wm_files.cc 的 Increment and Save 及 BLI_path_sequence_decode/encode，取扩展名前最后一段十进制数字。以较小编号的前缀、后缀和最小宽度重新编码较大编号，再用原生规范化路径比较，目录、扩展和数字两侧文本须匹配。允许 shot09_final.blend 到 shot10_final.blend 和 99 到 100 的自然进位，不把 01 与 002 混为同一宽度。未编号当前文件按原生无补零起点匹配。历史未编号基础文件不是增量，不列入。越界的数字串不充作有效版本。排除当前路径、备份扩展和过长路径。

独立 TOPBAR_MT_axismeld_recent_increments 复用原 Recent 单项绘制。普通 Open Recent 不过滤，也不改清空列表或搜索。新菜单首屏限 20 条，超出时“更多”只搜索同一增量菜单，不提供清空历史。选中仍走 WM_OT_open_mainfile 的 InvokeDefault、原生脚本信任策略和未保存确认。筛选只处理字符串；显示按钮时沿用原生信任检查，悬停时原生 tooltip 可读取该文件元数据或提示缺失。

待验未保存、空历史、补零与进位、编号后缀、目录中有数字、同名不同目录、备份、缺失路径、超过 20 条、用户未保存提示及普通最近文件菜单。开发阶段不运行验证。
