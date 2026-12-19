# W/E/R 工具菜单的保持 UV 开关

移动、旋转、缩放的工具列表分别保留 tools.move_menu.preserve_uv、tools.rotate_menu.preserve_uv、tools.scale_menu.preserve_uv，统一使用 transform.preserve_uv。通过 transform_gestures 加入现有 tool_actions 状态与同步派发，原位显示复选框。Python 和原生解析器双向限制命令、行 ID、直接父菜单与无子项的复选框。移除这三行的只读占位授权，保留 preserve_children 以及选择约束中的 UV 循环边占位。

本视区 View3D.axismeld_preserve_uv 默认关，仅用于 Maya 网格编辑时 W/E/R 的实际拖动。开关不修改场景校正选项。若 use_transform_correct_face_attributes 为真，勾选且禁用，提示场景会校正 UV 及其他面属性，应从原生设置调整。原生关闭后恢复本视区偏好。已有本地开关可以关闭，即使已退出网格编辑或移除 UV。开启要求本视区为 Maya 3D 视图，在编辑网格中至少有一个可编辑数据块包含面及原生 UV 层，不写入图层或扫描逐面数据。三行共享本次快照的可用性，点击时重新获取。

本补丁不负责原生变换执行与 RNA。沿用已有中英文名称。后续待验三行同步、无 UV 提示、多网格、原生优先及视区隔离。旧 axismeld_tool_content_test.py 对这三行仍按 M1-P09 灰项计数，待验收阶段同步调整。本阶段不编译或运行测试。
