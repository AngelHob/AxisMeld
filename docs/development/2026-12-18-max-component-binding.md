# 3ds Max 子对象集成员回写

仅对 READ 明示 maxComponentWritable 的原生节点，在既有 AMQM1 批次清单追加 maxComponentBindingsVersion=1 与 maxComponentBindings。每个成功导入的授权组以初始 token 作 origin，保存 handle、domain、原始 name、导入后 localName、排序成员 sourceHash 和 topologyHash。普通更新换 token 并保留 origin。局部标签只用于检测重命名。无授权时沿用本地目录，无来源身份。

捕获时先验证批次清单摘要，仅检查选择涉及的来源。遍历全文件目录排除同一 origin 的多个声明、复制品和跨物体组，复用 _Session 与 _members 做实际目录、证据和单用户网格校验。要求本地可见可写且无修改器，精确核对节点快照的零基有向面序列及起点，边取已核实的无向端点升序。每个网格只算一次拓扑摘要。来源成员未变时静默，发生变化时仅接受已换 token 的同域非空成员。

只为有效差异写 maxComponentEditsVersion=1 和 maxComponentEdits，每行仅含 handle、domain、name、items、sourceHash、topologyHash。拒绝项保留具体警告，其他未授权本地目录仍给原提示。物体组计数、Maya 和新场景导出不变。外层负责验证原文件、批次对象绑定、原生可写白名单和应用前再次核查。

离线以现有三角网格夹具验证安装、更新、重复导入、拷贝、改名、拓扑、选择范围与共存。模拟数据无法证明原生 Max API 的编辑能力或宿主保存重开。
