# 临时拖选组件

沿用 [Maya 的组件选择](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Basics/files/GUID-28F44E12-DA0D-44C4-B4DB-CE3F8BB3B7C5.htm) 和本项目四边形绘制的 Tab 搜索回退。只向 AxisMeld 的 Select Box 与 Select Box (fallback) 工具键图添加独立 Tab 按下入口。普通 3D View 的 Industry 搜索保留原位。备用键图由原生 WM 按真实可用性挂载，工具还须是移动、旋转或缩放，启用框选备用动作。不在其他工具、编辑器或永久拖选样式中处理。

- 仅原样 Tab、原生框选手势、空闲网格编辑窗口可等待。复用 quad_guard.tab_free，保留搜索改键、停用和插件优先级，再排除当前工具、Tab 组合鼠标和场景中的自定义冲突。来源记录窗口、工作区、场景、视层、区域、工具、编辑对象及选择域。跨区、失焦、换工具或改键后不执行旧动作。
- 先放 Tab 则调原生搜索。先按左键则只转交一次 view3d.select_box，使用 INVOKE_DEFAULT、原生撤销及 axismeld_tab_drag，原生端据起点确定增减并负责接下来的释放。Python 不模拟事件、不按时长猜意图，不写拖选偏好。其他输入结束等待并让行，不额外打开搜索。
- 注册时将 tab_stroke.classes 加入现有交互操作器列表。若宿主没有专用布尔属性，Tab 直接让行。
