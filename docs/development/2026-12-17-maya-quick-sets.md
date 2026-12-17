# Maya 原生快速选择集直传候选（隔离验证）

2026-12-17。仅作为 maya_direct 的独立适配器，以 Maya 自带 Python API 2.0 读取实际 DAG 与组件，不拼 MEL，不用短名搜索成员。Maya 2026 scripts/startup/ModCreateMenu.mel 958、973 通过 sets -text "gCharacterSet" 建立快速集，buildEditMenu.mel 65 按该值列菜单。仅接收精确 objectSet 且 text=gCharacterSet，排除默认节点、普通空标记或 gObjectSet、着色组、字符节点与专用限制集。组内有属性、嵌套、UV、形状级整物体、实例、歧义、多形状或未传输对象时整组跳过。普通集不处理。读端同时返回 quickSetWarnings 结构化原因和兼容现有 warnings 的文本。写端无效请求中止整个候选，不作部分覆盖。

## 协议 1

可选 quickSetsVersion=1，quickSets=[{id,name,sourceName,sourceHash,members:[{id,domain,items}]}]。旧组 id 为 Maya 集 UUID，sourceName 为原显示名，sourceHash 为成员按 (id,domain) 排序后 json.dumps(...,sort_keys=True,ensure_ascii=True,separators=(',',':')) 的 ASCII SHA256。新建 id 为空串且无来源。成员 id 严格对应直传节点 id。OBJECT 的 items=[]，点 POINT 和面 FACE 为严格递增零基整数，EDGE 为严格递增的无向端点对 [lo,hi]。单组允许跨对象及点边面混合，不混整物体和组件。没有空集和隐式删除。每个组件目标的顶点数与完整有向面环由 CREATE nodes.mesh 或 PATCH 独立 quickSetMeshes={id:{total,faces}} 提供。只容许面内同向循环位移。边须由唯一原生边对应。

## 安全边界

PATCH 依赖外围原件哈希、原批次和完整对象绑定，集合解析还逐组验证 UUID、原显示名、旧成员哈希。仅更新请求明确列出的完整集合，禁止覆盖其它集合。写前检查限制、锁、引用及分区。新名称若无法安全用作 Maya 节点名，以确定性 ASCII 哈希生成独立名称，用专属字符串属性保存 JSON 显示名，属性与节点哈希相符才解释。已有非本模块属性不得覆盖。命名空间中的集合禁止改名。全组预检后仅在隔离进程内写入，立即核验并在临时文件重开后复核对象 UUID、组 UUID、成员及拓扑，禁止 forceElement。失败由直传 worker 丢弃临时场景，不提供用户会话内撤销。仅集合变化也需经过 Maya 验证与暂存，Max 分支不消费该协议。

## 验证与接入

纯 Python mock 检查过滤、越界、错误身份、同名、错误拓扑、原组保护、回调改写与重开结果变化。独立 mayapy 夹具串行覆盖 .ma 和 .mb。启动器将适配器和 maya_worker.py 复制到同一临时目录。与 Blender 联合验证见[往返记录](2026-12-17-set-roundtrip.md)。

## 复跑

本目录运行 python -B axismeld_maya_quick_sets_test.py，当前 14 项通过。若将测试移入 tests/python，请将适配器目录加入独立测试进程的模块搜索路径。

从仓库根目录运行 `python -B tests/python/axismeld_maya_quick_sets.py --mayapy "C:/Program Files/Autodesk/Maya2026/bin/mayapy.exe" --tests tests/python --exchange scripts/modules/axismeld/exchange --output <全新目录>`。exchange 优先加载 maya_direct、maya_worker 与已接入的 maya_quick_sets。若未接入，则从测试脚本同目录加载适配器。每个进程 environment.json 记录实际模块路径。seed 生成原生文件，ma、mb 两个独立进程分别打开并检查原生标记、包含不支持成员的整组跳过、新建、更新、中文改名、无关集合、旧凭证、重开和变换节点改名，另检查 CREATE 外部 ID。保留 seed 文件哈希、result.json、events.log 与每种格式的 read.json、verified.json。此夹具直接调用适配器，未覆盖 Blender 绑定及外层发布逻辑。

Maya 原生限制属性来自 scripts/startup/setFilterScript.mel 84–104。写端仅哈希目标组件网格，原件指纹及 Blender 原始对象绑定仍是前置条件。未列出集合不加入写入计划，重开复核覆盖本次显式写入组。夹具另对普通集、含 UV 的集合、混合集、着色及未编辑的快速集比较原生读数。

## 同一 DAG 多域回归

maya-qs01 的 seed.ma 81、335–336 连接了 BoxA 的点与边，ma/read.json 漏边。maya-qs02 的原生探针验证按索引的 MSelectionList.length() 对 Parts 返回 2，getComponent(0) 只含点，而 MItSelectionList 迭代三次取得点、边、面。改用未过滤迭代器逐项核类型。遇到插头、非 DAG 或未知域立即拒绝整组，禁止用短名拼回。纯测模拟同 DAG 按索引仅可见第一域。

串行执行 maya-qs03，seed、ma、mb 进程均成功退出，result.json 通过。独立核对 ma 和 mb 两份 read.json 与 verified.json，Parts 原组点 [3]、边 [[4,5]]、面 [1]，更新为中文名后保留同一组 UUID，点 [0,2]、边 [[4,5]]、面 [0,4]。适配器 SHA256 为 D64150F0303536FDC6EEC2EC13D89F58B4DEEA8D5EAE975D64BE3420219AEE61。此结果局限在独立 Maya 端，Blender 对接另验。
