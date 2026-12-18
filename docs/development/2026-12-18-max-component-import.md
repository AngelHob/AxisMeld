# 3ds Max 单物体组件集导入

## 读入和身份

2026.3 的 max-raw01/result.json 中，句柄 2、3 各有同名 ProbeSet 点、边、面组，场景另有同名物体组。现行 quickSets v1 在 Max 要求 OBJECT、原名唯一、有原始顺序摘要；maxSetsVersion=1 的清单会授权物体组回写。保留该协议。只有 .max READ 可附加 maxComponentSetsVersion=1 与 maxComponentSets 数组，仍提供 quickSetsVersion=1 和 quickSets（可为空）。每项仅含 handle、domain、name、items。handle 是 Max 节点句柄的十进制字符串，必须精确对应节点 id；domain 是 POINT、EDGE 或 FACE。零基点号、由小到大的无向边端点对、零基多边形序号均不得重复。数组顺序可归一化。同一 handle、域、原名重号时两行都跳过。

上游只发普通无修改器、无共享、非外部的 Editable Poly。传输几何没有原始类标记，接收端不能仅凭三角形或对象名证明 Max 类型。接收端核对传输节点与安装映射、meshInstances、实际用户和编辑状态，以及真实点数、面环顺序和边端点。单组不可表示时给警告，不借用其他同名组。批次协议缺项和版本错误拒绝。显式保留普通物体组清单、绑定和既有空清单语义。

## 本地表示

用临时组件行复用 set_members 的拓扑验证、_store、写入后解析和原子发布。只创建本地单物体组，令牌独立，标签包含域、实际导入物体名及原组名，80 字以内。碰到预留标签按序加后缀，保留对象快速集和原书签名字。超长标签仅缩短显示。不得将展示名当作原始身份。节点仍有原 handle 和来源批次；本轮无稳定的原生组件组回写凭据，组件记录无 origin，不进入可写 manifest，不把组件令牌借给物体集。将来若支持回写应向原文件重验 handle、域、原名、拓扑和成员，不能从本地标签猜测。

quick_sets 仍统计场景物体组，另给 max_component_sets。Max 原有写入警告保持。新字段不允许 CREATE/PATCH 或 Maya 读入。Maya 的 QUICK SET、独显书签和面书签继续原路径。离线用真实目录及三角形夹具覆盖同名、点边面精确还原、名称碰撞、重复导入、越界/坏端点、共享、错误版本、不可写入与物体组回写独立。宿主、原生探针与 UI 由独立流程验收。

从仓库根目录运行 `python -B -I -X utf8 tests/python/axismeld_max_component_import_test.py -v`。六项离线测试通过。既有 Max 物体组与 Maya 书签绑定共 25 项以同一候选模块加载通过。离线夹具用三角形验证拓扑与回写边界，实机结果见[原生对照](2026-12-18-max-component-read.md)。
