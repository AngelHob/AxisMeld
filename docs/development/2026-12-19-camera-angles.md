# 相机工具的两个转动中心

参考本机 createModelPanelMenu.mel 与 Autodesk [相机工具](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Basics/files/GUID-DDE25A30-0D59-4F92-8150-98DD12EF39DE.htm)、[方位角和仰角](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Basics/files/GUID-9356C719-39B5-48DB-865C-62E184AA78EE.htm)、[偏航和俯仰](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Basics/files/GUID-13BD5534-9B6A-4297-982D-AD064C889B7A.htm)。Blender 已有自由视角、轨道旋转、动态枢轴和视图历史。复用 ED_view3d_to_m4、view3d_orbit_apply_dyn_ofs 和转台灵敏度。在 AxisMeld 视图交互层添加独立的拖动入口，不改变 Blender 导航偏好或场景摄影机。

- 方位角和仰角围绕视图兴趣中心。偏航和俯仰固定观察位置，让视线转向。分别保持原中心或按观察点计算负偏移，距离不变。以按下时姿态和累计拖动为准，横向绕世界竖轴、纵向绕观察右轴。Shift 限定方向。支持原有滚转，不自动重置地平线或开启正交吸附。
- 仅支持现有工具所允许的单个、未锁定的物体模式透视视口。复用现有松键等待和持续左键手势。参数格可在两种方式间选择，倍率区间 0.01 至 10，默认 1，只对本次连续操作有效。无操作时 Q 等其他按键按原键图执行。
- 开始与确认各记一次视图历史，拖动途中不填充历史。左键释放确认，Esc、右键及失焦取消当次变化。取消不能留下导航标记，切换工作区时不解引用旧区域。已有 Tumble、Track、Dolly、Zoom、Roll、Fly、Walk 和相机视图行为保持。
- 待验主菜单和热盒、固定中心与固定眼点、连续拖动、Shift、倍率、按下后取消及焦点变化、历史后退与非目标视区。
