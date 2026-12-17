# 原生直传的共享数据与安全回写

沿用[Max 命名选择集](2026-12-18-max-named-sets.md)和[原生直传](2026-12-17-direct-scenes.md)。本轮首先确认 .max、.ma、.mb 回写一个物体时，其他实例的共享数据不会被暗中改变。FBX、原样复制、普通几何写入和支持范围内的单节点改名、变换仍可用。这里只在隔离的合成工程运行，不加载用户场景。保持内核、文件格式和目录兼容，沿用 BAR-12 与 PR-09。

## 风险与设计

[3ds Max 复制、实例、参考](https://help.autodesk.com/cloudhelp/2026/ENU/3DSMax-Basics/files/GUID-9F0E9AC3-FAE6-46A6-83F3-591084220B12.htm)区分独立副本和共享底座。不能只据对象名、坐标或修改器外观识别所有者。先在 3ds Max 2026 中为不同底座分别创建相同的 Editable Poly，加 Copy、Instance、Reference 和只在 Reference 上的 Bend。独立重开，比较原始对象、底层对象的实际引用、实例表与直接依附节点。只改前者一个顶点，比较所有关联者。仅操作临时数据。验证无关联的 Copy 仍可改。照此判断是否需要补充原有实例判断。参见[引用关系函数](https://help.autodesk.com/cloudhelp/2026/ENU/MAXScript-Help/files/3ds-Max-Objects-and-Interfaces/MAXWrapper-Value/GUID-95453E22-A022-4543-B31C-A052CECD3598.html)。批量和逐对象法线读取均不能遗留临时修改器，清理失败不得作为普通法线缺失继续。

Maya 2026.2 单独构造共享 shape 的两个 transform、独立副本、重复命名和一组普通节点。共享 shape 不接受顶点、UV 等单端写入。仅操作唯一 transform 时仍保留实例级关系。验证改名、重开后共享 shape 的 UUID、transform UUID、完整路径、父子关系和顶点。遇到同 UUID 不同路径时不能把一条路径冒充另一条路径。实例、引用、外部文件路径三者分别对待。

原生补丁先完整验证共享关系再修改。以同底座实际关联节点构成集合，绝不持久化本次进程的临时对象地址。源文件只读，导入并再次创建独立工程时如展开了实例，需给出明确提示。现有原件回写优先保存真实关联。另存仅发布通过校验的副本，重开后身份、数据或拓扑关系不符则不发布。

## 验收

先做真实宿主失败样本或对照，再对暴露的缺陷做最小改动。相同场景不重复分派。仅一位整合者串行调度原生窗口和后台进程，其他成员在工作副本实现独立夹具或单元测试。整理原件和副本哈希、失败原因、可复跑命令和范围。外部文件相对解析另测。

## 结果

- 3ds Max 2026.3 先建立 4 对物体并保存重开。原生手改底座顶点时，Copy 不跟随，Instance、Reference、带独立 Bend 的 Reference 均跟随。对这三个共享样本，实例管理器、底座标识和底座依附者的结果一致。改前适配器的 23 项检查全部通过，原先的单端顶点写入保护已经有效，改名能够保留关联。未发现所怀疑的 Reference 越界写入。保留原检查，另在真正的 PATCH 重开后比较共享节点集合。每次载入重新计算底座，比较各组的节点句柄，不要求两次载入的底座句柄相同。
- Max 原生导入时出现了独立的法线问题。真实 8 个物体中，打开逐件 Edit Normals 上下文后，Max 自动将焦点切到同底座的另一个物体。三个源物体各自预期 6 面，实际查询 0 面。单独触发求值、三角网格快照、重新选修改器均无效。明确重选所属节点后均返回 6 面。修改后只重跑法线读取，7 个未修改盒子逐面逐角与法向比较，带 Bend 的物体检查求值法线数和单位长度。原 132 个有效面角增至 204 个，没有触发重算降级。Bend 仍按三角形传递，源文件不变。
- 针对清理和焦点的 19 个逐件分支及批量降级通过。安装修改器期间发生异常也核对原栈，删除失败、条目换成其他修改器、静默残留均终止，禁止误删。仅在清理成功后允许按旧规则降级。另外以一个四边面和一个三角面共用一条边、7 个各不相同的自定义面角法线新建 .max。独立重开无警告，7 个方向的最大向量差小于 2.8 × 10⁻⁸。
- Maya 2026.2 以相同叶名不同父组、共享 shape 和独立副本做 .ma、.mb 两组。先确认旧版会拒绝单端改共享顶点，仍能改单独副本及唯一 transform 名称。原来没有实例展开提示。加入中英文提示后，在两种格式读取的其余内容均不变。回写改名后用另一进程重开，完整路径、父组、transform 与 shape UUID、顶点及拓扑符合预期。加载前后按 DAG 各级 UUID 核对共享路径，不把改名视为换节点。

## 复跑

以下变量分别指向根目录中的 tests/python 和 scripts/modules/axismeld/exchange、独立的空输出根与本机 Maya 2026 的 mayapy.exe。每个程序完成后检查退出码再执行下一个。Max 通过现有桌面隔离启动。Maya 建立私有的用户设置目录。

~~~powershell
python -B "$tests/axismeld_max_shared_probe.py" --exchange $exchange --output "$out/max" --guard
python -B "$tests/axismeld_max_shared_transfer.py" --exchange $exchange --output "$out/transfer" --seed "$out/max"
python -B "$tests/axismeld_max_corner_normals.py" --exchange $exchange --output "$out/custom"
python -B "$tests/axismeld_maya_shared_probe.py" --exchange $exchange --mayapy $mayapy --output "$out/maya"
python -I -B "$tests/axismeld_max_read_test.py" MaxSingleNormalTest MaxReadTest.test_shared_or_full_retry
~~~

需要单独观察底座的原生传播时去掉 --guard。该观察模式会记录安全检查结果，使用前需确认 result.json 中 passed 为 true。法线单项使用 --read-only。Maya 仅改提示可用 --warning-only 加已有完整结果目录，单测新增回写校验使用 --patch-only。每次指定新的输出位置，复用前核对原件哈希。当前测试不涵盖 XRef、相对路径重定向或第三方节点。
