# AMMC1 的三种合并验收

依据 2026-12-17-merge-order.md。采用本次新建的 production 输出及已完成的 relations-20261217/production01 或 groups-20261217/release-bg06/production。两份既有目录已核实中央两点和右邻边均有 shape=[2128,1064,true]。不接受开发中间件作为有序合并证据的对照，不放宽缺失 shape 时的保护。

1. production 的 cuts 阶段保持原独立几何基准，只在 merge 一项临时限制 inherit=False，核查 36 次令牌及退出后恢复原函数。九项总计 313 项原几何精确、11 项拒绝，不将继承结果改算成原几何。
2. 旧目录回放在独立载入后执行原生 CENTER，核对新增字段以外的目录完全不变，再仅在此测试副本恢复原始目录。复用同一路召回，不修改产品解析器。保留 25 项原样、8 项边面继承、3 项拒绝。collapse 保留原 435/468 项来源对照、18 项负例和混合域、三角面、完整同构替换测试。旧件以 merged.blend 保存并独立进程重开，不允许重开时再删字段。
3. 安装件原生轨重新加载控制件及有集工程，合并及召回全程不打桩。以合并前遍历顺序记录端点坐标和身份向量，核对两个点组的 AMMC1 有序编码、校验字段和原目录内容。中央 A=(12,5,1) 应先于 B=(13,5,1)，A 组选择中点，B 和消失边拒绝且不动现场。结果必须为 25 项原样、9 项继承、2 项拒绝。保留绕向及两片缩三角面的原断言，核对无集资产、原生属性及用户同名字段。独立保存 merged-ordered.blend 和重开，核查令牌、目录及所有选择结果。
4. origins 中原有的数组反转在合并之后，不能用于判定保留端。新增 ordered_origins 逐例在合并前用独立整数层记录点序。合并后照旧逆序、翻面和移动，延续旧边面成员编号对照。合并点的整数层值可能由 Blender 插值，不再具有原编号含义；只对这一点以合并前胜者、后续位置及唯一性核查。

两个脚本均支持 --blender 和 --output，独立副本可用 --fixtures 指定含 axismeld_test_environment.py 的目录。collapse 额外传 --baseline <原生产输出>。正式安装件不要带 --workspace。production 下 cuts/merge.json、merge-legacy.json、merge-product.json 分别存储三个口径。collapse 的 result.json 分别列出 create/reopen、ordered_create/ordered_reopen 与两种 origins；每个后台阶段留存 checks.json 与 events.log。
