# M53 · Maya 面书签原生转交验收

复用 M40 的面板证据校验、摘要和原生节点快照。M40 原脚本保留旧版 OBJECT_ONLY 回归。M53 从 M37 的 result.json 取得原生节点名和 UUID，同时限定五乘三 Patch 的三个面集分别为 7、1/2/3/6/7/8 和 6/7/11/12。只读原件，按格式复制到全新隔离目录。

1. 每个格式仅导入一次。AxisMeld 后台 native_scene.load 返回 3 个面书签、0 个物体书签、0 个快速集，不再报告 OBJECT_ONLY。查真实来源摘要，检查 Patch、Control 的目录和编辑态面成员，禁止生成同名快选组。保存独立 .blend。
2. 新 AxisMeld 进程为每个指定分支重新打开这份基线，核对原始目录与成员，再执行 native_scene.save。preserve 只将 Patch 的 X 平移 12.5 厘米并 PATCH。new 新建同格式原生工程，允许重新分配 UUID。edit 将来自面的组改名为 PanelReview，边组更新到从 0 计数的面 4，点组在本地删除，核对本地成员后仅以组变更触发 PATCH，必须明确报告 SOURCE_SET_RETAINED 和被保留组名。
3. 结束写入后另起隔离 mayapy。用 Maya 2026.2 直接重开源副本和输出，均禁用脚本节点和引用加载。检查所有 bookmarkModelView 的名称、真实展开面路径及 UUID，排除冒充 gCharacterSet。两种 PATCH 需保留原始物体和形状身份、局部几何、约定变换，编辑时第三组仍在原位且 UUID 不变。新建输出验证成员、三组身份唯一及面顺序。所有输入、基线、输出都在各自后续阶段检查 SHA-256。

复跑使用 tests/python/axismeld_face_bookmark_transfer.py。--fixtures 可传仓库根或 tests/python，--helpers 可传 M40 根、stage 或 tests/python。省略 --helpers 时从夹具目录找 M40。--case 可重复指定，默认依次执行 preserve、new、edit，共享一次导入和一次独立 Maya 验收。--extension 可限 ma 或 mb。每次使用尚不存在的输出目录。--check-only 仅核对面板证据与分支预期，不启动宿主。

```powershell
$base = 'D:/source/AxisMeld-build'
$test = "$base/face-bookmark-transfer-20261218/stage/tests/python/axismeld_face_bookmark_transfer.py"
$common = @('--seed',"$base/maya-components-20261218/panel01",'--fixtures','D:/source/AxisMeld-phase0','--helpers',"$base/maya-bookmark-roundtrip-20261218/stage")
python -B -X utf8 $test @common --check-only
python -B -X utf8 $test @common --blender $exe --mayapy $mayapy --output "$base/face-bookmark-transfer-20261218/work/pair01"
python -B -X utf8 $test @common --blender $exe --mayapy $mayapy --case edit --extension mb --output "$base/face-bookmark-transfer-20261218/work/edit-mb01"
```
