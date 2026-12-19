# Mesh Display 顶点烘焙集

顶栏和空格热盒共同使用现有 Vertex Bake Sets 分隔线及原行。Prelight (Maya) 的固定 RTC 实为 PreflightPolygon，方格为 PreflightPolygonOptions。分别把 color.prelight 与 color.prelight_options 传给 axismeld.vertex_prelight 的 options=False / True。两者都先显示确认窗口，仅在当前场景已使用 Cycles、空闲且选中符合条件的单用户网格时允许启动。确认后原生异步烘焙写入新浮点颜色属性，旧层与渲染引擎保留。

AssignNewSet 与 EditAssignedSet 对应 color.bake_set_new / color.bake_set_edit。Assign Existing Set 无 RTC，保留该动态子菜单，只提供固定的“选择现有烘焙集…”子项 color.bake_set_assign。三个命令经 axismeld.vertex_bake_set 的 CREATE、EDIT、ASSIGN 在场景中管理预设和物体分配，不立即烘焙。用户名称和成员仅在对话框解析，不进入热盒快照、命令或原生白名单。

五项都限制物体模式、来源 3D 窗口、局部可编辑网格。复用对应模块的 COMMAND_POLLS 和注册，明确拒绝非交互执行，禁止最近命令重放。保留顶点色关键帧未适配限制。待集中验收时确认非 Cycles 禁用原因、五个窗口取消无写入、空集和已有集分配，以及原层保留。
