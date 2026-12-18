# Windows 与热盒的常规编辑器

基线 67f3e4a300c。主菜单已有 properties.attribute 和 properties.channel，经 menubar_actions 与 property_navigation 进入右侧页或原生兼容导航。Tool Settings 在该菜单无绑定。热盒三项都缺。保留原有主菜单 ID，增加 properties.tool_settings。热盒只接受三个固定行、原始 Maya 命令与对应动作，不向它开放一般菜单动作。Python 和 C++ 双向约束行与动作，排除子项，保留 W/E/R 专属 view.tool_settings 的校验及切回语义。

沿用当前源视窗，复用已有侧栏和 view3d.axismeld_show_tool_settings 只显示路径，对已有工具的选择、建模和变换都可用。重复打开不关闭、不创建窗口，不替用户选择工具。锁定工作区只允许在展开的侧栏切页。沿用 Area.axismeld_toolkit_detached 已有的同窗族原生标签遍历，增加三个只读布尔值，防止在独立停靠或浮动页存在时另开同一页。不根据名称、宽度或旧历史猜测脱离状态。保持 Blender 原生菜单、属性导航、快捷键。热盒只从 Maya 视窗调用这些页。

switch03 经主菜单和热盒命令分别打开各页，重复打开工具设置保留原页。锁定时已展开侧栏可换页且宽度不变，收起后不能强开，未新建窗口。分离标签、浮窗、原生兼容模式及 W/E/R 联动留到 L02 和 L03。
