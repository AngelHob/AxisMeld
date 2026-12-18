# 编辑 → 最近命令列表

原目录 maya.common.edit.recent_commands_list 标记为会话动态项。在 Maya 预设的主菜单和热盒的编辑菜单中按精确 ID 换成同源子菜单，提示“最近执行的可重复热盒命令”。复用 hotbox_runtime.recent.items() 排序和 COMMANDS 译名。空历史显示本次会话暂无命令，无来源或当前不可用的项置灰。记录仍限定于热盒同步成功、允许重放的语义命令，最近在前、去重、最多十项；不收集普通菜单、快捷键、原生操作器历史、对象名、文件路径或参数。

子菜单绘制时锁定窗口、屏幕、场景、视层、区域和视区。点击复查 Maya 预设、原槽位、语义 ID、SUPPORTED_COMMANDS 与 command_policy，按 menubar_runtime._from_token 和 _override 进入原窗口的 3D WINDOW，再用 hotbox_runtime.dispatch 在当前选择上重放，沿用可用性、入史及撤销规则。来源失效或历史重排时拒绝，不重找同名项。仅通过声明式的内部按钮调用，不把任意热盒命令放进 menubar_runtime.CORE_COMMANDS。

保留 menubar_catalog.py:158–162、menubar_native.py:19、35–37 的撤销历史、重复历史、菜单搜索及受开发者设置限制的操作搜索。原生 Blender 默认 F3 是菜单搜索。Maya 预设在 3D 视窗沿用 F3 切换绑定菜单集（commands.py:16），搜索仍走编辑菜单和底栏。[Maya 编辑菜单](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-8AB8C493-9FC7-437C-82F5-323904ECA9DF) 与热盒访问同一列表。热盒编辑菜单按现有最近命令逐项构建，另分配节点标识，保留中央左侧入口、原有快捷键和原生菜单。静态清单保留动态占位。

实窗 axismeld_native_modeling.py --only recent 先执行全选与清空，确认两个热盒入口的顺序相同。菜单重放全选后置顶，旧槽位因命令不匹配被拒，菜单展开后可取消。换模式、跨窗口和重启留在 L02。
