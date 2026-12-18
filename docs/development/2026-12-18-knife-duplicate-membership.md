# 活动多切割复制与三域快速集

现有 axismeld_component_knife_events 检查刀线经过已存组件，axismeld_duplicate_components 检查物体复制继承，axismeld_knife_duplicate_handoff 检查活动刀具、几何和联合撤销。还缺同一个编辑过程中新旧副本的逐成员对照。依据 cut-members 的单面折线规则和 duplicate_identity._components，独立复制保留原令牌、槽位和记录，另赋每个记录新 copy。component_sets._commit 对显式 UPDATE 分配新令牌。editmesh_undo.cc 保存原件目录及编辑网格，副本由内部 MemFile 恢复。此处仅核实本地公共选择集，不验证 Maya 格式传输或假设外部 UUID。

1. 复用真实 Maya 预设事件和四边面加三角面夹具。原件经组件集操作器建立三个组，分别为四个原角、左边界和四边面。选中四边面后三次落刀，悬停时 Ctrl+D。复制后两个网格的成员完全相同。Q 后原件的点仍为四原角，边变为指定两段，面变为指定两个五边面。副本保留四原角、整条左边、一个四边面。核对独立网格、编辑模式、选择历史和对应原始记录。
2. Ctrl+Z 一次去掉副本和切割，Ctrl+Y 恢复原件、相同副本目录和两套几何，再撤销。用原有三个标签逐个 UPDATE 到三角岛上一点、一边和整个三角面，形成独立历史分支。要求旧重做失效，重新开始相同刀线和复制，检查新令牌与新 copy 均无旧身份，两个对象的成员均只在三角岛。重复撤销重做该新分支，最终多物体编辑实际回选三域。
3. 实际坐标映射到夹具点位，边按无向端点，面按保向循环环对照。历史期间通过 members 读取原件，物体模式副本用临时只读 BMesh 和相同 _resolve 核实其物理层，不通过切换模式打断待测历史。各步重新取对象及 BMesh，不缓存跨撤销 RNA 引用。记录 states.jsonl、members.jsonl、events.log 和 result.json，区分成员错配、损坏、旧目录复活和几何故障。

运行 python -I -B -X utf8 axismeld_knife_duplicate_membership.py --blender <候选> --fixtures <主仓 tests/python> --output <全新目录>。私有桌面、无启动脚本、离线、不保存工程。仅对选择集读取和编辑使用 API，多切割、Ctrl+D、Q、撤销和重做均从真实窗口键鼠事件进入。
