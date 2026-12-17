# 在视窗显示 Max 外部场景

[引用保护](2026-12-18-reference-protection.md)用外部对象库、外部场景库和本地面板组成一份原生工程。Max 2026 的 rt.objects 只有本地与对象引用共 3 个节点，不含场景引用树内的两个节点。导入时出现缺件，虽然原生副本保存正确。目标是展示可验证、已加载且可见的外部场景，同时继续保留原件和外部依赖。沿用 BAR-12、PR-09。

1. 只在 READ 从每一棵已验证的可见 XRef Scene 树另行读取。引用节点使用以 max-xref: 开头的私有字符串身份，组合场景序号和树内映射，限于本次读取。无需跨会话匹配临时句柄，不能把同名节点当作本地节点。保留实际子级层次。根物体直接取世界变换或在可证实时按实际绑定父级求局部矩阵。不猜测未加载、隐藏、无法验证或嵌套的分支，保留提示。原场景只有外部树时应能读入这棵树。
2. 只是一个受控快照。仅在宿主起始帧读取，不在引用节点上放置 Edit Normals、调用修改器面板、转换或保存源文件。可编辑多边形保留原始多边形、UV 和面材质。可使用从只读 TriMesh 按三角面和点映射回原多边形的角法线，无法完整核实则明确提示重算，不能用错误对应。其他求值模型用既有三角网格。保留静态简单层级与变换。不能读取的一棵树不添加任何半成品，显示区别于完整导入的原因。
3. 单独保留读取提示，不加入 Max 原生命名集，不改变实际 XRef。使用新的显式导出可以创建本地几何。原件回写仅提交发生变化的本地对象，阻止把外部场景节点改名、改几何或加入原生命名集。未动外部场景不影响本地选择集、回写与纯复制。禁止在旧文件里凭新句柄添加丢失的对象。
4. 使用现成 max01 工程，验证导入的物体数、网格、局部与世界矩阵、UV、法线、面材质和集合。保存重开 .blend 后验证引用只读保护，再改本地物体名，原生重开核对两树与原件哈希。另测只有外部场景、隐藏、无法核实分支与跨树重名。场景原件和所有资产只读。

## 实测与限制

1. 3ds Max 2026 的混合工程沿用上轮 max01 输入，原件 SHA-256 为 d7de38ac69071b20b3aebfabce5f16dd37c809fa5c762984df1df14f853a11f7。旧版 3 个物体、2 个网格，本次 view01 为 5 个物体、3 个网格。新增 SceneRoot 和 ScenePart 父子关系、局部与世界变换正确，保留 8 点 6 四边面。已有 ObjectPart 仍为 8 点 12 三角面的求值结果。此例三个网格都没有 UV。重开 .blend 后尝试改名 ScenePart，在发出任何任务前拒绝写入，未生成输出。未改动复制与原件相同。只将 LocalPanel 改名为 LocalReview 并回写，Max 独立进程 review-view01 复验本地对象、集、外部树和引用状态等 10 项通过。输出指纹 bc4893651f5812604e51e1bf7733ced1dde7856330c220955ced3e80114e7c57。
2. 外部场景专用样例 empty01 的 only.max 无本地物体，关联三个独立文件，均使用 Mount、Plate、PlateMaterial，第三棵树隐藏。三个库均通过依赖验证。另两棵树共 4 个对象进入 AxisMeld。厘米换算后两个 Plate 的世界 X 分别为 −0.2 米和 0.2 米，父级 Z 为 −0.04 米，子级局部 Z 为 0.04 米。两个不同颜色的同名材质正确分开。总共 48 个角分别核对 UV、只读法线和 Blender 角法线，保存、清空再开 .blend 通过。三个库和主文件散列不变。show01 读入成功后验收程序误取 meshes 字段，check01 只回放已捕获的 READ 数据。改从宿主报告核对网格数，最终结果取真实 Max 传输 show02。主文件指纹 2d7eeb429f79912810388a0895ffdbe597cdc133d069b6fa7bd8c2f03d2eae1f。
3. 纯测检查只含外部树、重名、隐藏与未验证、迟发错误整树撤销、只读保护和角映射的异常路径。保持原有普通导入、原生复制和 FBX 后备入口。此功能不承诺 XRef 动画、材质网络、共享实例或嵌套场景的可编辑还原。外部场景的相对位图不猜测为主文件目录内的同名文件。无法证明角对应时提示重算法线，不插入修改器。树内若有隐藏节点而无法完整显示则保守跳过整棵树。真实制作工程、插件材质、手工操作仍待验收。

## 复跑

在隔离环境中串行执行。使用 tests/python/axismeld_max_reference_probe.py --exchange scripts/modules/axismeld/exchange --output <空目录 A> 生成混合样本。用 tests/python/axismeld_reference_roundtrip.py --blender <AxisMeld.exe> --xref-scene --source <A/source.max> --output <空目录 B> 完成导入和回写。再用前述生成器在另一新目录执行 --seed <A> --review <B/changed.max> --sha256 <该副本散列>。这些原生工程必须是测试脚本生成的可信文件。

额外给生成器指定 --preview-only，输出到全新目录 C。在 axismeld_test_environment.isolated_environment 创建的另一临时目录内，用 AxisMeld.exe --background --factory-startup --offline-mode --disable-autoexec --threads 2 --python-exit-code 1 --python <tests/python/axismeld_xref_only.py> -- <C> 复验。重放选项 --replay-read <已捕获目录> 仅供诊断，不能记作实际传输。
