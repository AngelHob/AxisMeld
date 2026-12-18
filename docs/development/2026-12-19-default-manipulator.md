# 默认物体操纵器与显示工具

Maya 2026 的 startup/defaultRunTimeCommands.mel 以 setDefaultManip 0…4 执行五种设置。others/setDefaultManip.mel 对选中的 transform 写 showManipDefault。ShowManipulatorTool 通过 startup/initContexts.mel 的 ShowManips 上下文调用 showManip3D。Blender 没有 Maya 的节点操纵器。此处只提供按物体选择预设并显式切换原生工具的对应操作。

Modify → Transformation Tools → Default Object Manipulator 按当前物体模式可见可编辑选择记录 None、Move、Rotate、Scale 或 Transform。设置与清除仅在本次会话生效，不改工具、几何、选择、属性、工程、快捷键和撤销栈。使用 Blender ID.session_uid，不按名称或网格关联。清除会删除记录，不恢复上一个工具。复用 Blender 进程内递增的会话标识，在修改较多时回收已移除物体记录。重命名保留，复制不继承，另开文件不恢复。

Show Manipulator Tool 仅为选中项均有相同非空预设且允许显示活动工具的视区解析到固定的 wm.tool_set_by_id。沿用 adapter.is_tool_target 与现有视区交接，不接管选择监听，不强开视区操纵器，也不分配 T。菜单和热盒采用原中英文标签。空选择、混合、目标不可用时禁止触发工具交接。

统一整合时把 transform.default_manipulator_ 下的 none、move、rotate、scale、transform 作为 radio，混选不同预设不勾选。transform.show_manipulator 无状态。六项的主菜单 reason 取 spec.difference，将会话限制与混选规则提供给工具提示。旧灰表统一重建，保留参考表原值与其他工具。

待验包括两个物体分别记录不同预设、混选和清除不切工具、同选批量设定后显式切换、共享网格不同物体互不覆盖、隐藏操纵器和用户快捷键不变。所有验证后置。
