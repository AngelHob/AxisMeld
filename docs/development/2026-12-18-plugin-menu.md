# M21 · 编辑网格扩展菜单

## 先验证现有入口

默认简中 Maya 布局与 Blender 兼容布局分别验收，仅针对活动网格的编辑模式。在明确可达性缺口之前不加按钮、不改键。

- Blender 的 `scripts/presets/keyconfig/keymap_data/blender_default.py` 中 `_template_items_context_menu` 同时生成原生右键和 `APP` 应用程序菜单键。`scripts/modules/axismeld/keymap.py` 的 CONTEXT_HOTBOXES 保留原生回退，组件热盒排在 Mesh 键表前面。有效网格编辑上下文右键优先进入热盒，未接管 APP。仅凭右键原生键位存在不能判定菜单可达。
- `scripts/modules/axismeld/context_hotbox.py` 只调度已定义的行，`space_axismeld_menubar.py` 的 Blender 菜单集用于模式菜单。未发现热盒行或菜单栏直接引用 VIEW3D_MT_edit_mesh_context_menu。部分键盘没有 APP。
- Tide07 验证过的 LoopTools 4.7.7 以 prepend(menu_func) 在原生上下文菜单挂 VIEW3D_MT_edit_mesh_looptools，子菜单第 4 行为 mesh.looptools_flatten。另注册 3D 侧栏 VIEW3D_PT_tools_looptools（默认 Edit 分类）和独立操作器。侧栏和操作器搜索是备选路径，不能据此推断任意第三方菜单回调均可达。
- 若窗口证明可用，优先说明现有入口。若还需要纯鼠标路径，先核对等价操作，最多在当前编辑网格的现有菜单中引用一次完整原生菜单，保留动态回调、上下文、撤销和插件停用行为。不枚举或重放第三方函数，不依赖具体插件名，不改变热盒右键、兼容布局或用户键位。

## 窗口验收

复用 `axismeld_tide_plugins/production_plugins.py` 的校验和解包函数，仅将固定 SHA-256 为 `ff1ca3b3fff73094379da8b1fa2c1acbc9d88d26b7dfc73bb9de5941a6b50108` 的包部署到全新测试目录。使用 run_private 和 isolated_environment，私有桌面，离线，禁自动执行，不保存个人偏好，不读用户工程。使用对称扰动的合成顶面和未选背面。

1. 记录真实 Mesh 键位与插件注册。简中 Maya 布局的右键只进入组件热盒，取消后选区和坐标保持。发送 APP，观察原生菜单和插件子菜单绘制。
2. 从实际截图通过 BLF 字形查找 LoopTools，移动指针展开，匹配运行时的展平译名并左键点击。测试主题颜色辅助识别弹窗。记录截图、命中框和操作器历史。检查顶面四角投影到预期平面，背面未动，拓扑和选区不变。真实 Ctrl+Z 恢复。禁止直接调用插件、直接绘制菜单或用直接调度替代输入。
3. 以偏好界面的切换操作器进入 Blender 兼容布局，维持简中，用原生右键打开同一菜单并重复点击和撤销。停用扩展后验证菜单回调与操作器解除。截图或输入失败保留证据，区分夹具和产品问题。

```powershell
python -B tests/python/axismeld_plugin_menu.py --blender $exe --output $newDir --fixtures $repo/tests/python --looptools $verifiedZip
```

窗口由集成者串行调度。仅证明上述插件和布局路径，不重跑 Tide07 后台几何回归，不改变手工验收状态。

## menus01 实测记录

AxisMeld 5.4.0 Alpha，简体中文，Windows 隔离窗口。程序 SHA-256 为 `9dbfc47bd2d9a2e35d6e4506ea6a68178fa5f91553dabc3b5e3e18c2964886a7`，脚本 SHA-256 为 `3c0c52a2a406c41cf2d8a7cb8ed36b610eb4df5feb9c5ed2786bf2c8b2fbf55b`。同一进程按顺序完成两套布局。结果取自 `menus01/result.json`、`states.jsonl`、`events.log` 和窗口截图。13 条阶段记录，868 次监测中未占用前台，退出码 0，日志含 `PLUGIN_MENU_OK` 和正常退出。扩展启用时有一个 menu_func，停用后归零，操作器解除。

**已验证使用路径**。启用 LoopTools，进入网格编辑模式，顶点模式选中待展平的四角，指针停在 3D 视窗内。

1. **Maya 布局**。普通右键显示组件热盒，按 Esc 取消。按应用程序菜单键（事件 `APP`），悬停首项「LoopTools」，左键点第四行「展平」。右键阶段仅观察到一个 VIEW3D_OT_axismeld_hotbox，没有原生上下文菜单回调。APP 阶段依次绘制原生菜单和插件子菜单。见 `maya-hotbox.png`、`maya-context.png`、`maya-submenu.png`。
2. **Blender 兼容界面**。确认工作区为 Layout、键位为 Blender，在 3D 视窗直接右键 → LoopTools → 展平。见 `blender-context.png`、`blender-submenu.png`。两套布局的 Mesh 键表都列有 RIGHTMOUSE 和 APP，右键实际处理顺序不同。
3. 两次点击的最近操作器均为 `MESH_OT_looptools_flatten`。四个选中顶点的局部 Z 从各两个 0.875、1.125 变为四个 1，X、Y 不变。另四个未选顶点保持 Z = −1。8 点、12 边、6 面，边端点对、面顶点集合、顶点选中和隐藏标记不变。两次 Ctrl+Z 均恢复对应操作前的完整测试快照（坐标保留五位小数，面未验证绕序）。截图中的洋红色为识别用测试主题。输入来自真实窗口事件模拟，不代表物理键盘有此键。

### 没有应用程序菜单键时

- **仅需 LoopTools**。Maya 截图右侧已能看到「编辑」页签。按该插件默认配置，点击「编辑」→ 展开 LoopTools →「展平」。侧栏隐藏时，在视窗上方「视图」勾选「侧栏」，或用窗口左上角菜单图标 → 用户界面元素 → 侧栏。依据为插件 VIEW3D_PT_tools_looptools 及其 draw、`space_view3d.py` 的 VIEW3D_MT_view、`space_axismeld_layout.py` 的 AXISMELD_MT_ui_elements。此轮核实面板注册分类为 Edit，未点击侧栏中的按钮。插件偏好可以更改页签名。
- **需要完整原生菜单**。可从左上角菜单图标 → 偏好设置 → 界面 → 显示 → Blender 兼容界面，再使用上文的原生右键路径。试验由偏好窗口的 axismeld.interface_mode 操作器切换，实际验证了切换结果和右键操作。前面的菜单点击路径由源码确认，切换会同时更换布局和键位。仅把菜单集换成 Blender 不等同于切换兼容界面。
- **搜索有边界**。Maya 预设在 3D 视窗将 F3 用于绑定（Rigging）菜单集。底栏「搜索命令」及「编辑」中的普通菜单搜索使用 wm.search_menu。`interface_template_search_menu.cc` 排除一般的 *_context_menu，无法凭菜单回调保证搜到展平。开发者选项下的「编辑 → 搜索 → 操作搜索」可查独立注册的操作器，未做点击验证，也无法替代完整菜单。未验证 Shift+F10、Fn 组合或自定义键位。

### 保持 Maya 布局的纯鼠标边界

在现有源码中未发现默认简中 Maya 布局内直接弹出整个编辑网格上下文菜单的鼠标入口。编辑模式不能依靠右键点击空白处绕过热盒，`view3d_axismeld_hotbox.cc` 的组件拾取回退分支仅用于对象模式。LoopTools 已有侧栏，本次无需加专用按钮。

第一版方案是在 `space_axismeld_menubar.py` 的 `draw_viewport_menu_choice`（由当前视窗的 VIEW3D_MT_view 调用）内，仅当 is_maya_panel、VIEW_3D 且 EDIT_MESH 时加一行「网格上下文菜单」。用独立布局行的 INVOKE_REGION_WIN 调用 wm.call_menu，固定 name 为 VIEW3D_MT_edit_mesh_context_menu。保持当前视窗的 WINDOW 上下文，不从全局菜单猜测目标，不更改键位或复制插件项目。实测该方案会误报右键快捷键。下文记录修正和分屏验收。

## 增量设计 · 只有上下文菜单的扩展

将上面的候选用于仅注册上下文菜单回调的插件。范围仍为 Maya 布局和 Maya 键位下的网格编辑，入口使用「视图 → 网格上下文菜单」或 “View → Mesh Context Menu”。保留兼容布局和所有原有按键。菜单无需知道是否安装某一插件，插件停用后仍可提供原生网格命令。

实际调用链为 `space_view3d.VIEW3D_HT_tool_header.draw` → `space_axismeld_view.compact` 及 `draw_menus` → `VIEW3D_MT_view.draw` → `space_axismeld_menubar.draw_viewport_menu_choice`。该函数原有条件仅控制菜单集枚举，在默认常规 Maya 布局通常不显示枚举；新行需独立判断。这个「视图」菜单没有现成的 Blender 功能子菜单。左上角的「完整主菜单」属于全局顶栏，建模菜单的原生宿主也未覆盖该上下文菜单。因此沿用视窗「视图」第一组，避免额外工具栏、按钮、菜单层级或更改键位。

新增 `--only mouse`，依次验证简中和英文。通过实际工具标题栏的文字定位「视图」，全程鼠标打开目标菜单，核对原生菜单绘制所在 3D 区域与窗口，继续点击 LoopTools 的展平并撤销。仅以插件作为现有原生回调的探针，不通过侧栏或操作器直调。单语言可用 `--only mouse-zh`、`--only mouse-en`。旧测的 APP、组件热盒与兼容布局不在本次增量路径重跑。双视窗另由 `--only split` 验证。

## 快捷键提示

mouse01 的中英文鼠标路径均能展开 LoopTools、点击展平和撤销，但首图显示「网格上下文菜单　鼠标右键」。Blender 根据 wm.call_menu 查到旧的原生键，无法知道 AxisMeld 热盒会先消费右键。只修正这个入口。使用限于当前编辑网格与当前 Maya 面板的内部菜单操作，调用相同的原生菜单，避免自动生成误导性提示。不硬编码 APP 或替换用户自定义键位。保留已有右键、热盒、APP 与插件注册。

## 结果与复测

- mouse02 在简中和英文各执行一次。保持 Maya 布局，用鼠标从视窗的「视图 → 网格上下文菜单」打开原生菜单，点 LoopTools 展平。顶面变平，未选面不动。撤销后选区和原顶点坐标恢复。修正后的行没有误报右键提示。
- split01 在同一窗口将两个视窗分成 60/40，编辑同一张网格。在较小视窗点击入口，原生菜单和插件子菜单均读到目标窗口、区域、WINDOW 与编辑网格。取消后停用插件，原生「细分」仍在，LoopTools 回调和行同时消失。切到兼容界面，视图菜单有「侧栏」，无新增行。全程几何不变。
- 仅验证这个版本的扩展及上述路径。测试脚本不随程序安装，不注册额外键位。未涵盖第三方插件自行替换菜单绘制函数的情况。

从源码根目录运行。将环境变量指向候选程序、上述已核对的离线插件包及未占用的证据目录。需要哪一条就运行哪一条，窗口用例串行。

```powershell
python -B -X utf8 tests/python/axismeld_plugin_menu.py --blender $exe --looptools $bundle --fixtures tests/python --output "$out/layouts" --only both
python -B -X utf8 tests/python/axismeld_plugin_menu.py --blender $exe --looptools $bundle --fixtures tests/python --output "$out/mouse" --only mouse
python -B -X utf8 tests/python/axismeld_plugin_menu.py --blender $exe --looptools $bundle --fixtures tests/python --output "$out/split" --only split
```
