# File · 创建引用与引用编辑器（Blender 链接库）

Maya 2026 的 startup/defaultRunTimeCommands.mel 以 CreateReference 打开 projectViewer Reference，ReferenceEditor 打开独立引用管理面板。此处只对应当前 .blend 的原生链接与库浏览，不提供 Maya 命名空间、引用编辑历史、预加载或格式转换。

- file.create_reference 调用 wm.link 的 INVOKE_DEFAULT，不给路径、文件列表或执行参数。wm_files_link.cc 的 invoke 仅打开文件选择器，链接对象、实例化、相对路径、确认和撤销全部交由原生操作。选项在文件浏览器内，无独立的 Maya CreateReferenceOptions 对话框。保留旧 file.link 的原生语义。
- file.reference_editor 经 menubar_actions._open_editor 创建独立大纲窗口。仅当当前工程含库，且能唯一识别本次新建的单区大纲，才在该窗口使用 LIBRARIES 模式和 LIBRARY 类型过滤。已有大纲、场景选择和过滤器不变。无法唯一确认新窗口不猜；设置失败仅关闭确定由本次创建的窗口。
- tree_display_libraries.cc 保留 Current File 根和直接、间接库层级；同一库可出现多处。原生右键操作仍可写入工程或重新加载，需用户另行主动选择。本入口不解析磁盘、不自动重定位、重载或保存。普通独立编辑器布局遵循 Blender 保存规则。
- 热盒走现有 hotbox_files 延迟至释放、核对来源后再 run。顶栏直接调用。只接受真实当前窗口、场景、视层、工作区和未锁定的原生交互，编辑模式由 wm.link.poll 拦截。无文件写入、路径记录或另建文件浏览器逻辑。

## CreateReferenceOptions · 本次链接选项

本机 Maya 的 fileOptions2 在文件选择前显示引用选项。file.create_reference.options 独立弹出本次 Blender 链接参数，共用普通链接的可用性判定，不改普通主行。wm_files_link.cc 的 wm_link_append_properties_common 和 wm_link_append_flag 提供自动选择、放入活动集合、实例化集合、为独立物体数据创建实例。初值读取 wm.link RNA，按 filesel.cc 的默认逻辑从文件路径偏好读取相对路径。未保存时提示相对路径需要工程路径作为基准。全部仅属当次对话框，不写首选项。

wm_operators.cc 的 dialog_exec_cb 先关闭确认框再执行。执行时再次核对窗口、屏幕、工作区、场景、视图层、活动集合和工程路径，失效、取消及直接 EXEC 均不开浏览器。确认只把五个布尔值交给 wm.link 的原生文件选择器，参数还可以在浏览器侧栏调整，实际执行与撤销由原生链接继续管理。没有异步补调、自动链接或额外撤销。

待验未保存工程取消链接、主动链接及撤销、无库、缺失库和多级库、已有大纲过滤保留、热盒切窗失效、关闭独立窗口、相对路径偏好两种初值、五项带入、逐级取消、选项期间切活动集合及再次打开默认值。开发阶段未执行。
