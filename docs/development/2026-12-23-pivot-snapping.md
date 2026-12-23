# 2026-12-23 · D 临时轴心和按住吸附（#65、#66）

## 边界与依据

- Maya 布局及键表的三维视口。对象与单个编辑网格共用 ViewCache 的临时世界坐标位置和正交基。D、Insert 不改变原点、网格、工具、选择、场景变换设置或游标。保留明确的原点编辑菜单。无有效选区保留原生回退。UV 和其他工作区不接入。
- [Maya 2026 轴心](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Basics/files/GUID-150B390E-840B-4FE3-B8E9-8DEBCE7CEC97.htm)、[固定](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Basics/files/GUID-4EEF6117-AA0C-4A92-942D-3E467528DEEB.htm)。方向核对本机 Maya 2026 scripts/others/buildObjectMenuItemsNow.mel 的 editMode 分支。固定只持有数值，跨对象及组件选择保留，切换视区、场景不借用。未固定以选择签名为准。操作开始与提交都验证选区。
- 普通变换已有模态按键栈和 X 轻按判定，优先验证实际拖动入口、源点、持键和松键。D 原有 C 取网格边，需统一到已求值曲线路径。吸附落点检查覆盖 X 栅格、C 曲线内部、V 顶点，松开恢复原吸附。

## 实现顺序

1. 扩展当前选区签名、W/E/R 变换中心和手柄读取。独立菜单原点操作仍使用原变换链。按住 D 拖动或点击后松键退出，无动作短按进入持续状态。Insert 或再次轻按退出，失焦和 Esc 丢弃未提交预览。
2. 组合移动轴和旋转环共享投影与命中。点击点、边、面设置位置和方向，Shift 仅位置，Ctrl 仅方向。拖动时显式按键优先。
3. 复用三维视口原生热盒绘制与命中。N 固定，S 重置全部，NW/NE 切换吸附方向/位置，SW/SE 重置方向/位置，W 切换旋转手柄，E 退出。伴随列表加入两个单次游标复制命令。右键按下、原地松开和取消均不改轴心。游标写入保留旋转模式。
4. 隔离窗口事件回归检查选择、模型、原点和游标矩阵，验证真实落点、切换工具、双向独立和重置。交由整合者串行构建及运行。本文仅记录设计和核验边界。

## 已落地与复跑

- 对象 D/Insert 经过原操作 ID 分派，只有显式 from_menu 的 Edit Object Origin 进入旧原点变换链。组件 D 保留原 Mesh 键表及空选区的注释回退。无交互 D 在 350 ms 内释放切换持续编辑，移动、旋转和右键只要实际开始便走持键模式。组合手柄使用同一组投影线段绘制和命中，工具手柄仅在源窗格暂时隐藏。右键选项中的吸附位置、方向与旋转手柄开关只作用于当前编辑会话。
- 固定仅跨相同工作区、窗口、场景、视图层和隔离范围内的选择。临时轴心以世界空间存储，无 blend 持久化。网格编辑沿用单个编辑网格的强检查，不增加跨多网格 Edit 的支持。W/E/R 真实拖动使用同一中心。单独的数值执行、显式 center_override 和非目标编辑器沿用原路径。
- X/C/V 按住时，普通移动用变换中心作源点，释放后恢复原有回调。默认 CLOSEST 可能令包围盒角或顶点落在目标而手柄仍偏移。投影中心的常驻开关不再吞掉三键，松开恢复，J 仍让行。按下前已选择的轴保留中键约束。多轴锁定、显式数值、用户改绑等沿用已有分派。上述为源码排查结论，不能据此推定反馈机器上只有一个原因。
- CPU 回归入口为 tests/python/axismeld_input_audit_test.py 的 InputAuditTest.test_component_pivot_preserves_annotations_rebinds_and_conflicts 与 InputAuditTest.test_manipulator_inputs_are_owned_not_native_inheritance。两项通过。原生新增 axismeld_transform_snap.PhysicalTargetsOverrideProjectedCenterUntilRelease。
- 隔离私有测试桌面使用 axismeld_monitor_runner.run_private 和 axismeld_test_environment.isolated_environment，单窗口 1600×950。参数 --factory-startup --disable-autoexec --offline-mode --enable-event-simulate --python-exit-code 1 --python tests/python/axismeld_pivot_snap_015_events.py。检查 AXISMELD_PIVOT_SNAP_015_PASS 与 combined-handles.png、pivot-menu.png。另跑 axismeld_component_pivot_events.py、axismeld_temporary_snap_events.py，后者包含 X 轻按锁轴与原生模式切换。axismeld_transform_gestures.py 的原点偏移、共享拒绝、撤销与重做改从明确的原点菜单启动，保留原判据。
- 构建和实窗结论由整合者统一记录。这里的脚本与命令不代表实窗已通过。


## 非零对象原点回归

首次开发版实窗已到 Ctrl 边单击。对象位置 (0.13, 0.27, 0) 在导出轴心时变成 (0.26, 0.54, 0)。对象选择遍历已返回世界位置，无缓存中位点查询又乘了一次活动对象世界矩阵。D 的首次读入及重置均改用手柄的 calc_gizmo_stats 中心，对象不再重复转换。网格编辑保留原查询。保留原断言和非零测试对象，复测还须继续到旋转环和移动轴。
