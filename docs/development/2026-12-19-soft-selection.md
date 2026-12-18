# 软选择与影响范围

复用 Blender 的衰减编辑和现有工具状态，不创建修改器或额外几何。依据本机 commonSelectOptionsPopup.mel、[Maya 2026 选择工具](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-60FD5F79-AC1D-46DE-B66D-2FBE73E15A30)、[软选择操作](https://help.autodesk.com/cloudhelp/ENU/MayaCRE-Basics/files/GUID-FF7C8670-97C7-4C13-9A6F-3B0A8F881EC9.htm)与 [Blender 衰减编辑](https://docs.blender.org/manual/en/latest/editors/3dview/controls/proportional_editing.html)。

- Q、W、E、R 的“选择 → 软选择”保持原方向。下方开关对应当前模式的真实衰减编辑状态。物体模式上方“对象”启用整物体衰减。编辑网格时“体积”使用三维距离，“曲面”使用沿相连几何传播的距离。选择衰减类型时启用对应模式。仅明确选择体积或曲面时退出 Blender 的屏幕投影模式，开关与半径不改原有衰减曲线及投影设置。多物体编辑遵循 Blender 对可编辑网格的传播范围。
- Maya 全局模式会影响未进入编辑的其他网格。不为模拟这一效果改变模式或临时全选。颜色反馈先保留原行，避免显示与实际变形无关的距离。
- 仅在 AxisMeld 的对象或网格编辑 3D 窗口中，默认按 B 切换，按住后左键水平拖动修改半径。键位直接进入视区操作器，读取真实触发键，保留菜单和工具箱框选。旧用户配置已显式占用 B 时让出默认绑定。保留 Blender 原生视区框选后备及原生布局，不改 Ctrl+B、Shift+B 或其他编辑器。完整操作见[半径手势](2026-12-19-soft-radius.md)。
- 主状态栏直接读取同一份 ToolSettings。动作只改工具设置，不替换活动工具，不写近期建模操作。菜单内切换后还可以继续拖入其他子项。

待逐项验证。覆盖轻按、左右拖动、先放任一键、取消、切焦、按键自定义与旧配置、用户投影模式、混合物体、多个视区、编辑与对象间切换、不同单位与不同缩放。
