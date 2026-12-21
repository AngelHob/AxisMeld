# 主界面交互开发索引 · R251–R933

从操作入口查源码。轮次见[修改日志](../CHANGELOG.md)。下列按键指 Maya 布局与预设的默认行为，实际绑定从[命令定义](../../scripts/modules/axismeld/commands.py)追到[键图生成与冲突处理](../../scripts/modules/axismeld/keymap.py)。用户改键、禁用和原生占用可能改变入口。

## 0.1.1 更新

以下改动优先于旧布局说明。见[交互验收](../compatibility/2026-12-21-interaction-acceptance.md)与[试用版版本约束](2026-12-21-preview-version.md)。

| 入口 | 设计与实现边界 |
|---|---|
| R926–927 建模 | [按工具切换菜单](2026-12-21-mesh-current-menus.md) · [Shift+右键响应](2026-12-21-modeling-hotbox-latency.md) |
| R928–930 工具和窗口菜单 | [固定工具栏](2026-12-21-window-toolbox.md) · [工具列表](2026-12-21-toolbox-tools.md) · [分离菜单](2026-12-21-menu-palette-parity.md) · [唯一大纲](2026-12-21-single-outliner.md) |
| R931 3D 视区 | [标题栏](2026-12-21-editor-selector.md) · [F 聚焦](2026-12-21-frame-empty-selection.md) · [局部视图与热盒](2026-12-21-local-hotbox-views.md) · [变换读数](2026-12-21-transform-readout.md) |
| R932 属性与侧栏 | [常用页及原生侧栏](2026-12-21-common-properties.md) · [分栏命中](2026-12-21-channel-stack-properties.md) · [大纲与工具设置](2026-12-21-outliner-tool-tab.md) |
| R933 窗口布局 | [三种区域、浮动和回并](2026-12-21-editor-containers.md) · [原生停靠实现](../../source/blender/editors/screen/screen_dock.cc) |

## 既有入口

| 窗口、菜单与热盒 | 先看哪里 | 接手时保留 |
|---|---|---|
| R251–261 浮窗侧栏拖手右键、页签双击回停 | [停靠和来源](../../source/blender/editors/screen/screen_dock.cc) | 优先原视区，保留拖动和手选目的地，窗口指针不入工程 |
| R284–288 个人标记菜单 1–4 | [编辑与绑定提示](../../scripts/modules/axismeld/marking_editor.py) → [按键分派](../../scripts/modules/axismeld/interaction_keys.py) | 默认未绑定，改键后按住并用左键划选；Space 五区仍可用 |
| R309–314 顶栏菜单上沿虚线 | [分离窗口](../../scripts/startup/bl_ui/space_axismeld_menu_palette.py) → [原生菜单](../../scripts/startup/bl_ui/space_axismeld_palette_host.py) | 同源同目录复用窗口；Ctrl+Shift 单击可收藏正文，不执行原命令 |
| R318–322 Space 热盒上沿虚线 | [目录匹配](../../scripts/modules/axismeld/hotbox_tear.py) → [实时快照](../../scripts/modules/axismeld/hotbox_runtime.py) | 只响应单击，目录和命令必须匹配；来源丢失需显式重连 |
| R315–317、323–324 中键单击菜单标题 | [主菜单重复](../../scripts/modules/axismeld/menu_repeat.py) · [视区重复](../../scripts/modules/axismeld/panel_repeat.py) | 仅重用允许的动作，视区设置随来源；中拖仍平移标题栏，G 独立 |
| R518–526 热盒短按、个人标记子环 | [短按](2026-12-20-hotbox-tap-action.md) · [名称](2026-12-20-marking-labels.md) · [子环](2026-12-20-marking-branches.md) | 短按四视图独立开关。个人子环可取工具架按钮，检查循环、展开深度与当前按键归属 |
| R527–537 空格菜单重复和收藏 | [中键](2026-12-20-hotbox-title-mmb.md) · [视区](2026-12-20-panel-to-shelf.md) · [菜单集](2026-12-20-workflowshelf.md) | 标题中键按来源重复，Ctrl+Shift 左键收藏正文，保留其他菜单和拖动手势 |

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

| 视区、切镜与拍屏 | 先看哪里 | 接手时保留 |
|---|---|---|
| R358–363 视图 → 摄影机设置 → 胶片轴心，跟随场景摄影机 | [辅助线](../../scripts/modules/axismeld/viewport_actions.py) · [局部视角备份](../../scripts/modules/axismeld/sequence_view.py) | 滚转中心固定在视区中心，区别于光轴和画框中心。退出跟随优先还原，失效时固定当前镜头 |
| R364–367 跟随视区 → 切镜，按标记、摄影机或帧查找 | [区段与快捷键](../../scripts/modules/axismeld/camera_cuts.py) | 跳帧涉及全场景，可能切换渲染摄影机。3D 视图前后切镜键默认停用，独立于时间轴 |
| R368–372 实体着色 → 双面照明、硬件雾选项 | [视区开关](../../scripts/modules/axismeld/viewport_actions.py) · [雾参数](../../scripts/modules/axismeld/viewport_fog.py) | Studio 单面照明仍绘制背面。雾按片元深度计算，应用到全部只复制开关 |
| R373–379 着色 → 包围盒 | [着色切换](../../scripts/modules/axismeld/flat_viewport.py) · [指针落点](../../scripts/modules/axismeld/repeat_pointer.py) | 普通网格只拾取框边与原点，框内可穿过。吸附与 Live 同样避开被替代的实体，切着色或编辑模式退出 |
| R380–387 显示 → 视口、拍屏显示 | [粒子分类](../../scripts/modules/axismeld/viewport_roles.py) · [覆盖副本](../../scripts/modules/axismeld/playblast_display.py) → [拍屏确认](../../scripts/modules/axismeld/window_playblast.py) | 旧预设不改粒子标记与实例位。拍屏沿用来源叠加总开关，帧号只写输出副本，场景图像戳优先 |

| 窗口与热盒 → 关系编辑器 | 先看哪里 | 接手时保留 |
|---|---|---|
| R388–392 自定义插帧集与通道、修改器与顶点组 | [通道关系](../../scripts/modules/axismeld/window_key_links.py) · [遮罩关系](../../scripts/modules/axismeld/window_deformer_links.py) | 插帧集原生控件即时生效。遮罩须确认，只改已有修改器的组引用和反转，不改权重 |
| R388–392 力场权重、渲染通道 | [活动物体](../../scripts/modules/axismeld/window_field_weights.py) · [当前视图层](../../scripts/modules/axismeld/window_pass_links.py) | 面板的动力学关系共用力场入口。刚体世界和动态绘画仍走原生属性 |

| 四边形绘制与边界附加 | 先看哪里 | 接手时保留 |
|---|---|---|
| R393–411 Ctrl+Shift+Q，Y 或左侧最近工具槽恢复绘制（R422） | [新建低模](../../scripts/modules/axismeld/empty_poly_build.py) → [编辑条件](../../scripts/modules/axismeld/quad_guard.py) · [最近工具](../../scripts/modules/axismeld/toolbox_recent.py) | 仅选 Live 参考时另建低模，恢复时重判目标。原生 Poly Build 保留 |
| R393–411 左键放点，Shift 成面或松弛，中键微调，Ctrl 插环 | [手势分流](../../scripts/modules/axismeld/quad_stroke.py) → [局部几何](../../scripts/modules/axismeld/quad_geometry.py) · [算法来源与许可](2026-12-20-quaddraw.md) | Ctrl+中键取中点，保留自动焊接与编辑网格撤销 |
| R393–411、428–432、444 Tab 拖边、边角或四边带 | [延伸](../../scripts/modules/axismeld/quad_extend.py) · [参考投射](../../scripts/modules/axismeld/quad_surface.py) | 边模式补角不成立时回到单边延伸。真实偏移按世界距离，独立于低模显示偏移，禁背面时不穿透 |
| R412–422 附加到多边形，从开放边开始连续放点或接边 | [临时角点](../../scripts/modules/axismeld/append_polygon.py) → [构面](../../scripts/modules/axismeld/append_geometry.py) · [创建选项](../../scripts/modules/axismeld/create_polygon_options.py) | 切工具可确认，不适用时保留原生构建。逐边等分不拆面，附加只写已有活动 UV 层，创建默认不建层 |

| 工具手势与数值调整 | 先看哪里 | 接手时保留 |
|---|---|---|
| R353–357 滑动边中键拖动，Ctrl 临时解限 | [工具环](../../scripts/modules/axismeld/tool_hotbox.py) · [原生滑移](../../source/blender/editors/transform/transform_mode_edge_slide.cc) | 保留按下启动、释放确认。等距受限时整组按最短局部跨度停止，普通滑移和宏不改 |
| R423–432 连接工具 Ctrl+Shift+右键选参数，中键横拖，Enter 确认 | [拖动](../../scripts/modules/axismeld/connect_drag.py) → [预览与提交](../../source/blender/editors/mesh/editmesh_axismeld_connect.cc) | 分段 1–50，收拢按局部比例。空白右键完成仅成功后回选择，保留点路径与独立等分连接 |
| R433–443 基本体后 T，数值框中键拖改、Ctrl+Tab 换项 | [操纵器优先级](../../scripts/modules/axismeld/default_manipulator.py) · [视图内编辑器](../../source/blender/editors/interface/interface_axismeld_inview.cc) · [封装参数](../../scripts/modules/axismeld/modeling_common_ops.py) | 主动预设优先。标题菜单可恢复完整参数，F9 仍走原生 |
| R433–443 挤出选项 → 区域或逐面，厚度、偏移与分段 | [数值入口](../../scripts/modules/axismeld/extrude_options.py) → [侧壁与顶盖](../../source/blender/editors/mesh/editmesh_axismeld_extrude.cc) | 1–64 段，保留边、法线及世界轴方法。逐面零偏移可能重合，不处理全局自交 |

| 焊接、折痕与组件选择 | 先看哪里 | 接手时保留 |
|---|---|---|
| R444–456 目标焊接 → 多点、边界路径 | [路径配对](../../source/blender/editors/mesh/editmesh_axismeld_weld_path.cc) → [提交](../../source/blender/editors/mesh/editmesh_axismeld_weld.cc) | 仅同网格唯一配对，歧义或退化取消。保留 UV 时按原面角分组校正 |
| R444–456 折痕中键横拖，Ctrl+Shift+右键 → 集合 | [绝对与相对](../../scripts/modules/axismeld/crease_tool.py) · [组件集入口](../../scripts/modules/axismeld/crease_sets.py) | 权重 0–1，临时扩展只沿可见相连折痕边。集合记成员，局部视图与独显保留原生命令 |
| R457–469 建模工具包 → 组件、软选择、对称、快捷操作 | [工具包](../../scripts/startup/bl_ui/space_axismeld_modeling_toolkit.py) · [衰减与对称](../../scripts/startup/bl_ui/space_axismeld_toolkit_falloff.py) · [当前工具提示](../../scripts/startup/bl_ui/space_axismeld_toolkit_keys.py) | 与热盒、B 共用设置，区分世界变换轴和物体局部轴，提示跟随实际工具和改键 |
| R457–469 框选中 Alt 移框，Tab+左键临时拖选 | [临时手势](../../scripts/modules/axismeld/tab_stroke.py) → [原生选择](../../source/blender/editors/space_view3d/view3d_select.cc) · [遮挡策略](../../scripts/modules/axismeld/selection_depth.py) | 仅框选及 W/E/R 框选回退，保留短按搜索与四边形绘制 Tab。起点定增减，混合域空选优先点，外部遮挡限实体网格 |
| R470–475 软选择 → 全局及权重预览 | [工具包](../../scripts/startup/bl_ui/space_axismeld_toolkit_falloff.py) → [候选](../../source/blender/editors/transform/transform_axismeld_soft_targets.cc) → [暂存与提交](../../source/blender/editors/transform/transform_axismeld_soft_global.cc) | 需要原生全局撤销。外部顶点只在确认后写入，每个更改的 Mesh 必须标记几何更新以参与同次撤销。独立轴心、非工具拖动和不安全的目标不向外扩展 |

| 软选择、组件与选择掩码 | 先看哪里 | 接手时保留 |
|---|---|---|
| R476–479 B＋左右向拖动、衰减与色带 | [工具包](../../scripts/startup/bl_ui/space_axismeld_toolkit_falloff.py) · [衰减](2026-12-20-softprofile-controls.md) | 左键相对原半径，中键从零开始，保留已有 B 短按。设置按视区存放 |
| R480–485 Shift 拖动 W/E/R 手柄 | [入口](../../source/blender/editors/transform/transform_ops.cc) → [复制与挤出](2026-12-20-shift-transform.md) · [变换临时数据](2026-12-20-softbatches.md) | 按手柄确定轴、平面和中心。复制与挤出独立启用，边界链和面组用自己的拓扑条件。局部退化保护无法排除远处相交 |
| R505–508 Shift 双击、方向键 | [拾取](../../source/blender/editors/mesh/editmesh_select.cc) · [定向选择](../../source/blender/editors/mesh/mesh_axismeld_span.hh) · [方向键](../../scripts/modules/axismeld/pick_walk.py) | 双击以首击所属网格和当前视区掩码为准。多编辑物体走选合并读取可见性，活动物体可空选。保留上下扩缩回退 |
| R509–511 Shift＋Q 点子环 · 细分控制笼点 | [点域](../../scripts/modules/axismeld/cage_points.py) · [按键提示](../../scripts/startup/bl_ui/space_axismeld_toolkit_keys.py) | 只拾取细分预览上的真实控制点。方向与快捷键提示基于用户键图，原键图停用时不宣称有绑定 |

| 大纲、通道盒与属性编辑器 | 先看哪里 | 接手时保留 |
|---|---|---|
| R486–489 大纲中键拖动 | [树](../../source/blender/editors/space_outliner/outliner_dragdrop.cc) → [父级](2026-12-20-treeparent.md) · [同级位置](2026-12-20-treesort.md) | 中键移父级、Shift 跨集合复制，已有集合关系保留，树排序限自定义排序 |
| R490–494 通道盒选择点、右栏平移 | [点行](../../scripts/startup/bl_ui/space_axismeld_channel_points.py) · [分区](2026-12-20-stackpan.md) | 局部 XYZ 一次只改一个显式目标，大选区需刷新。上下不可折叠，独立滚动 |
| R495–504 属性页签和图钉 | [页签](../../scripts/startup/bl_ui/space_axismeld_attribute_tabs.py) · [固定](../../scripts/startup/bl_ui/space_axismeld_attribute_pin.py) | 滚轮和右键列表共用身份与顺序。固定页只向绑定对象写入，依赖当前选择的控件保留在普通页 |
| R512–517 属性编辑器菜单 | [菜单](../../scripts/startup/bl_ui/space_axismeld_attribute_menus.py) → [焦点](2026-12-20-attribute-focus.md) · [排除](2026-12-20-attrfilter.md) · [额外属性](2026-12-20-attrextra.md) | 查看、固定和场景选择相互独立。通道盒跳转只恢复目标类型，额外属性不编辑插件注册字段 |
| R538–545 组件行与数值剪贴 | [单元格](2026-12-20-channel-cells.md) · [贝塞尔](2026-12-20-bezierpoints.md) · [剪贴](2026-12-20-point-clipboard.md) | 当前页的矩形选区、同轴写入和相对值共用点快照。形态键、控制柄与原生单位独立处理 |
| R546–555 形状入口与显示层 | [形状](2026-12-20-channel-shape-link.md) · [播放](2026-12-20-layer-playback.md) · [T/R](2026-12-20-layer-type-display.md) | 播放标记只在会话中生效。禁止选择和模板状态跟随集合，作用于共享场景 |
| R556–564 显示层批量命令与线框色 | [播放多选](2026-12-20-playback-multiselect.md) · [清空](2026-12-20-emptylayers.md) · [删除](2026-12-20-deleteplan.md) · [线色](2026-12-20-layer-drawing-colors.md) | 清空只处理直接关系，删除仅限合规叶层。多归属颜色冲突时保留原色，不改材质 |
| R565–569 层名中键拖动 | [布局](2026-12-20-layer-row-layout.md) · [落点](2026-12-20-layer-track-order.md) · [移动](../../scripts/startup/bl_ui/space_axismeld_row_order.py) | 显示层只排序同级行，动画页真实移动一条 NLA 轨道。反向显示时按屏幕上下换算 |
| R570–572 工具架双击 | [第二动作](2026-12-20-shelf-double-action.md) | 仅使用登记的内置命令，保留首击与自定义工具架 |
| R573–580 视区吸附 | [状态行](2026-12-20-status-snap.md) · [曲线](2026-12-20-curvesnap.md) · [W 菜单](2026-12-20-snaphotbox.md) | 当前视区单目标，按住 X/C/V 临时切换，释放后恢复 |
| R581–584 中心与轴心 | [投影中心](2026-12-20-move-center.md) · [D / Insert](2026-12-20-pivottarget.md) | 仅普通移动使用前后表面的中点。编辑轴心保留原目标 |
| R585–588 菜单交换 | [独立文件](2026-12-20-marking-menu-files.md) · [复制](2026-12-20-ringcopy.md) | .axmmenu 只存受支持的配置，不执行外部脚本 |
| R589–596 多切割 | [首点和连续点](2026-12-20-multicut-held-targets.md) · [空闲删边](2026-12-20-multicut-edge-entry.md) | 已在画线时优先退点，空闲时只溶解可确定的内部边 |
| R597–604 自定义菜单 | [下方命令列表](2026-12-20-marking-list.md) · [视区命令](2026-12-20-marking-viewport.md) | 盲划持续按方向识别。仅可见列表接收直接指向 |
| R605–613 变换 | [Shift 拖动](2026-12-20-shiftmagnet.md) · [独立步进](2026-12-20-transform-step-snap.md) · [浮窗来源](2026-12-20-tool-window-source.md) · [菜单同步](2026-12-20-snap-menu-contract.md) | 视区按工具保留步进设置。显式吸附目标优先，数值录入交给原生变换 |
| R614–615 工具设置 | [中键步进](2026-12-20-stepclick.md) · [工具包](2026-12-20-stepkit.md) | 共用 W/E/R 设置，从浮窗进入时认准来源视区 |
| R616–617 多切割退点 | [笔画](2026-12-20-kniferedo.md) · [按键](2026-12-20-cut-history-keys.md) | 只在可重放的笔画内前进，不调用场景重做 |
| R618–620 四视图 | [活动视图](2026-12-20-activepane.md) · [网格](2026-12-20-panegrid.md) · [面板来源](2026-12-20-quad-pane-source.md) | 明确指定的视图优先，其次是活动子视图 |
| R621–624 轮廓历史 | [追加](2026-12-20-appendredo.md) · [曲线](2026-12-20-curveredo.md) · [建面](2026-12-20-polygonredo.md) · [按键路由](2026-12-20-point-history.md) | 草稿内撤回与重做都不改全局撤销栈 |
| R625–632 快捷键编辑 | [按键分配](2026-12-20-hotkey-assign.md) · [占用](2026-12-20-keyoccupancy.md) · [搜索](2026-12-20-keysearch.md) · [新绑定](2026-12-20-unbound-keys.md) | 真实键图分模式查找。只有应用时修改，保留原生管理入口 |
| R633–636 热盒快捷键 | [查键](2026-12-20-keyhint.md) · [留白](2026-12-20-shortcutink.md) · [可见列表](2026-12-20-hotbox-key-hints.md) | 随菜单快照刷新，空位不足转入悬停说明，不扩展菜单 |
| R637–641 建面和切割 | [创建](2026-12-20-polysnap.md) · [追加](2026-12-20-appendsnap.md) · [多切割](2026-12-20-knifehistory.md) · [吸附查询](2026-12-20-draw-point-query.md) · [重做](2026-12-20-stroke-redo-map.md) | 绘制过程复用原生吸附，未完成笔画保留操作历史 |
| R642–645 贝塞尔手柄 | [锚点](2026-12-20-evenanchor.md) · [变换](2026-12-20-evenmove.md) · [曲线菜单](2026-12-20-beziermenu.md) · [长度模式](2026-12-20-bezier-length-mode.md) | 持续等长仅明确开启，保留单次匹配 |
| R646–649 大纲主菜单 | [类型](2026-12-20-treeshow.md) · [标题栏](2026-12-20-treeheader.md) · [连选](2026-12-20-treecontrol.md) · [显示与面板](2026-12-20-outliner-main-menus.md) | 原生模式不换标题栏 |
| R650–654 大纲标记 | [对象](2026-12-20-outlineprops.md) · [树](2026-12-20-outlinetree.md) · [菜单](2026-12-20-outlineobjects.md) · [颜色](2026-12-20-outliner-labels.md) · [定位](2026-12-20-outliner-focus-key.md) | 隐藏和颜色仅作用于大纲，F 定位所选路径 |
| R655–656、658 大纲窗口 | [区域](2026-12-20-treesplit.md) · [材质行](2026-12-20-treematerial.md) · [窗口布局](2026-12-20-outliner-window-layout.md) | 只收回相邻且可安全关闭的配对 |
| R657、659–660 面材质 | [槽复用](2026-12-20-faceshader.md) · [右键](2026-12-20-edit-face-material-menu.md) · [属性](2026-12-20-edit-face-material-attributes.md) | 只给选中面指定材质，查看属性保留建面用的活动槽 |
| R661–664 大纲显示 | [切向](2026-12-20-treeaxis.md) · [内容](2026-12-20-treecontent.md) · [命名空间](2026-12-20-treens.md) · [菜单](2026-12-20-outliner-content-menu.md) | 切换方向时保留两侧编辑器，短名不修改数据 |
| R665–668 材质子菜单 | [入口](2026-12-20-materialrows.md) · [指派](2026-12-20-materialquick.md) · [名称](2026-12-20-materialicon.md) · [列表](2026-12-20-rmb-material-shortlist.md) | 只读会话 ID，完整搜索和收藏管理保留 |
| R669 拍屏显示 | [动态菜单](2026-12-20-playblast-hotbox-rows.md) | 摄影机、灯光已有命令时仍填充其余行 |
| R670–673 关键帧参数 | [粘贴](2026-12-20-pastetime.md) · [范围](2026-12-20-keyrange.md) · [热盒](2026-12-20-keycells.md) · [菜单](2026-12-20-key-options-menu.md) | 所选键与时间范围取交集，粘贴不覆盖 |
| R674 进度统计 | [统计口径](2026-12-20-menu-progress.md) | 登记菜单的接入率，不作生产或验收进度 |
| R675–680 拍屏编辑叠加、镜像预览与视区分组 | [编辑叠加](2026-12-20-edoverlay.md) · [曲面控制点](2026-12-20-pbcv.md) · [拍屏菜单](2026-12-20-edit-playblast-menus.md) · [关闭镜像预览](2026-12-20-unmirror.md) · [参数格](2026-12-20-proxycell.md) · [其他物体组](2026-12-20-viewutilities.md) | 过滤已开启的编辑叠加。关闭镜像预览保留网格及修改器。 |
| R681–686 变换烘焙、物体角色与蜡笔洋葱皮 | [烘焙](2026-12-20-keybake.md) · [菜单](2026-12-20-bake-keys-menu.md) · [物体角色](2026-12-20-roleobjects.md) · [拍屏](2026-12-20-pbghost.md) · [显示](2026-12-20-ghost-displays.md) · [洋葱皮编辑器](2026-12-20-ghosteditor.md) | 保留旧动作。蜡笔洋葱皮只对原生支持的笔画生效。 |
| R687–694 立体相机、绘画、集合资产与选择 | [立体相机](2026-12-20-stereolayer.md) · [蜡笔绘制](2026-12-20-strokepanel.md) · [场景组装](2026-12-20-sceneassembly.md) · [资产信息](2026-12-20-assemblycell.md) · [附着曲线](2026-12-20-attachedhair.md) · [视区与选择](2026-12-20-attachment-filters.md) · [选择别名](2026-12-20-selection-type-aliases.md) · [拾取组合](2026-12-20-maskmisc.md) | 立体集合不链接场景。集合资产不使用外部中转。原来的预设继续兼容。 |
| R695–699 关节、帮助与公共入口 | [骨端绘制](2026-12-20-jointsize.md) · [端点大小](2026-12-20-bone-size-menu.md) · [帮助](2026-12-20-helplinks.md) · [组装与面板](2026-12-20-assembly-and-panel-entries.md) · [质量范围](2026-12-20-strokequality.md) | 只调骨端显示，不修改姿态。笔画显示质量暂留待开发。 |
| R700–705 控制物体与姿态 | [名单](2026-12-20-viewtargets.md) · [绘制与拾取](2026-12-20-targetdraw.md) · [视区与拍屏](2026-12-20-target-filter-menu.md) · [形态键](2026-12-20-posecorrection.md) · [姿态入口](2026-12-20-pose-menu.md) | 只在切换时采集角色，姿态权重不覆盖驱动。 |
| R706–713 通道、拍屏与清理 | [集合标记](2026-12-20-assetcleanup.md) · [物体清理](2026-12-20-layercleanup.md) · [共用入口](2026-12-20-confirmed-cleanup-menus.md) · [动作分配](2026-12-20-channelcleanup.md) · [解除链接](2026-12-20-typeunlink.md) · [顶点照明](2026-12-20-colorchannels.md) · [选择手柄](2026-12-20-playhandles.md) · [IK 大小](2026-12-20-iksize.md) | 清理需勾选，解除场景链接影响所有视图层。照明只是实体预览。 |
| R714–718 蜡笔、遮罩与清单 | [笔画材质](2026-12-20-strokestyle.md) · [表面投射](2026-12-20-surfaceink.md) · [笔刷资产](2026-12-20-brushpresets.md) · [弹簧拾取](2026-12-20-springmask.md) · [入口](2026-12-20-review-controls.md) · [静态通道](2026-12-20-layerstatic.md) | 不靠笔画顺序推断最后一笔。静态通道仅限严格恒定的 XYZ。 |
| R719–725 组件与预览 | [旋转缩放中心](2026-12-20-pivotcenters.md) · [姿态插值](2026-12-20-poseinterpolator.md) · [枢轴热盒](2026-12-20-pivot-mask-menu.md) · [裁剪组件](2026-12-20-trimdomain.md) · [求值统计](2026-12-20-depsgraph-summary.md) · [材质预览](2026-12-20-hardwarepreview.md) | 当前视窗临时中心，裁剪仅作用于保有来源的网格 |
| R721–731 缓存与节点 | [缓存文件](2026-12-20-cachefiles.md) · [创建 PC2](2026-12-20-meshcachecreate.md) · [节点组](2026-12-20-node-groups.md) · [缓存菜单](2026-12-20-cache-menu.md) · [编辑副本](2026-12-20-cacheedit.md) | 文件不覆盖，顺序追加不承担混合合并 |
| R729–735 变形与工作区 | [笔划边界](2026-12-20-strokequality.md) · [软体目标](2026-12-20-jiggle.md) · [扩展边界](2026-12-20-extensiondrawing.md) · [校正权重](2026-12-20-painttension.md) · [软体缓存](2026-12-20-jigglecache.md) · [专用工作区](2026-12-20-workspace-modules.md) | 不自动烘焙，既有副本保持原样，布局沿用原生编辑器 |
| R736–738 毛发与点云 | [毛发曲线](2026-12-20-hairwindow.md) · [毛发网格](2026-12-20-hairmesh.md) · [点云表面](2026-12-20-pointmesh.md) | 单帧网格副本默认不渲染，保留原件 |
| R739–744 变形与缓存 | [球形投射](2026-12-20-sculptcast.md) · [约束求值](2026-12-20-constraintmute.md) · [缓存绘制](2026-12-20-cachepaint.md) · [按绑定组修剪](2026-12-20-prune-groups.md) | 静音影响渲染，仅本会话可恢复记录 |
| R741、745–747 实例分布 | [实时网格](2026-12-20-distribution.md) · [静态副本](2026-12-20-distributioncopy.md) · [点云实例](2026-12-20-cloudinstances.md) · [编辑与枢轴](2026-12-20-distribution-ui.md) | 使用 Blender 几何节点，实体化设上限 |
| R743、748–749 编辑与骨架 | [表达式驱动](2026-12-20-drivercleanup.md) · [刚体组件](2026-12-20-rigidcleanup.md) · [IK 面板](2026-12-20-ikeditor.md) | 先列范围再确认，不删除控制物体 |
| R750–755 集合资产与绑定 | [节点与挂点](2026-12-20-assetnodes.md) · [成员字段](2026-12-20-assetfields.md) · [快速绑定](2026-12-20-quickrig.md) · [挂接](2026-12-20-assetattach.md) · [通道锁](2026-12-20-assetlocks.md) · [模板与面板](2026-12-20-asset-controls.md) | 公开仅为本工程引用，恢复锁需原始记录。兼容已有集合 |
| R756–757 变形与求值 | [曲线褶皱](2026-12-20-wrinkle.md) · [模拟开关](2026-12-20-simulationview.md) | 距离按三维计算，模拟有缓存风险时仅显示状态 |
| R758–763 热盒生成和求值 | [网格与随机笔画](2026-12-20-autostrokes.md) · [表达式](2026-12-20-expressionview.md) · [曲线](2026-12-20-inkcurves.md) · [材质槽](2026-12-20-inksharing.md) · [钩挂](2026-12-20-inkmodifier.md) · [查找与最后一笔](2026-12-20-ink-controls.md) | 仅生成菜单使用原生蜡笔。按半径和记录时间识别，不恢复输入设备压力。 |
| R764–765 几何缓存 | [PC2 时间轴](2026-12-20-cachemerge.md) · [缓存前历史](2026-12-20-cachehistory.md) | 合并另存文件，变形折叠只作用于副本。 |
| R766–770 肌肉菜单与原生代理 | [胶囊](2026-12-20-capsules.md) · [权重](2026-12-20-muscleweight.md) · [附着](2026-12-20-muscleattach.md) · [样条](2026-12-20-musclespline.md) · [动态分组](2026-12-20-muscle-menu.md) | 原生曲线、骨架变形组和晶格副本，未接入专有模拟。 |
| R771–775 编辑和显示 | [片段](2026-12-20-clipunlink.md) · [控制曲线](2026-12-20-strokepath.md) · [跟随点](2026-12-20-musclekeepout.md) · [刚体](2026-12-20-rigidview.md) · [分段预览](2026-12-20-strokepreview.md) | 刚体世界开关影响场景，跟随点只处理单个胶囊。 |
| R776–780 绑定和缓存 | [驱动面](2026-12-20-musclebind.md) · [分布缓存](2026-12-20-mashcache.md) · [关联选择](2026-12-20-muscle-selection.md) · [拉伸](2026-12-20-musclestretch.md) · [蒙皮历史](2026-12-20-muscle-history.md) | 按原生引用选择，副本保留原件，PC2 不含实例旋转和缩放。 |
| R781–787 生成与模拟 | [回弹](2026-12-20-inkspring.md) · [分布变形](2026-12-20-mashdeform.md) · [位移](2026-12-20-muscledisplace.md) · [模拟清理](2026-12-20-simulationcleanup.md) · [方向](2026-12-20-muscledirection.md) · [笔刷混合](2026-12-20-inkblend.md) · [刚体](2026-12-20-mashdynamics.md) | 回弹用动画曲线，混合创建本地笔刷资产，新增笔刷不能通过常规撤销移除。 |
| R788–791 脚本、控制与显示 | [MEL 参考](2026-12-20-mel-reference.md) · [约束](2026-12-20-rigcleanup.md) · [副本缓存](2026-12-20-musclecache.md) · [圆管](2026-12-20-inpainteffects.md) | 仅打开命令索引，保留骨架与文件。圆管是可编辑副本，笔画点推出不检测段碰撞。 |
| R792–795 顶点拟合 | [线性模型与来源](2026-12-20-vertex-learning.md) · [骨架采样](2026-12-20-mlsamples.md) · [驱动副本](2026-12-20-mlpublish.md) · [训练与确认](2026-12-20-vertex-operator.md) | 训练误差仅覆盖输入帧。复帧并确认后创建独立副本，原件和动作保持不变。 |
| R796–799 显示、材质与轨迹 | [插件显示边界](2026-12-20-displayplugins.md) · [材质引用](2026-12-20-materialdetach.md) · [分布轨迹](2026-12-20-mashtrails.md) · [接近修形](2026-12-20-smartcollision.md) | 插件过滤无通用安全分类，仍留灰。材质失去最后引用需单独保护，接近修形不检测穿透。 |
| R800–802 状态行和通道盒 | [组件输入](2026-12-20-statusselection.md) · [工具架右键命令](2026-12-20-shelfcontext.md) · [姿态骨中拖](2026-12-20-channelsteps.md) | 单网格、确认写入、锁定及取消 |
| R803–808 热盒与主窗交互 | [斜向穿行](2026-12-20-hotboxaim.md) · [声音](2026-12-20-timegestures.md) · [页签插入](2026-12-20-layouttabs.md) · [物体类型](2026-12-20-selectionbar.md) · [悬停浏览](2026-12-20-hotboxposted.md) · [续开方向](2026-12-20-hotboxside.md) | 左右边缘、触发键、跨屏缩放、混合开关 |
| R809–814 主界面面板与键位 | [按键冲突明细](2026-12-20-keyconflicts.md) · [溢出页签](2026-12-20-tabreveal.md) · [姿态通道导航](2026-12-20-channelentry.md) · [父子选择](2026-12-20-pickwalk.md) · [播放范围恢复](2026-12-20-timecontext.md) · [插件工具搜索](2026-12-20-toolboxfocus.md) | 输入事件、最小滚动、活动视窗与原生工具 |
| R815–817 原生模拟菜单 | [碰撞体开关](2026-12-20-physicscollisions.md) · [SPH 视窗](2026-12-20-sphview.md) · [SPH 移除](2026-12-20-sphcleanup.md) | 碰撞影响渲染；SPH 仅为流体发射器，保护缓存和依赖 |
| R818–823 原生几何与动作菜单 | [内部点阵](2026-12-20-inkcollide.md) · [动作快照](2026-12-20-animshots.md) · [球体绘制预设](2026-12-20-scriptpaint.md) · [入口进度](2026-12-20-menuledger.md) · [快照菜单](2026-12-20-shotmenus.md) · [曲线网格岛](2026-12-20-distributiontype.md) | 单层蜡笔、网格变换、独立绘制副本和分布岛数。入口计数不代表验收 |
| R824–825 解除关联 | [静态骨架](2026-12-20-jointunlink.md) · [两端弹簧](2026-12-20-dynamiclinks.md) | 保留两端对象、跳过隐藏和共享依赖 |
| R826–830 变形辅助 | [位移着色](2026-12-20-muscleshader.md) · [细分前挂点](2026-12-20-smoothattach.md) · [半径主控](2026-12-20-musclemaster.md) · [基准与重绑](2026-12-20-musclerest.md) · [覆盖范围](2026-12-20-musclerange.md) | 仅独立副本；覆盖球为当前帧实测范围，保持原绑定 |
| R831–834 形变与物理 | [双端梭形与修形](2026-12-20-muscleshapes.md) · [布料碰撞](2026-12-20-musclemulti.md) · [权重与保体积](2026-12-20-muscleskin.md) · [抖动缓存范围](2026-12-20-jigglelinks.md) | 独立副本；无对应的逐帧抖动缓存保灰 |
| R835–837 表面与管理 | [相对偏移](2026-12-20-musclerelative.md) · [滑动间距](2026-12-20-musclefat.md) · [归档拉伸组](2026-12-20-muscleunlink.md) | 保持点序、原关联和独立归档集合 |
| R838–841 形变与工具架 | [替换丢失目标](2026-12-20-musclerepair.md) · [工具架插入提示](2026-12-20-shelfdrop.md) · [两定位器附着](2026-12-20-musclecreator.md) · [布料与 SPH 清单](2026-12-20-solverview.md) | 显示有效插入位置；跨页确认包含未选物体 |
| R842–844 键盘与菜单 | [工具交接命中](2026-12-20-toolswitch.md) · [热盒截字](2026-12-20-hotkeylabels.md) · [外部网页](2026-12-20-servicepages.md) | 输入区域一致，保持自定义键位，外部网站仅点按时打开 |
| R845–847 加载的笔刷、分布求解和层上下文 | [笔刷大纲](2026-12-20-brushselection.md) · [分配求解器](2026-12-20-solverassign.md) · [色标与右键](2026-12-20-channelcontext.md) | 保留活动笔刷和场景选择。只给当前分布的原生动力学安排求解。 |
| R848–851 扩展图形与拍屏 | [前景线段](2026-12-20-overlaylines.md) · [地标快照](2026-12-20-vrshapes.md) · [视区过滤](2026-12-20-pluginviewport.md) · [拍屏过滤](2026-12-20-pluginblast.md) | 需已启用的 VR 场景检查扩展。拍屏仅显式开启静态地标，不控制其它插件。 |
| R852–854 边缘滚动、跨列和选区 | [工具架边缘](2026-12-20-shelfscroll.md) · [热盒翻列](2026-12-20-hotboxscroll.md) · [通道选区](2026-12-20-channeldrag.md) | 只在重排过程中滚动。翻列保护不改变松手落点。 |
| R855–858 绑定边界、参数格与原菜单 | [修复边界](2026-12-20-bindrepair.md) · [工具架选项](2026-12-20-shelfsource.md) · [贴边子环](2026-12-20-popupedge.md) · [合并编号](2026-12-20-originprogress.md) | 选项重新解析操作来源。空白折返不触发方向外延。菜单登记量和原始行分开。 |
| R859–862 选项上架、侧栏回并与移除云服务 | [热盒参数格](2026-12-20-shelfhotoptions.md) · [跨屏回并](2026-12-20-dockreturn.md) · [云服务与灰项范围](2026-12-20-cloudretire.md) · [旧工具架](2026-12-20-retiredslots.md) | 只添加有固定来源的选项。不跨窗口沿用错误缩放。五条云端入口删除，五条专用能力保灰。 |
| R863–865 加载和原生构建修复 | [界面入口](2026-12-20-entryrepairs.md) · [RNA 字符串](2026-12-20-rnastrings.md) · [大纲回调](2026-12-20-outlinerrna.md) | 进入逐项验证。解释器与菜单元数据结果不替代宿主。 |
| R866–869 快捷键、标题、装配与雾效 | [键图去重](2026-12-20-regeneratekeys.md) · [装配目录](2026-12-20-assemblymenu.md) · [雾效默认值](2026-12-20-fogdefaults.md) · [固定词条](2026-12-20-localizedrows.md) | 输入与词条按失败项复查，保留独立参数格和原生默认值。 |
| R870–874 编辑器编译与网格保护 | [原生声明](2026-12-20-nativeincludes.md) · [网格编辑](2026-12-20-meshcompile.md) · [视窗与大纲](2026-12-20-viewcompile.md) · [通道驱动](2026-12-20-channelcompile.md) · [边环与弧线](2026-12-20-loopvalence.md) | 保留原生数据类型、只读检查和菜单范围。额外检查分叉时的拒绝。 |
| R875–879 首次宿主与热盒 | [首窗和边环](2026-12-20-firsthost.md) · [曲线会话](2026-12-20-arc-session.md) · [启动注册](2026-12-20-host-registration.md) · [实时菜单](2026-12-20-live-snapshots.md) · [方向环](2026-12-20-radial-states.md) | 首窗和原生菜单校验分开记录，保留空选、禁用与跨域限制。 |
| R880–884 建模与通道 | [首点分度](2026-12-20-knife-firstpoint.md) · [菜单分类](2026-12-20-model-domains.md) · [无视图圆角](2026-12-20-surface-context.md) · [通道输入](2026-12-20-channel-row-target.md) · [默认菜单](2026-12-20-hotbox-read.md) | 预览和实际切点、通道批改与原生对照分别核对。 |
| R885–889 工具交接和工具架 | [按键原值](2026-12-20-modal-original-key.md) · [虚拟时间与多切割](2026-12-20-virtual-time-poll.md) · [可拖菜单](2026-12-20-shelf-menu-hit.md) · [折痕与分度](2026-12-20-model-controls.md) · [末行删除](2026-12-20-shelf-editor.md) | 保留自定义快捷键、旧版手势、阶段取消与撤销边界。 |
| R890–894 菜单与建模交互 | [云服务退出](2026-12-20-cloud-ui-checks.md) · [相似与焊接](2026-12-20-object-similar-edge-weld.md) · [交互创建](2026-12-20-placement-session.md) · [历史命令](2026-12-20-shelf-history-grip.md) · [反馈提示](2026-12-20-feedback-hints.md) | 已移除的五个云服务入口不再计入可用动作。旧工具架按操作标识过滤，保留同名本地项。 |
| R895–897 视窗和界面清理 | [拍屏与视图](2026-12-20-view-and-playblast.md) · [侧栏实际命中](2026-12-20-channel-layer-locators.md) · [拖动退出](2026-12-20-queued-ui-release.md) | 视图与拍屏设置分开，退出时只释放尚未清理的界面状态。 |
| R898–900 热盒与预览 | [热盒边界](2026-12-20-full-window-lists.md) · [交付范围](2026-12-20-interaction-delivery.md) · [接手验收](2026-12-20-interaction-handoff.md) | 按整个窗口检查边界，记录真实操作、保留灰项与未验范围。 |
| R901 源码交付 | [小图标的 Git 存储](2026-12-20-git-icons.md) | 新增两枚工具图标使用普通二进制，保持资源字节和上游 LFS 约定。 |
| R902–904 搜索显示和匹配 | [搜索宽度](2026-12-20-search-label-space.md) · [两种聚焦名称](2026-12-20-search-view-names.md) · [将别名限定在当前按钮](2026-12-20-search-alias-scope.md) | 保留命令、图标与快捷键，左侧路径按可用空间缩短。 |
| R905–908 视图、选择和大纲 | [四视图来源](2026-12-20-quad-command-redraw.md) · [原生渲染菜单](2026-12-20-native-group-search.md) · [全选](2026-12-20-selection-search.md) · [大纲反查](2026-12-20-outliner-sets-entry.md) | 先刷新视图来源再接收输入。搜索采用原生命令名，测试区分鼠标所在物体与视口选择。 |
| R909 插件焦点 | [隔离检查](2026-12-20-sidebar-focus-boundary.md) | 仅观察页签、工具与焦点。 |
| R910 右区插件 | [实例列表](2026-12-20-sidebar-instance-check.md) | 隔离注册两个实例和固定项，检查列表重建与下方层区。 |
| R911–912 搜索 | [实际顶栏路径](2026-12-20-search-active-root.md) · [参数格命名](2026-12-20-search-option-titles.md) | 只在命令搜索时收集当前顶栏和选项标题。菜单中的按钮仍用原图标。 |
| R913–914 参数按钮 | [热盒](2026-12-20-shelf-option-check.md) · [分离窗](2026-12-20-detached-gear-check.md) | 工具架按参数按钮单独添加，跨格松开取消。 |
| R915–917 分离菜单 | [撤销](2026-12-20-pixel-move-window.md) · [松键更新](2026-12-20-posted-palette-refresh.md) · [网格历史](2026-12-20-palette-mesh-undo.md) | 由实际执行的工具登记操作历史，释放时仅更新父窗口下的分离菜单。 |

**交接边界**　本页索引截至 R917 的开发代码。参见[交互预览实测记录](../compatibility/2026-12-20-interaction-preview.md)区分已验入口与待验场景。跨窗口、改键、拖动取消与单步撤销均按实际覆盖的分支判断。
