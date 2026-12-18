# 3ds Max 2026 Editable Poly 子对象命名集原生对照

## 目的和判定

当前 object 命名集测试只覆盖场景级 getNamedSelSetItem。先独立验证 Editable Poly 在点、边、面层级保存和恢复的能力，不改交换协议或产品。只测无修改器的两个独立本地对象，使用相同显示名、不同节点句柄，原生数据为两个相邻四边形和一个三角形。两对象的点、边、面组以及场景物体组均名为 ProbeSet。用不同成员和不同的临时选区来识别层级污染、节点误绑及仅返回当前选择的假阳性。

本机 2026 的 Autodesk.Max.xml 和程序集元数据提供 IBaseObject.NewSetFromCurSel 与 ActivateSubSelSet 的 ref string 签名，以及 NumNamedSelSets 和 GetNamedSelSetName。以固定 MAXScript 通过托管接口访问当前编辑对象，数据不拼接入脚本。IGlobal 同名读写函数的层级参数是 NURBSSubObjectLevel，不用于多边形。方法可见不等于 Editable Poly 支持。分别留存进入层级、当前选区、创建、枚举、回选步骤，未知或失败不宣称通过。

1. Python 调用现有 run_private、_environment、_max_command 分两次串行启动独立 Max。每次使用不同的私有桌面、INI、脚本副本、nonce 和临时目录，开启安全场景。禁止附着已有窗口或加载外部工程。起始已有节点、场景文件或命名物体集直接拒绝，不调用 reset 清空现场。
2. 第一个进程创建物体及场景组，按层级建立子对象组。先验证初始成员，再换成互斥的临时选择后回选。退出子层级后保存到全新 seed/probe.max。记录物体句柄、拓扑、场景组以及每次枚举和回选结果。
3. 第二个进程仅允许重开本轮 seed/probe.max，载入前后及退出后验证 SHA-256。不得另存。按句柄逐个核对节点身份、拓扑、组名、成员编号和几何。点用局部坐标、边用无向端点、面用有向环，不用三角化网格替代。每次回选前另设临时选择，文件保存时的当前选择仅观察。以两个进程均正常退出、证据一致且源文件未变为通过条件。
4. 根目录 result.json 只在两段核验通过后生成，events.jsonl 和 error.txt 分阶段保存。未覆盖修改器、实例、隐藏、XRef、另存修改及交互窗口行为。若标准 API 无法操作，保留证据再决定后续探针，不退回自定义属性模拟。

从仓库根运行 python -I -B -X utf8 tests/python/axismeld_max_subobject_probe.py --output <新目录>。孤立候选需额外指定 --exchange <仓库>/scripts/modules/axismeld/exchange。

## 本轮结果

两个独立的 3ds Max 2026 进程创建、重开成功。场景同名组与两个同名物体各自的三组成员均与基准一致，源文件校验未变化。隐藏和写回要分开验证，不能从可见对象的回选推断。

## 后续边界

1. 记录原文件哈希。保存到新文件、独立重开，再做只改本地无关对象的 PATCH 和同拓扑顶点修改，核对每组。面比较有向环，边比较两端点，点比较编号和位置，勿将求值三角面编号直接当原多边形编号。
2. 单列空组、隐藏成员、实例、修改器局部组、XRef 和非 Editable Poly。不能确定成员归属时不扩大成物体成员。未验证前不增加传输字段或写入支持。
