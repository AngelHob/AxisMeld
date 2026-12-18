# 五区标记菜单编辑器

参考 Autodesk [Marking Menu Editor](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-9C43FD30-D92F-4035-9820-4C3FFDD8E211) 和 [Add a marking menu to the hotbox](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Customizing/files/GUID-108EB516-4913-4623-9A31-15582F983B1C.htm)。入口为窗口 → 设置／首选项 → 标记菜单编辑器，主菜单和空格热盒共享同一操作。首选项热盒页也可打开。

- 五个区域各自分配左、中、右键。中心沿用原 center_buttons 和原右键菜单集优先规则，外区默认仍调用本方向的 Maya 菜单。外区可以改用其他区域、视图环、自定义环或禁用。仅中心模式只响应中心分配。
- 提供四套可改名的八向个人菜单。按方位排列，方向可留空。命令来源为已登记并受上下文保护的 Blender 操作和内置区域命令。禁用方向保留遮挡，未分配方向不参与最近项猜测。没有脚本和字符串调用路径。仅用户明确应用时保存。
- 复用工作室/用户/会话配置及原子保存。zone_buttons 为 north.LEFTMOUSE 等 12 个键，值为菜单 ID 或 null。marking_menus 按 zone.custom1 到 zone.custom4 保存，每项有 label 和 actions，后者是 N、NE、E、SE、S、SW、W、NW 到内置操作 ID 或 null 的映射。配置只补必要差异。个人环至少有一个动作，允许复用固定方向模板。修改不影响旧菜单、插件、快捷键和工作区。
- 只把实际需要的菜单和键位交给热盒，个人配置文件本身不作为执行输入。旧格式缺字段时使用默认值。个人菜单项在释放时按命令和上下文重新判断，不记入最近命令。工具热盒、普通右键不采用区域设置。用户名称作为数据原样绘制。
