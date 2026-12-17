# M65 · 混合角色原生 Maya 工程回写

本例直接用 Maya 命令新建两块原始网格。沿用 M53 的隔离进程、M40 的原生节点和网格快照及既有 exchange 环境。M53 主驱动只读既存面板样本并要求重开 .blend，本例不重复这条路径。没有用户工程输入。

| 名称 | Maya objectSet.text | 初始成员 | 写出后 |
| --- | --- | --- | --- |
| BothPanels | bookmarkModelView | Patch、Control 整物体 | 不变 |
| PanelFaces | bookmarkModelView | Patch 面 0、7，Control 面 1 | 仅更名 PanelReview |
| QuickFaces | gCharacterSet | Patch 面 2，Control 面 0 | 不变 |
| MixedKeep | bookmarkModelView | Patch 面 3 和点 23，Control 面 0 | 始终保留原混合组 |

1. Patch 为 5×3 四边形网格，Control 为独立 2×1 四边形网格。两个格式共享一次独立 mayapy 建模，保存前直接核对名称、UUID、文本和展开成员，特别验证同一 DAG 路径下的点和面确实共存。禁用自动加载与脚本节点。
2. 每种格式各用独立 AxisMeld 后台配置，native_scene.load 从原件读取。必须是两物体、一个物体书签、一个面书签和一个面快速集。MixedKeep 须收到明确整组跳过提示，不能拆分。核实两网格的真实成员与原文件绑定。只通过 face_bookmarks.edit 重命名纯面组，再将 Patch 的 X 平移 12.5 厘米。native_scene.save PATCH 到同格式新路径，要求只写一个物体和一个面书签。
3. 全部写出后另起一个隔离 mayapy。以禁用脚本和引用的方式分别重开原件及输出。按原生 Maya 查询核对四组的角色、UUID、展开成员和名称，排除新增、拆分、丢失、降级或改动不支持的混合组。核对两形状及物体 UUID、局部点坐标、面环、变换，以及输入和输出的 SHA-256。任何阶段失败均保留该批记录，不重写文件。

默认顺序执行两格式。--extension ma 或 mb 限单格式。--fixtures 指向主仓 tests/python，--helpers 指向 M40 tests/python。合入同目录后两者均可省略。使用 Maya 2026.2 mayapy.exe 和 Windows 私有桌面，输出必须为包外全新目录。

```powershell
$b = 'D:/source/AxisMeld-build'
$test = "$b/face-bookmark-mixed-20261218/stage/tests/python/axismeld_face_bookmark_mixed.py"
python -I -B -X utf8 $test --blender $exe --mayapy $mayapy --fixtures D:/source/AxisMeld-phase0/tests/python --helpers "$b/maya-bookmark-roundtrip-20261218/stage/tests/python" --output "$b/face-bookmark-mixed-20261218/pair01"
```
