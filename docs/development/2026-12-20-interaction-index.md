# 主界面交互开发索引 · R251–R352

从操作入口查源码。轮次见[修改日志](../CHANGELOG.md)。下列按键指 Maya 布局与预设的默认行为，实际绑定从[命令定义](../../scripts/modules/axismeld/commands.py)追到[键图生成与冲突处理](../../scripts/modules/axismeld/keymap.py)。用户改键、禁用和原生占用可能改变入口。

| 窗口、菜单与热盒 | 先看哪里 | 接手时保留 |
|---|---|---|
| R251–261 浮窗侧栏拖手右键、页签双击回停 | [停靠和来源](../../source/blender/editors/screen/screen_dock.cc) | 优先原视区，保留拖动和手选目的地，窗口指针不入工程 |
| R284–288 个人标记菜单 1–4 | [编辑与绑定提示](../../scripts/modules/axismeld/marking_editor.py) → [按键分派](../../scripts/modules/axismeld/interaction_keys.py) | 默认未绑定，改键后按住并用左键划选；Space 五区仍可用 |
| R309–314 顶栏菜单上沿虚线 | [分离窗口](../../scripts/startup/bl_ui/space_axismeld_menu_palette.py) → [原生菜单](../../scripts/startup/bl_ui/space_axismeld_palette_host.py) | 同源同目录复用窗口；Ctrl+Shift 单击可收藏正文，不执行原命令 |
| R318–322 Space 热盒上沿虚线 | [目录匹配](../../scripts/modules/axismeld/hotbox_tear.py) → [实时快照](../../scripts/modules/axismeld/hotbox_runtime.py) | 只响应单击，目录和命令必须匹配；来源丢失需显式重连 |
| R315–317、323–324 中键单击菜单标题 | [主菜单重复](../../scripts/modules/axismeld/menu_repeat.py) · [视区重复](../../scripts/modules/axismeld/panel_repeat.py) | 仅重用允许的动作，视区设置随来源；中拖仍平移标题栏，G 独立 |

| 数值输入与右侧双区 | 先看哪里 | 接手时保留 |
|---|---|---|
| R257–269 顶部 XYZ 相对变换 | [物体轴心](../../scripts/modules/axismeld/quick_transform.py) · [组件分岛](../../scripts/modules/axismeld/quick_components.py) | 按目标欧拉顺序，父子不重复变换；各自原点交原生分岛 |
| R261–268 通道盒粘贴键、显示名称 | [粘贴](../../scripts/modules/axismeld/channel_key_clipboard.py) · [名称设置](../../scripts/startup/bl_ui/space_axismeld_channel_controls.py) | 默认按目标值接续，可保留源值；隐藏名称空间不改真实名称 |
| R280–283 层列表扫过眼睛列 | [按钮事件](../../source/blender/editors/interface/interface_handlers.cc) · [双区裁剪](../../source/blender/editors/interface/interface_axismeld_channels.cc) | 只作用于下区可见行，不串到上区或渲染开关 |
| R325–329 显示 → 属性、自定义筛选 | [行掩码](../../scripts/startup/bl_ui/space_axismeld_dock.py) → [个人条目](../../scripts/startup/bl_ui/space_axismeld_channel_presets.py) | 反转按实际可见行，仅完整两类可命名；删除条目保留显示 |
| R325–329 Shift 连选或纵拖物体数值格，Ctrl+Shift 增减 | [输入事件](../../source/blender/editors/interface/interface_handlers.cc) | 按格换算单位，区分行名高亮、Ctrl 原生输入和 Alt 起手 |

| 摄影机、动画与节点 | 先看哪里 | 接手时保留 |
|---|---|---|
| R251–260 窗口 → 界面元素 → 切镜导航 | [摄影机段](../../scripts/modules/axismeld/camera_cuts.py) | 默认隐藏，取实际摄影机标记；前后段需自行改键，Ctrl+方向键留给原生 |
| R270–276、330–333 相机视图轻按或按住反斜杠，视图 → 摄影机设置 | [画框拖动](../../scripts/modules/axismeld/panel_views.py) · [辅助线](../../scripts/modules/axismeld/viewport_actions.py) | 未锁定时切换或平移缩放画框；区域图和光轴只改视区，三分线和中心线仍属共享相机 |
| R254–256、299–302 Ctrl+Alt+逗号或句号选键，曲线图按住 I 中拖插键 | [切换选键](../../scripts/modules/axismeld/step_selected_key.py) · [插键](../../scripts/modules/axismeld/graph_insert.py) | 切换需同窗唯一目标编辑器；插键不覆盖同帧键，不移动播放头 |
| R299–306 K 中拖浏览，Shift+S 加左键划选 | [编辑器键图](../../scripts/modules/axismeld/editor_keys.py) · [切线](../../scripts/modules/axismeld/key_tangent.py) | 摄影表轻按 K 仍选列；左侧关键帧、右侧切线，图表轻按 Shift+S 不插键 |
| R289–292 节点编辑器 1/2/3，逗号、句号、斜杠 | [插口显示](../../scripts/modules/axismeld/node_attributes.py) · [上下游选择](../../scripts/modules/axismeld/node_flow_select.py) | 折叠、仅已连、全部可用；分别选上游、下游、双向，不改链接 |

| 建模与雕刻 | 先看哪里 | 接手时保留 |
|---|---|---|
| R251–269 Shift+G 重复基本体，EP 曲线和圆弧逐点撤回 | [指针落点](../../scripts/modules/axismeld/repeat_pointer.py) · [退点](../../source/blender/editors/curve/curve_axismeld_arc.cc) | 重复只取受支持的原生参数；绘制中退格、Delete、Ctrl+Z 撤一点 |
| R270–276 Ctrl+Shift+Q 多边形构建、Ctrl+Shift+X 多切割、Shift+T 指定材质 | [模式交接](../../scripts/modules/axismeld/mask_return.py) · [选面指派](../../scripts/modules/axismeld/face_material_assign.py) | 空选只允许构建新网格；指派不覆盖已有槽和未选面 |
| R270–283、298 网格 1/2/3、PageUp/Down、Alt+3 | [细分预览](../../scripts/modules/axismeld/smooth_display.py) · [位移预览](../../scripts/modules/axismeld/displacement_preview.py) | 2 叠加原笼；级别键调整已有预览，Alt+3 逐项反转已有位移视口开关，勿当作单视区状态 |
| R293–297、306 方向键走选 | [网格拾取](../../source/blender/editors/mesh/editmesh_axismeld_walk.cc) · [控制网](../../scripts/modules/axismeld/pick_walk_control.py) | 多网格仅活动网格有选区时可用；曲线、曲面、晶格沿参数方向走选 |
| R307–310 雕刻按住 B/M 左拖、Ctrl+数字 | [占键处理](../../scripts/modules/axismeld/sculpt_keys.py) → [笔刷切换](../../scripts/modules/axismeld/sculpt_switch.py) | 分别调整大小和强度，轻按 B 仍开列表；原生 Ctrl+0 至 5 细分优先 |

| 插入与偏移循环边 | 先看哪里 | 接手时保留 |
|---|---|---|
| R334–347 网格工具或建模工具包双击设置 | [工具包](../../scripts/startup/bl_ui/space_axismeld_modeling_toolkit.py) → [工具设置](../../scripts/startup/bl_ui/space_toolsystem_toolbar.py) | 两种工具共用控件、参数独立；滑移边只跟随当前工具 |
| R334–340 左键按下锁边、拖动预览、默认松开提交 | [原生事件与宏回退](../../source/blender/editors/mesh/editmesh_loopcut.cc) · [距离](../../source/blender/editors/mesh/editmesh_axismeld_loop_distance.cc) | 相对、等距或多环均分；原生滑移和 Ctrl+R 保留 |
| R338–352 Shift 临时边流，Ctrl+Shift+右键当前工具环 | [根目录](../../scripts/modules/axismeld/tool_hotbox.py) → [直接调用](../../scripts/modules/axismeld/adapter.py) | 按实际活动工具区分插入与偏移；插入的多环均分不启用单环边流 |
| R341–347 关闭自动完成后点起止边、双击整环、Ctrl 单击移除 | [选段路径](../../source/blender/editors/mesh/editmesh_axismeld_loop_path.cc) | Enter、切工具或右键上划确认，Esc 取消；可选平滑角仅给新边 |
| R348–352 偏移循环边点中心边、拖动调宽度 | [双侧拓扑](../../source/blender/editors/mesh/editmesh_axismeld_loop_offset.cc) | 快速单击默认偏移一半，缺双侧可见四边带不退化为单侧；原生滑移仍可绕端点延伸 |

**交接边界**　本页索引截至 R352 的开发代码，不代表编译或实窗验收结果。后续按入口分别确认跨窗来源失效、用户改键让行、拖动取消与单步撤销；不要从按钮可见推断原生路径已生效。
