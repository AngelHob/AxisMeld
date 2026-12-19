# 网格编辑模式的 H

Maya 2026 的 others/toggleVisibilityAndKeepSelection.mel 区分当前组件可见性，并在空选时显示高亮对象隐藏的组件。Blender 隐藏会清除相应选择，因此只适配常用的两步。选中点、边或面时执行 mesh.hide(unselected=False)。空选且有隐藏组件时执行 mesh.reveal(select=False)，显示该编辑网格的所有隐藏组件，包括此前用其他入口隐藏的部分。不缓存上一批，不模拟 Maya 保持隐藏组件选中。

display.toggle_visibility 的 EDIT_MESH 分支调用 axismeld.toggle_component_visibility。只处理当前普通三维视图中单个可见、本地可编辑的活动网格。局部视图（含面独显）、局部集合、多物体编辑和冲突模态交回原快捷键路径。按键外层应在消费事件前调用 allowed(context)，不支持时放行。沿用 Blender 的网格共享隐藏状态，不修改独显掩码。保留独立隐藏、显示以及 Ctrl+Alt+H，不注册键图。

菜单轮询只看上下文，不枚举网格。执行时采用 Mesh 的三个选择计数，残留选中标记也不会误走全部显示。editmesh_tools.cc 的 edbm_reveal_exec 即使无隐藏也返回 FINISHED，故仅在空选执行时按点、边、面短路读取 BMesh 隐藏位，没有隐藏则取消，避免空撤销。外层操作器负责单步撤销，原生执行沿用 editmesh_utils.cc 的隐藏传播和选择刷新。

待验点边面连续 H、既有隐藏组件、空操作撤销、独显与多网格后备、快捷键覆盖及原显示入口。开发期间不运行。
