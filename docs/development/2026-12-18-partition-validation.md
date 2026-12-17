# M102 · 分离证据与失败路径的离线审查

参考 component-partition.md、component_duplicate.py 和 editmesh_axismeld_partition.cc。只运行标准库 unittest，借用 axismeld_component_duplicate_test 的三角形和 axismeld_duplicate_identity_test 的内存回执。无真实 bpy、bmesh 或文件载入。M94、M97、M98、M100 已有的成功分离、原生几何、存读和窗口历史不在这里重复。

- _maps 的记录顺序为各新件后接原件。共享点边可以跨片，原面不可重复。检验截断、尾部多值、计数错、重复面、单片重号、负值、布尔、漏原件。_mask 必须与记录域及令牌完全一致且升序、非空、合法。映射前置条件只验证编号，不能证明同域两个合法编号交换后的真实几何来源。来源证明依靠原生双向映射或原始数组，不能以坐标推断。
- 真实 prepare 对同一 Mesh 上的有效未选别名、空目录代表、缺槽、重号、只读目录和不可写 Mesh 做区分。源记录在 prepare 后被更改时不能进入重建。
- 原生 IDP 返回空或错误类型由 Partition::finish 的布尔检查和 RPT_WARNING 处理。prepare 失败或映射无效时仍调用两参数 finish，以便解除新件的原始回写凭证。检查多片中首个 ID 属性删除失败或对象只读时，后续可写片仍应解除已核实的回执，原件及用户同名内容保留，不得继续组件发布。纯测只覆盖 Python 接口，无法证明真实 IDP 转换和原生报告。
- 使用真实 sets.publish 注入提交后清理异常。清理一个网格失败不能跳过其他网格、不能使新目录失去物理层，所有可恢复的活动属性仍应按名称恢复。另核对首次发布后外层失败时保留两代物理证据。用最小内存属性对象模拟层操作。

按 tools/axismeld/quickcheck.py 的单文件运行方式，入仓后可把 ("tests/python/axismeld_partition_validation.py",) 放在组件复制单测后。临时候选独立指明主树。

```powershell
python -I -B -X utf8 D:/source/AxisMeld-build/partition-validation-20261218/stage/tests/python/axismeld_partition_validation.py --root D:/source/AxisMeld-phase0 -v
```

## 首次基线

11 项中 8 项通过，3 项失败。编号和来源检查、只读原件、空代表、冲突和缺槽均符合预期。上述失败保留为回归断言。

1. component_partition.py:260–262 遇到首个不可写新件或首次 ID 字段删除抛错后结束。两个反例中第二个可写新件均仍有与原件相同且可解析的来源回执。建议在校验输出列表后逐件尝试，仅对已证实的继承字段解除授权。任一失败后应报告失败并停止后续目录发布。此处没有模拟实际外部回写，不能据此断言已经写坏原文件。
2. component_partition.py:244–251 首个 _discard 抛错时两份已提交目录仍指向 fresh，第二个网格却仍有 old，两个活动属性均停在 fresh。建议分别尝试所有网格清理和活动属性恢复，最后上报最初失败，不触发第二次目录写入。保留 sets.publish 在无法证明回滚完成时清空待清理记录的语义。


## 故障隔离的共用范围

普通的多物体复制也会逐个解除写回身份。身份清理应对所有可写新件独立尝试，任一个失败都不发布新目录。分离时各网格的追踪层清理及活动属性恢复也要独立执行。某次清理报错后，不撤销已成功发布的有效新目录。
