# 0.1.2 · 大纲与 Common 合并验收

主线先在 `a5cbe2cd30c` 留存更完整的大纲测试、Tool Settings、Common 顶栏和通道组编辑。接入 `9d551f59286` 的业务与新增用例，不带入 `c1aa25dbdfc`。变更合并为 `d1ccf12357d`。两份清单和网站保留 PR-02 的两组新增步骤，RET-19 与 RET-20 使用定稿的集合交互。既有人工记录不改写。

## 交叉检查

- 大纲在工作区捕获后添加四个原生显示过滤字段。只在 VIEW_LAYER 的大纲上操作。参考资料编辑器由 Blender 的 LIBRARIES 筛选和 reference_editor 标识恢复，不给它套用常规筛选。Properties 的 common_visible 和可见位掩码分别记录。按相同区域和页签顺序还原，额外检查后台大纲和原生引用页同时存在的情形。
- 用一个个人布局同时保存常规大纲、自定义过滤、库引用编辑器和隐藏的 Common。检查录入、交换校验、恢复及重新捕获。覆盖旧布局、部分缺少过滤项、错误类型和跨编辑器字段。不修改旧工程的原生导航位。
- 合并后分屏回归的输入未写到 X。旧脚本从正文顶部固定向下 98 个像素，搜索行移动后该位置已到下一行。利用相同窗口中数值已知的两次绘制差定位 X 行，复用名称多选脚本已有的检测策略。没有唯一候选时失败。保留旧的数值、视窗来源、失效令牌和重新绑定断言，同时核对其他分量与另一个物体。
- 还需核实 Common 顶部及底部的可用空间、集合顺序与选行、原生文本输入、双击改名、折叠与拖动。实际鼠标双击和不同缩放硬件与模拟分开记录。

## 本地集合与其他视窗隔离

排查发现，Common 在 Properties 编辑器内沿用三维侧栏的眼睛。打开来源视口的本地集合后，原生 object.hide_collection 操作器需要取得 View3D 才会执行本地切换。在 Properties 调用可能改成全局独显。先用两个视口、两个同级集合和同一集合的另一父级路径验证是否发生此问题。

若复现，仅对常用页的本地眼睛在来源视口里读写，按窗口、视区、视图层和集合路径复核。来源无效、父级不可见、本地模式已关闭或场景改变均取消，不回退为全局操作。保持原生侧栏及普通眼睛、相机和渲染可见性不变。成员命令也需在实际来源判断可见性。验证同一集合的不同路径与分屏另一侧没有变化。

实窗复现时右视口的眼睛把左视口的原集合及其子路径一起隐藏。改用来源视口后，本地隐藏、同一集合另一条路径与双视口隔离符合预期。补充切回普通模式后的检查发现，Properties 正文没有订阅来源的 use_local_collections，光标停在旧按钮上会漏掉首次点击。只在 Common 正文订阅该 RNA 属性，不对每次三维视图通知重绘所有属性页。

## Windows 双击入口

Blender 的 event_simulate 特意跳过双击判断。Windows 专项复用现有私有桌面启动器，新建工厂工程，不启用事件模拟。只向测试进程当前线程的唯一可见主窗口投递两组鼠标消息。每次按下前都给出相同客户区坐标，避免隔离桌面的空坐标覆盖目标位置。禁止移动系统指针、夺取前台或向其他进程发送输入。检查 Blender 自己记录的 DOUBLE_CLICK、改名对话框绘制和原始名称，保留截图。此项验证分派链，实体设备及系统双击速度仍需手测。

## 已验证范围

- 构建输出包含 `interface_handlers.cc`、`interface_widgets.cc` 和额外的 `space_buttons.cc`。对照前置提交，主线大纲测试只新增用例，原预期未被旧补丁替换。
- 七套针对性检查共 89 项通过。包括工作区菜单目录 14 项、菜单动作 16 项、大纲 5 项、工作区预设 18 项、个人配置 13 项、Common 顶栏 4 项、通道动作 19 项。交接分支上菜单目录的 5 个失败与 2 个异常在整合后未复现。主线有独立的[路由修订](2026-12-21-workspace-routes-review.md)。
- 实窗覆盖中英文大纲，归属、颜色和失效菜单，同级左键与中键拖动，第二行相机，本地开关和普通显隐。开启右边的本地集合时隐藏根下 B，左边 A、B、A 下 B 均可见，右边只有根下 B 不可见，三个全局开关均未写入。恢复、停用本地集合和原地首次点击均按预期。
- 同一布局中常规大纲自定义的四项筛选、库引用编辑器和隐藏的 Common 在重建与重新捕获后一致。Tool 后台页仍独立。Common 默认分隔、选区和通道组编辑实窗通过。主线分屏用例从实窗定位到 X 行中心距面板顶部 77 像素，原值 1 变为 7，另一物体保持 4，其余轴不变。
- Windows 私有桌面程序接收两组鼠标消息，日志确认左键 DOUBLE_CLICK 并绘制改名输入框。未移动桌面指针。不把真实设备、主题或混合 DPI 标为人工通过。测试目录 572 个编号、64 个分组与 47 条既有维护者结果不变，26 个编号更新说明。目录校验、状态测试及 14 项浏览器检查通过。

在独立 Windows 机器上从仓库根目录执行下列命令。每项使用新的输出目录。双击测试使用独立进程，原生事件模式和模拟模式互斥。

```powershell
python -I -B -X utf8 tests/python/axismeld_workspace_menu_catalog_test.py
python -B tests/python/axismeld_outliner_flow.py --blender $program --output $flow
python -B tests/python/axismeld_outliner_flow.py --blender $program --output $rename --native-double-click
python -B tests/python/axismeld_channel_label_group.py --blender $program --output $channels
```

另用仓库的 `axismeld_monitor_runner.run_private` 运行 1600×950 隔离窗口。在 `axismeld_editor_containers.py` 设置 `AXISMELD_EDITOR_FLOAT=references` 或 `duplicate-page`。在 `axismeld_common_interaction.py` 默认运行后，设 `AXISMELD_COMMON_CASE=selection` 检查分屏。
