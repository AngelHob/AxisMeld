# 按形状决定放置手势

[多边形交互创建](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-6D21314A-54AD-41D4-AFC0-AAED13CD50A6.htm)和[NURBS 交互创建](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-47BBC51D-CEBF-4233-B2DF-AF3E6A6AB8AA)对拖动次数有明确区分。现有 Blender 放置统一采用拖底、悬停定高、按下完成，连续网格还会替换工作区工具。只在 AxisMeld 菜单使用的原生放置操作中对齐步骤。

| 形状 | 第一次拖动 | 第二次拖动 |
| --- | --- | --- |
| 平面、NURBS 方框和圆 | 现有基底及等比约束 | 无 |
| 球、NURBS 圆环 | 从中心拖半径，球保持等径，圆环使用原生截面比例 | 无 |
| 网格圆环 | 从中心拖主半径 | 拖动定截面，点击采用默认的四分之一主半径 |
| 立方体、圆柱、圆锥 | 基底，圆柱圆锥默认中心等比 | 按下开始、拖动定高、松开提交 |

R98 的 axismeld_planar 未对外发布，将其统一为隐藏、不存盘的 axismeld_shape。NONE 维持原生操作，STANDARD 走明确指定的立体，PLANE / SQUARE / CIRCLE 用 CUBE 放置平面，TORUS 用 CYLINDER 的轴与吸附。保留已有 axismeld_nurbs 的 NONE / ONCE / REPEAT，网格以 axismeld_repeat 选择是否连续。排除错误组合，脚本按静态 RNA 枚举确认支持，不用其它形状冒充。显式走该入口时，单次、连续都由同一模态管理，物体模式和集合保持一致才能继续，不写工作区激活工具，不改单独的 Blender 工具与键位。原生放置工具和老宿主继续走原有路径。

从预览读取实际尺寸和旋转。多边形命令继续使用 Blender 原生网格添加，圆环参数由 add_mesh_torus.py 的主半径和截面半径接收，限可表示范围及有孔的截面，任意比例仍从参数格进入。原生圆环遵循进入编辑模式偏好，进入编辑即结束连续放置。NURBS 圆环由 editcurve_add.cc 的 CU_PRIM_DONUT 生成有理曲面，保留默认的 3 比 1 半径比例。视图对齐偏好下沿用球体已有回退，避免两次方向变换。拖建按形状显示状态与预览，鼠标在两步之间移动不提前提交。有效预览可交给 Q/W/E/R 或右键完成，取消和无效尺寸不建几何。沿用原有原生命令撤销、选项格、无交互路径和默认关闭的开关。
