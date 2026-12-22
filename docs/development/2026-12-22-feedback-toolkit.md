# 试用反馈 28、29、30 · 建模侧栏和顶部状态栏

核对 [#28](https://github.com/AngelHob/AxisMeld/issues/28)、[#29](https://github.com/AngelHob/AxisMeld/issues/29)、[#30](https://github.com/AngelHob/AxisMeld/issues/30) 原图。只移除重复的绘制入口，保留底层命令、快捷键、鼠标、工具提示和工作区自定义配置。

1. Modeling Toolkit 在窄栏和普通宽度均不再生成五个模式按钮和 Mode 下拉，也不再为其查询可用性。网格编辑从 Selection Options 开始，物体模式直接从原有 Soft Selection 开始。保持 Selection Options 内的拖选命令及其余模型工具、More Modeling Commands 和 All Blender Tools。
2. #29 按原作者更新后的范围处理所有模式。删除顶部选择遮罩下拉和状态栏自定义项，保留独立选择锁、可定制的其他工具、原生点边面和快捷键。旧工作区文件仍可含 pick_mask，读取时忽略这个已删除的标识，不回写项目，不放宽其他字段的验证。
3. 物体类型筛选、分组、根物体、资产、图像、弹簧及选择手柄等独立设置保留在 Maya 物体模式的 3D 视图物体类型弹框中。只在原生绘制之后增加入口。保持 Blender 原生布局。彻底移除 Reset Object Picking Defaults 的执行、注册和专用文案，保留原有预设切换与恢复上一次遮罩。
4. 不绘制侧栏底部 Keyboard & Mouse 面板。其他入口仍用原有快捷键查询，保留工具键表和共享辅助函数。

离线测试直接执行绘制函数，检查不同模式和宽度下首项、末项、状态组可见性及来源配置。实窗切换组件通过保留的命令，核对侧栏截图和工具激活。

## [反馈 31](https://github.com/AngelHob/AxisMeld/issues/31)

对照反馈截图和 space_view3d.py 的 row_for_mirror。仅调整网格编辑的对称折叠标题行，保留展开箭头，图标 MOD_MIRROR 紧跟按原生比例 0.6 排列的 X、Y、Z。删除宽窄布局中的模式文字，保留活动状态、混合标记、原有来源校验和对称命令。展开区的物体、拓扑、世界变换及设置保持原样。

## 2026-12-22 验证记录

- axismeld_toolkit_trim_test.py 7 项、axismeld_workspace_config_test.py 13 项、axismeld_workspace_presets_test.py 18 项通过。涵盖宽窄绘制顺序、独立选择锁、旧配置过滤、移除重置、Maya 专用菜单及对称命令。
- D:/AMrc/feedback943/cad1/03-modeling_toolkit_events 实窗在 1 倍缩放下通过 F9、F10、F11 和 X/Y/Z 独立开关及还原，展开设置、更多命令后仍能激活 Multi-Cut。此轮在 #29 更新为全模式之前，不能单独证明物体模式入口已移除。
- D:/AMrc/feedback943/mask29/01-modeling_toolkit_events 在全模式更新后再次通过 TOOLKIT_OK，正常退出。实窗截图分别确认物体模式状态栏无 All Objects、编辑模式无 Vertex 下拉、选择锁和视窗组件仍在、侧栏无重复行及键鼠提示，X/Y/Z 仍能独立切换。单独调出物体类型弹框及 Selection Masks 子菜单，已见子菜单入口、对象预设和五个独立开关，不再显示 Reset。关闭后五项状态不变。未逐个切换所有拾取预设。
