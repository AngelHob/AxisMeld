# Maya 2026 根菜单目录回归

2026-12-15。以 [11 月 24 日 Maya 2026.2 原生按下记录](../reference/2026-11-24-mwk-maya/catalog.json)的 `menus[].native.root_sequence` 为参考，对照 AxisMeld 默认英文目录经快照序列化后的内容。测试只需 Python，不启动 Maya、Blender 或第三方扩展。归档中的 MWK 和预计算对比字段均不参与期望值。

## 对照范围

1. 核对 10 组原生记录共 306 行，其中 68 个方向项、177 条列表记录（内含 43 个分隔）、61 个 Options。方向项按方位匹配，列表按相对顺序匹配。保留子菜单标志，Options 按紧邻的同方向主项逐一配对。
2. Q、W、E、R 及 Shift+右键的创建、物体、面菜单，逐项核对方向、标题、列表、分隔及独立参数入口。创建菜单的 Exit On Completion 应保持勾选且禁用。
3. 网格右键的未选择命中与已选择后点空白两组分别核对。首行名称在原生记录中已脱敏，AxisMeld 打开时填入目标名。只在这两组的原生列表中把相邻分隔归为一组。原生 API 各有 10 条分隔记录，对应已有 7 个可见分组边界。两组各自计入一次 Select Similar 的 Options。
4. 用 `context.modeling_object_menu.project_curve` 和 `context.modeling_face_menu.invisible` 检查正文及其 `.options` 独立节点。两者的参数暂未适配，均保留独立灰项和说明。按钮像素与可点击区域由原生布局和 GUI 测试另验。

## Q 工具菜单的默认布局

按用户 2026-12-15 的决定，Q 根菜单采用 Maya 2026.2 默认配置下实测的四向布局。9 月的八向布局依据 `selectMarkingMenuImpl.mel`。安装脚本 `buildSelectMM.mel` 实际调用 `buildToolOptionsMM.mel`，在这次归档的工具上下文和配置下，实测内容与 `selectToolOptionsPopup.mel` 一致。

1. 北 Symmetry、南 Select、西 Paint Select、东 Lasso。保留现有 `tools.select`、`.paint` 和 `.lasso` 标识及命令。对角留空，使用原有缺席方向、中心取消与外划命中规则。当前工具菜单和中心映射继续使用同一目录。
2. 南侧 Select 仍可进入 Marquee、Clear Selection、Camera-Based Selection 和 Soft Select，保留下方 Automatic Camera-Based Selection。Marquee 的勾选仍来自当前工具。根级旧 Marquee、Clear Selection、Drag、Camera-Based Selection 和 Automatic Camera-Based Selection 移除，命令与子环保持。
3. Q 根菜单下方复用 W/E/R 的 Selection Constraints 和 Transform Constraints。两组参数沿用既有灰项，新增的状态标识逐个列入 Python 和原生校验表。保留实际菜单、子环和命令 ID，用户键位及偏好无需迁移。

## 无选择且未命中时右键

原生 Maya 显示北 Complete Tool、南 Select All。首个停留预览按当时 P-08 和 C-07 保留原生回退。后续[空白右键预览](2026-12-15-empty-rmb.md)按用户决定启用独立双向菜单，纳入第十组目录断言。上方因缺少统一提交操作而灰显，下方使用原生对象全选。仅在右键专用快照包含这个菜单，普通目录和可配置中心映射保持不变。

## 验证边界

运行 `python -B tests/python/axismeld_maya_root_catalog_test.py`。测试验证英文目录结构、独立参数节点和上述特例。原生几何、缺席方向、重唤和真实事件另验。纯 Python 的快照容量测试用恒等函数模拟英语界面翻译，避免依赖 Blender 进程，仍执行完整快照校验和 1 MiB 上限检查。不会根据单次快照猜测未适配操作的可用性或复选状态，也不据此判断动作效果、取消、鼠标手感、子目录的完整性或人工验收结果。
