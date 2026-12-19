# 软选择的跨网格范围

## 结论

保留 Q/W/E/R 的“体积”与灰色“全局”。在 Blender 的多物体网格编辑中，体积已经能影响一起进入编辑模式、但没有选中任何顶点的第二张网格。不能将相同操作再次注册到 Global。[Maya 全局衰减](https://help.autodesk.com/cloudhelp/ENU/MayaCRE-Basics/files/GUID-60FD5F79-AC1D-46DE-B66D-2FBE73E15A30.htm) 会变形没有进入编辑模式的其他网格。跨越编辑模式的数据若不参加同一次撤销，会造成部分物体已改而无法一起恢复。此时不复用体积冒充全局。

## 依据

- [Autodesk Select Tool · Soft Selection](https://help.autodesk.com/cloudhelp/ENU/MayaCRE-Basics/files/GUID-60FD5F79-AC1D-46DE-B66D-2FBE73E15A30.htm) 定义 Volume 和 Global 都用空间距离，Global 将影响扩展到半径内原选择之外的网格。Object 变换整物体，无法代替组件变形。Maya 2026 scripts/others/commonSelectOptionsPopup.mel 第 83、95、101、107 行分别使用 3、0、1、2。
- scripts/modules/axismeld/tool_hotbox.py 第 87、166–172 行全局为 NW 灰项，四工具共用。soft_selection.py 的 run 在选择体积时启用衰减并关闭投影和连通限制。曲面开启连通限制。
- source/blender/editors/transform/transform_convert.cc 第 825–883 行按当前模式和视图收集物体，网格编辑按数据去重，容器带各自世界矩阵。transform_convert_mesh.cc 第 1698–1729、1837–1886 行跳过锁定形态键和隐藏点。仅未开启比例编辑或开启连通时排除零选点网格。transform_convert.cc 第 686–704 行剔除空数据容器，未以选中数为条件。
- transform_convert.cc 第 185–294、752–763 行对所有容器共用一棵选中点 KD 树，体积模式按各自世界变换计算最近选中点距离。transform_generics.cc 第 1290–1317 行以 rdist 和半径计算衰减。未进入本次变换容器的第三张网格没有该计算路径。

## 最小方案

仅调整原有提示，不新增设置、切换模式或改动几何。可复用 tool_hotbox.py 的灰项原因和 soft_selection.py 的体积提示，并在 translations_ui.py 同步两条译文。

- 体积：按三维距离衰减，关闭投影。共同编辑的网格即使没有选点也可能受影响。
- 全局：要跨网格衰减，请将目标一起进入编辑模式并使用“体积”。未进入编辑的网格不参与。

示例为独立网格 A、B 同时编辑，仅 A 有选点。B 中半径内的未隐藏点可受影响。另一个未进入编辑的独立网格 C 不参与。共享同一 Mesh 的其他实例仍会显示数据变化，不能承诺实例相互隔离。单网格的颜色反馈限制造成多网格不着色，不代表衰减停止。以上来自源码阅读，未运行或实测。
