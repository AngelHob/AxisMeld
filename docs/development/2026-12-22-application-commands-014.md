# 0.1.4 主菜单命令对账（#40）

以 app-inv1 导出的 application-menu-inventory.csv 的 ID 列与 commands.COMMANDS 差集为基准。补齐 Object 模式独立操作、工具和可公开调用的两个饼菜单。只复用当前源视窗 adapter 的资格校验、调用和撤销，不创建鼠标目标、热盒释放或键盘会话。新组追加到所属菜单，既有命令顺序不动。

- 12 条直连。Mesh 下的物体填洞、挤出、体素重构修改器选项，Mesh Display 下的单物体软硬边显示、硬化、软化、按角度处理和角度选项，Mesh Tools 下的两种对象态环切，Modify 下的变换方向和轴心饼菜单。原有环切工具主体只支持编辑态；显示命令限定一个选中网格，区别于 Display 中按视图作用范围开关。
- 26 条已有等效入口。时间动作复用 Playback 的 animation.prev_key、next_key、prev_frame、next_frame、start、play 和 stop。File 创建引用已使用 file.link 对应 wm.link。Insert 切换轴心已有 selection.mask_shared_pivot，按模式调用对象或组件轴心并使用 from_menu 与 toggle。F2 至 F6 对应已有菜单集选择器。
- 已有对象入口包括 mesh.triangulate、quadrangulate 与选项，mesh.subdivision_modifier、mirror_geometry、reduce_modifier 与各自选项，mesh.remesh_modifier。四种修改器的初始参数与热盒一致。tool.mesh_append、mesh_poly_build 和 mesh_knife 在对象态由 modeling_adapter.resolve 直接转给已有对象工具。
- 20 条为真实手势，见下表。键位为初始默认值，实际按用户当前键位。布局切换在 adapter 内要求 keyboard_tool_session，不在顶栏伪造。两种遮罩的具体叶命令已在 Select 下列出。

| 命令 | English | 中文 |
| --- | --- | --- |
| context.component_hotbox | Right-click a mesh for its component menu | 右键网格打开组件菜单 |
| context.conversion_hotbox | Ctrl + right-click to convert a mesh selection | Ctrl + 右键转换网格选区 |
| context.create_hotbox | With no object selected, Shift + right-click empty space to create | 物体模式取消选择，Shift + 右键空白处创建 |
| context.modeling_hotbox | Shift + right-click a mesh or selected Bézier controls for modeling | Shift + 右键网格或已选贝塞尔控制点打开建模菜单 |
| context.tool_hotbox | Ctrl + Shift + right-click for the active tool menu | Ctrl + Shift + 右键打开当前工具菜单 |
| create.repeat_under_mouse | Shift + G repeats the last mesh primitive at the pointer | Shift + G 在指针处重复创建上次的网格基本体 |
| hotbox.open | Hold Space for the view hotbox | 按住空格打开视图热盒 |
| hotbox.personal_1 | Assign a key to custom menu 1, then hold it and left-drag | 为自定义菜单 1 指定按键，按住并用左键拖动 |
| hotbox.personal_2 | Assign a key to custom menu 2, then hold it and left-drag | 为自定义菜单 2 指定按键，按住并用左键拖动 |
| hotbox.personal_3 | Assign a key to custom menu 3, then hold it and left-drag | 为自定义菜单 3 指定按键，按住并用左键拖动 |
| hotbox.personal_4 | Assign a key to custom menu 4, then hold it and left-drag | 为自定义菜单 4 指定按键，按住并用左键拖动 |
| panel.next_arrangement | Use the assigned key in the unchanged, unlocked layout after a merge | 合并后保持布局不变且未锁定，按已指定的键切换到下一布局 |
| panel.previous_arrangement | Use the assigned key in the original unsplit pane | 在原有未拆分窗格内按已指定的键返回上一布局 |
| time.virtual_slider | Hold K and middle-drag horizontally to scrub time | 按住 K 并用中键水平拖动调整时间 |
| tool.component_mask | Hold Shift + Q and left-click for the component mask menu | 按住 Shift + Q 并单击左键打开组件遮罩菜单 |
| tool.polygon_mask | Hold Alt + Q and left-click for the polygon mask menu | 按住 Alt + Q 并单击左键打开多边形遮罩菜单 |
| transform.edit_pivot | Hold D and drag to move the origin or component pivot | 按住 D 拖动，调整物体原点或组件轴心 |
| view.orbit | Alt + left-drag to tumble | Alt + 左键拖动旋转视图 |
| view.pan | Alt + middle-drag to track | Alt + 中键拖动平移视图 |
| view.dolly | Alt + right-drag to dolly | Alt + 右键拖动推拉视图 |

## 验证结果

- 新用例先在 modeling.mesh 未出现对象组处失败，补齐后 axismeld_application_actions_test.py 7/7、axismeld_application_menu_test.py 4/4。前者验证注册分组、原始键、分派转交、无重复入口以及无手势转交，未模拟键盘会话。
- 旧清单 58 个差集命令与新增贡献 12、原有 21 个命令别名、5 个菜单集及 20 个手势的并集完全一致。21 个别名的目标逐一在旧清单中找到，播放和暂停分别核对。此项仅为离线清单对账。
- 额外运行 axismeld_menubar_integration_test.py 通过 10/11。历史热盒 common 指纹在 _restore_rc6_catalog 不符，移除本轮新增的 12 个注册和菜单贡献后仍出现相同差异。未改历史指纹，已转交集成端。未在本任务启动实窗。

## 交付前自审

菜单来源与可用性在执行前重查。FX 的原生属性页导航要求来源标识非空；打开独立编辑器只绑定原有窗口、屏幕、工作区和场景，不要求选中物体。界面锁定、失效来源、无目标、空选区、禁用命令与原生取消保持静默。读取菜单状态、捕获和执行时抛出的异常记录命令标识和失败阶段，避免吞掉诊断，不打印来源凭据或场景数据。顶部动作的执行异常沿用外层操作者处理。

测试先在 FX 空标识及三个模块的异常诊断四处失败。修复后离线 application_actions 8 项、application_fx 6 项、application_subjects 10 项、application_menu 5 项通过。正常禁用与失效凭据不会记录异常。底层提供方若主动返回 CANCELLED，菜单保留该结果，不推定为异常。按项目中文词表核对，交付集成端 35 项标题、4 项不可用原因的中文建议；未修改共享词表，不代表已核验 Blender 内建翻译或实窗中文。
