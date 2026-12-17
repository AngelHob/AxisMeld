# 保留原生网格实例

[共享底座防护](2026-12-18-shared-objects.md)验证了单端保护，当前 Blender 每个对象都创建独立 Mesh，创建新场景时也不保留链接。目标是在能证明完全共享时保留对象级实例。源文件 PATCH 仍遵循单端保护和原样复制，绝不自动令某个兄弟承担另一端的编辑。保留 BAR-12、PR-09 及既有功能。此项不改内核。

## 协议和证据

- 版本 1 原生 JSON 增加可选 meshInstances。非空时为列表，每一行是至少两个不同 mesh 节点 id 的列表，各行互斥，顺序不影响判断。只允许出现在 READ 和 CREATE。行内每条记录仍有完整 mesh 字典。只按实际对象数据关系判断，严禁按名称、坐标或网格哈希自动归组。
- 原生 READ 在证据充分时输出 meshInstances。若拓扑、面角法线、单位、UV、材质槽或面分配有任何差别，整组展开为各自独立的原完整记录并保留 Instances expanded into separate objects / 实例已展开为独立对象 提示。其他无法证明的组同样保留并提示。记录明确支持的关联组，禁止把独立副本混入，不能把 Reference 凭同一底座重建成普通 Instance。暂不为相机、灯光、外部文件、历史或修改器重建实例关系。
- 统一校验在 direct.validate。结构不合法直接拒绝，禁止猜测。父进程的 blender_scene.build 严格按该表创建共享 Mesh。导入后各个对象保留其名称、独立变换和父子关系。只在当前导入批次内关联。将共享关系和成员的签名绑定到来源，旧工程读写不变。导入时可以看到链接提示，以便了解编辑影响的范围。选择集有独立来源与归属，绝不借此扩大成员。
- 从 Blender 新建原生场景，native_scene.save 在普通节点和选择集收集完成后，从实际共享同一 Mesh 的对象生成 meshInstances。仅限被导出的对象。只有一件时按原单体传递。整组几何和全部 mesh 字段必须一致。遇到修改器、求值、形态键、库引用或编辑归属冲突，保留展开和具体警告。Maya 书签和对象级快速集按唯一 transform 路径处理，组件集若与共享 shape 冲突则优先保留各组，按独立网格创建。Blender 原生集合实例另有含义，原有提示与 FBX 入口保持。
- 原生 CREATE 接受已证明的行。Maya 使用 [parent 命令](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/CommandsPython/parent.html)的 shape 实例，唯一 transform 各自保留全路径、名称和独立变换。Max 使用[原生节点实例](https://help.autodesk.com/cloudhelp/2024/ENU/MAXScript-Help/files/3ds-Max-Objects-and-Interfaces/Node-MAXWrapper/Node-Common-Properties-Operators/GUID-D1D7EB56-A370-4B07-99B4-BC779FB87CAF.html)，父子与矩阵按既有顺序应用。保存前和重开后核对期望共享分组，避免全展开或误合并。保留多实例的材质关系、名称和单独寻址。
- PATCH 不使用 CREATE 的共享表。原件和相关实例集仍以原生宿主为准。新的导入绑定中如发生拆分、错误链接，不能把原样复制冒充完成，提示用户使用新建导出。共享网格的几何编辑仍拒绝写入原生文件，独立 transform 改名、位移及改动无关副本可正常回写。

## 验收

以一对共享网格及同外观独立副本作为正反对照。覆盖父层级、不同局部变换、UV、材质和法线。比较创建后原生独立重开、往返再次导入、.blend 重开及改名回写的共享分区。验证只选一件导出、材质或修改器有差异、绑错来源、反向枚举顺序等。保留原用例与证据，变化仅在有完整证明的类别。由整合者串行运行宿主，避免相同测试重复执行。

## 旧版本导出保护

在真实 .ma、.mb、.max 试验尚未交付的第一版绑定中，尝试给 _axismeld_source_v1 增加 instanceManifest。用 Workshop 中的 is_source_tag 读取，6 条合法来源记录全部无法识别，旧 FBX、glTF 导出器开启自定义属性后有带出本地路径的风险。因此取消该字段，复用原成员摘要。无关联时保持旧哈希算法。有关联时同时对全体源标识、按组规范排序的多重成员关系计算哈希，不把库名、路径或会话内指针当作关系。旧版仍可正确过滤相同字段的来源记录，但旧版回写不能核对新的关联关系，应当拒绝。新版本在尝试写任何副本之前识别拆分、错误合并与成员缺失。

复用合成原生工程已经核验的导入数据，只在本地重建来自相同来源的新 .blend。使用上一版独立程序重新打开它，验证开启 FBX 自定义属性及 glTF 附加数据导出时，来源记录和本地路径不出现。保留另一个物体上同名的普通自定义属性作为阳性对照。

## FBX 与 glTF 的材质和来源

旧版导出器已核认新关联摘要的全部来源记录。同一材质、同一槽序号、同一 Mesh 仍触发 FBX “Cannot register a valid material index”提示。先重读旧输出检查实际面材质。只在已有的材质索引确实与第二个对象给出的序号不同才报冲突。原有重复材质槽折叠、物体级覆盖、FBX 连接及导出设置保持原样。对照独立副本和同一共享 Mesh，保留用户自定义属性。

## 复验

在仓库根目录运行。以私有临时配置和已包含本批脚本的 AxisMeld.exe 测试，三个宿主任务串行执行。环境变量示例中 $current、$old 为新旧可执行文件，$out 为新的测试目录。首次失败保留目录和输入。仅对未成功的阶段使用 --stage load、patch 或 verify。

```powershell
foreach ($fmt in @("ma", "mb", "max")) {
    python -B tests/python/axismeld_instance_roundtrip.py --blender $current --output "$out/$fmt" --format $fmt
    if ($LASTEXITCODE) { throw $fmt }
}
python -B tests/python/axismeld_instance_compatibility.py --blender $current --previous $old --output "$out/compat" --seed "$out/ma" "$out/mb" "$out/max"
```

兼容测试不再启动 Autodesk 宿主。保留原生读出的记录，检验摘要及回写请求与上一次成功记录相同，输入必须由同一环境生成。FBX 对照用 axismeld_instance_fbx.py 的 --baseline 和 --current，输入为新生成的 compat 目录。原件不在交付包内。
