# 取景时区分子级

Maya 2026 本机 hotkeySetup.mel 第 265–267 行把 F、Shift+F 和 Ctrl+Shift+F 分给当前视窗选区、所有视窗选区及所有视窗选区含子级。原先两个全视图入口都调 display.frame_selected_all，第三种操作没有把子级算进范围。defaultRunTimeCommands.mel 中 FrameSelected 对应 fitPanel -selected，CenterViewOfSelection 用 [viewFit 的 center 选项](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/Commands/viewFit.html)居中且不拉近。

1. 保留原生 view3d.view_selected 默认路径和 F、Shift+F。新参数只供明确请求包含子级或只居中的入口使用，不写入文件和操作器上次设置。沿用原生视口可见性、局部视图、求值包围盒、裁剪与平滑移动。物体模式沿对象父级追溯到可见的选中根，按缓存处理多级、共享祖先和异常环。无临时选择、更改活动物体或写入网格。组件按原生选择取景。
2. 视窗的 View 菜单补“框显选择及其子级”和“将选择移至视图中心”。Display 菜单的“在所有视图框显选择及其子级”按 Ctrl+Shift+F 独立执行，限当前三维视窗的各分区。保留原本的 Shift+F 行和命令标识，不移动锁定的摄影机。原有个人配置撤销或改绑 Shift+F 也让出旧的组合键，新命令可单独改键。
3. 定向验收只对比一个有孙级、隐藏子级和无关对象的临时层级。检查 F 和含子级的范围不同、居中保距、键盘派发、选区未改、原有改键兼容。大层级、共享库、多窗口和连续切换登记到首版整包清单。
