# Panels → Tear Off Copy… / 拆分副本

Maya 2026 的 scripts/others/buildPanelPopupMenu.mel 中 tearOffCopyItemCmd 通过 modelPanel -toc 创建副本。panelTearOff 是另一操作，保留灰项。仅为三维面板菜单和热盒的固定行 maya.pane.panels.tear_off_copy 接入 panel.tear_off_copy，不接受任意编辑器、窗口 ID 或操作器名。

复用 screen_ops.cc 的 SCREEN_OT_area_dupli。它与原生区域拖出共用 area_dupli_open，按当前 Area 开新窗并 ED_area_data_copy，保留原区域、共用场景与相机数据，不复制物体。菜单经 Python INVOKE_DEFAULT 调用，热盒由 C++ 在无 customdata 的键盘松键事件上调用，不转交携带动作区数据的鼠标事件。保持原生窗口、拖出与停靠规则。

限制为当前 Maya 布局下未锁定、非临时、非全屏、无其他模态操作的单一三维视区。space_view3d.cc 的 view3d_duplicate 清局部视图、局部集合与 XR 镜像，渲染转实体，故这些来源均禁用。四视图按整区复制会多出三个视区，也禁用。复制不承诺复制编辑器运行时缓存、导航历史或自动保存浮窗。

面板菜单复查绘制时的来源令牌。热盒复用 Fly/Walk 的一次性松键处理，核对窗口激活、场景、工作区、屏幕、区域、模式及重建后的菜单项再调用。Esc、失焦、超时、指针移到另一视区、期间锁定均不建窗。

验收建议：两视区设不同朝向及着色。分别从菜单和热盒复制，松键前无新窗，之后仅增加一个对应视区，单独导航不改变原视区，关闭后原布局完整。验证上述禁用和取消路径、原生区域复制以及 Fly/Walk 松手仍可用。
