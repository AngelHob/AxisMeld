# 工具交接只计入真实视口

左侧大纲切到 Tool 页后，分类页使用独立的 VIEW_3D 空间。area_layout_regions 只显示 UI 区域，保留的 WINDOW 不接受视口输入。工作区交接只检查 HIDDEN，顶部工具操作则直接按 WINDOW 数量判断，两者都可能把此类独立页计为第二个视口。

先在原持刀工作区测试增加 tool-page 情形，以个人快照重建目标工作区并激活 Tool 页，经预检返回，持刀切过去再切回，检查同一笔画和 Q 提交及撤销重做。只按已有 screen_dock_page 识别独立分类页，不用区域大小、当前可见性或名称猜测。真正多视区仍按原规则拒绝。按键、原生插件优先级和热盒几何不变。

三个脚本都由隔离运行器串行运行，分别传入 `--blender` 和独立的新 `--output` 目录。

1. 目标端用 `tests/python/axismeld_knife_workspace.py --case tool-page`。
2. 源端用 `tests/python/axismeld_knife_project_click.py --case tool-source`，在原工程工作区菜单点击用例中，先将源工作区的左侧页签切到 Tool。检查 Ctrl+D 产生的未切副本、选择工程工作区、Q 提交和撤销。
3. 真实多视区拒绝沿用 `tests/python/axismeld_knife_workspace_ambiguous.py`。

## 复制工作区

工作区复制会清空普通区域的分类栈。对于专用侧栏页，当前分类也是该区域的身份。仅在工作区复制完成后按同序布局、区域及空间核对来源，保留专用页已有标记并恢复原页分类名称。跳过不匹配项，不复制弱引用或运行时记录。以 duplicate-page 验证原始页、复制后的后台标签和激活后的 WINDOW。

## 0.1.1 旧包观察

1. 目标页 WINDOW 为 1×1，普通切换预检能往返。开始落刀后申请同一工作区，程序发出需结束切割的警告并停在源工作区。
2. 源页 WINDOW 为 1×1 时，点击工作区选择器没有菜单。普通大纲对照同点能弹出菜单，测试原先把选择器短名和窗口菜单长名比较，现按选择器名称检测，仍核对项目名称和实际点击。旧包普通大纲对照复跑已到 KNIFE_PROJECT_CLICK_OK，含 Q 提交与撤销。
3. 单独复制工作区前的 Tool 页分类为 Tool，detached 为 true。复制后同序后台页分类缺失，detached 为 false。
