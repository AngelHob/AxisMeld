# 独立滑边工具的临时越界

参考 Autodesk [Slide Edge Tool Options](https://help.autodesk.com/cloudhelp/2024/ENU/Maya-Modeling/files/GUID-D2EF0044-5589-4EE6-8019-A76F77FE5536.htm) 和 [Maya 2026 滑边操作](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-A7C41EA4-3249-4A24-A0AA-788D1F7D3DBF.htm)。限 Maya 布局的编辑网格、独立 builtin.edge_slide、明确带 axismeld_slide_drag 的中键按下或拖动和释放确认。其它工具、宏、变换约束和普通命令保留原生。

临时 Ctrl 状态存在本次 EdgeSlideParams 内，真实 Ctrl 的吸附反转映射只在本手势拦截。保留吸附总开关、其它键映射的反转和原有 C、Alt、E、F。松开 Ctrl 恢复原夹紧选择，不改工具偏好。通过原生模态退出、取消和撤销，确认保存本次实际参数供重做，不保留按键状态。

Even 继续用 Blender 参考端到另一端的局部连线长度 edge_len 与原折线插值。创建时缓存所有有效点中最短的非退化跨度。夹紧且无数字输入时把原生滑动因子限制到同一参考距离，先限制再显示和记录，使短边先到达时整组停止。临时越界或显式取消夹紧允许原插值外推，保持数字输入原有独立规则。该长度不是世界坐标下从各原始顶点起算的移动距离。
