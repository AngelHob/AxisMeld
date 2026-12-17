# Maya 快速集显示名与原生节点重名

CREATE 在建立几何、形状、材质以后才写集合。原实现把 c.objExists(dest) 直接作为失败条件。物体 Cube 与组 Cube、组 CubeShape、persp、time1 或 initialShadingGroup 都会阻止整份文件生成。另一例是原工程中存在 ns:Cube 和组 AxisObject，另存新工程时 _safe_name 把带命名空间的对象改为 AxisObject。PATCH 还存在延迟改名，先写组会抢占物体预定的新名字。

仅在 Maya 侧选择集合节点名称。合法未占用的 ASCII 名继续使用原名，其他名称和与几何、默认节点、同一批组的物理名称或待改名物体冲突的名称复用已有 AxisQuick_ 哈希显示名属性。旧中文名哈希沿用。若首个别名也被占用，按显示名和序号确定性产生最多 31 个候补；全部占用则拒绝。读端只对名称与该族哈希严格匹配的节点恢复原显示名。运行中的 Maya 内置菜单展示实际节点名，AxisMeld 重读后恢复显示名。

现有用户 objectSet 名称、同名显示标签和歧义来源仍受保护。禁止复用、改写、清空或删除同名的其它集。旧组仍需 UUID、源显示名与旧成员摘要，命名空间中的既有节点不允许改名。已有用户同名属性不覆盖。对齐组名只在确定合法来源之后进行，不改变成员 ID、拓扑、组件域、引用及只读规则。对象与组件混组、同名组在上游继续跳过或按原规则拒绝。

独立测试 tests/python/axismeld_maya_name_conflict.py 只测新增冲突，不触发旧套件。默认仅 Python。指定 --mayapy、--exchange、--output 才在私有桌面运行 Maya 2026.2，--fixtures 指向 axismeld_monitor_runner.py 所在目录。验证同名物体、形状、默认节点、Unicode、命名空间、用户组保留、先组后物体改名及新工程另存，ma 与 mb 各自重开，保留每个进程日志。
