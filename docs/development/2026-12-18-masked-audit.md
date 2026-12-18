# 双视区编辑副本的离线回执复核

由 check_isolation.run 指定受信任脚本与程序摘要。evidence(key, folder, tests, binary, script) 只加载受信任测试目录的无宿主辅助函数，拒绝基线、截断、错误退出、未完模态、非目标分支和脚本错配。摘要覆盖相对路径及结果、逐步记录、日志、截图和保存工程，复用时交给外层比较，外层同时绑定整个程序和所有夹具版本。摘要不含验收目录位置。旧结果没有独立签名，不能据此鉴别系统输入来源。

1. copy-save 真实 Ctrl+D 后脚本平移副本，覆盖 moved 的 separated，另检查重开只保留原生局部视图。该路径不包括 moved 独有的退出。copy-history 另测双侧不同遮罩、重做、放弃分支、单侧退出。复用 judge 和独立几何、身份及输入顺序。
2. copy-object 与 copy-material 比对吸管模态、对象 UID 或材质哈希、全部落点和恢复后的像素。copy-membership 检查隐藏、显式加入完整对象、移除不复活。copy-flip 与 copy-replace 区分末面反向及更换同构网格，检查第一次重绘与收敛。
3. copy-snap 与 copy-individual 必须运行 all，复算两侧命中、未命中、模态归属、拖动与取消。复用 prediction、compare、verdict。对截图做格式和校验和复核，像素判据基于宿主回读的采样记录，不声称独立渲染。检查原生操作器和驱动实际留下的输入凭据，不用无回执键位补推。
4. 自测只读旧反例和临时内存修改的样本，分别核实基线拒绝、失败分支、身份替换、退出、数据变化和错序。真实窗口结果由独立批次产生。

离线运行 `python -B -I -X utf8 tests/python/axismeld_masked_audit_test.py --fixtures <仓库/tests/python> --drivers <七个候选脚本所在目录> --work <masked-rollout/work> --save <masked-copy/work/save-base01>`。自测使用第 38 轮 red-history、red-snap、red-object、red-material 及 individual-project、individual-nearest 的 38b 记录。完整批次应将候选与公共脚本放在同一受信任目录。除各驱动列出的依赖外，外层还应绑定 axismeld_knife_evidence、axismeld_knife_workspace_audit 和本检查器。copy-save 不自行登记辅助脚本，外层必须同时比较 duplicate_scope、panel_isolate_window、isolate_loop_events、monitor_runner 与 test_environment。
## Windows 串行入口

接入 check_isolation.parse、exclusive 和 run，十一项顺序与审计器一致。默认执行 copy-save 与 copy-history，分别验证持久化边界和撤销分支。完整批次用 --all，局部可用 --group lifecycle、pick、validity、snap、xray 或 --only 加一个或多个完整键名。copy-membership 保持默认场景，不附加 direct 或 same-tick，不接受 --baseline。

在合入完整树后执行 `python -I -B -X utf8 tools/axismeld/check_masked.py --list` 离线核对计划。运行用 `--blender <AxisMeld.exe> --output <新目录> --all`，增量重验再加 `--reuse <可信旧批次目录>`。--fixtures 指向包含七个驱动及公共夹具的可信 tests/python。批处理复用 Windows 隔离互斥锁，首项失败即停。

批次比较程序、随包脚本、Python 版本、公共启动器、当前入口、实际加载的审计实现和公共辅助脚本。七个驱动由各项单独比对，只有该项驱动或对应参数变化时不影响无关场景的复用。旧回执仅在命令一致且重算证据摘要相同时有效，不以文件名或运行时间替代校验。

## 可移植自测
新检出的源码不依赖开发机的截图和旧验收目录。默认离线自测校验场景计划、参数去重、显式成员、隐藏和错误退出。测试脚本支持额外传入 --work 与 --save 读取本机历史失败证据进行负例回放。带有反例的自测和私有图形窗口验收分别记录，不用内存构造的输入证明真实显示。只将默认分阶段的独显加入和移除回执用于 copy-membership 复用。

## 位移副本的透显增量

--all 在原有九项之后增加 copy-object-xray 和 copy-material-xray。--group xray 只执行这两项。--group pick 和默认两项不变。旧实体记录仍按原有十五个落点、两张截图复核，不要求透显字段。驱动或审计器文件发生变化时，仍保留原有的摘要失效规则。

以验收项名称确定是否透显，不能让回执自行选择较弱的验证。透显分支复用普通吸管的对象身份、材质哈希、模态与坐标检查。新增验证按键两次使用同一个 Alt 组合，有实际绘制且会话一致，开关严格位于复制后、前八次吸取后，十一条落点都带有对应的左窗透显状态。按原驱动记录顺序复核 isolated、restored、solid-before、solid-again 四组双区像素与四张 PNG，保持日志与诊断记录逐行一致。实际绘制效果由宿主采样记录和截图证明，离线检查不能替代上机验证。
