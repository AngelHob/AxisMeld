# NURBS 曲面起始等参线

Maya 2026 startup/defaultRunTimeCommands.mel 第 5342–5374、5725–5746 行及 others/subdivToggle.mel 第 22–46、99–107 行确定六项范围。[Autodesk NURBS Options](https://help.autodesk.com/cloudhelp/2024/ENU/Maya-Basics/files/GUID-5C602C46-990B-4E49-9FBE-6EF43AC43969.htm) 将起始曲线、片中心与编辑点分开。

|命令|结论|
|---|---|
|ToggleMeshPoints / Edges / Faces|subdivToggle 1/2/3 操作旧式 subdivision surface 的 dispVertices、dispEdges、dispFaces。保灰，普通 Mesh 显示已有独立命令。|
|ToggleEditPoints|toggle -editPoint 显示参数节点位置。不能用 CV 代替，求值采样也未必落在节点处。保灰。|
|ToggleSurfaceFaceCenters|toggle -surfaceFace 是 NURBS 片中心。不能使用多边形面心或控制网格中心。保灰。|
|ToggleSurfaceOrigin|toggle -origin 显示曲面起始曲线。接当前视区活动已选曲面，保留对象原点显示。|

GitHub 搜索 NURBS surface origin overlay，找到的 [PsychoVertex/blender-plugin-extensions](https://github.com/PsychoVertex/blender-plugin-extensions) 为物体显示方式和物体原点操作，未找到可复用的节点或片中心显示。无需外部包。

blenkernel/intern/displist.cc 第 1061、1205 行将 SURF 求值为 Mesh，按 U 行、V 列采样，mesh_convert.cc 第 212 行顺序复制。用 evaluated_geometry().mesh 取首列的 U 向线和首行的 V 向线，周期方向补闭合。形状采样跟随 Blender 视口分辨率，不生成曲线或临时场景对象。仅对无修改器、单片二维 NURBS 的活动已选曲面，限 4096 个起始线采样点、262144 个求值点。隐藏控制点的编辑网格、区域裁剪、局部视图及关闭叠加时停绘。只缓存本地空间数值，求值几何更新、撤销、重做和载入时清理。每视区显示偏好跟随活动选择，不改文件和选择。

待验普通非端点曲面、U/V 分辨率不同的周期圆柱、编辑控制点后连续刷新、切换活动对象和区域、撤销重做、关闭叠加及遮挡。不接拾取，不引入新的快捷键。未运行或验证。
