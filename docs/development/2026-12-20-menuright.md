# R533 主菜单命令行右键加入个人标记菜单

## 采用现有按钮上下文

普通下拉菜单的右键命中由 interface_handlers.cc 的菜单事件分支交给指针下按钮。仅菜单外的右键走关闭或回到父菜单。按钮上无修饰右键按下时，popup_context_menu_for_button 先于禁用按钮的通用退出处理。interface_context_menu.cc 的 set_layout_context_from_button 会复制按钮的 context store，在绘制 UI_MT_button_context_menu 及其 Python 扩展时设置该上下文，随后恢复旧上下文。无需修改 C++，不增加手势、事件拦截或重复菜单。

## 接入位置

在 space_axismeld_menubar.py 正文 body.operator 创建 AXISMELD_OT_menubar_execute 之前，仅针对实际 command 且有命令键和目录 ID 的项调用 body.context_string_set('axismeld_menu_marking', '#' + node['id'])。只给正文子布局，避免向同排开关、选项格、子菜单和分隔行传播。已有 op.axismeld_shelf_key 是操作器属性，用于工具架动作，不能代替右键上下文。

space_axismeld_layout.py 已将 _status_context 追加至 UI_MT_button_context_menu。与 axismeld_toolbox_add 同级读取新字符串，限定 Maya 布局，按 bar._NODES 和个人标记菜单白名单确认命令。运行时再次解析来源，不能将目录字符串作为任意命令执行。右键菜单也可能出现在当前不可执行的行，不能仅凭右键命中推断可加入。命令绑定与执行分离。

## 边界

shelf_button_event 只处理 Ctrl+Shift+左键与中键，保留既有工具架及撕下菜单路径。菜单标题、菜单外、饼菜单取消和有修饰的右键均维持原义。此项只需 Python 接入，不交空的原生补丁。
