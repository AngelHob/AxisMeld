# M56 · Windows 分发目标与原生套件的串行构建

接续 2026-12-15-reproducible-windows.md。当前 Windows Release 默认走 Visual Studio 全部目标，拆分的无关测试可同时链接。主线程报告现场四个无关链接合计约 30 GB。Selection 的 dist01/targeted01/build-receipt.json 记录了一次中断后的定向恢复成功，包含 launcher、locales、四套原生测试程序和 blender，CTest 记录四项通过。该记录来自已有构建树，不能证明新目录首次构建、未来新增原生套件或内存上限。

## 选择和边界

1. build 增加 --delivery-targets，默认不用时保持原 ALL_BUILD 命令与 --jobs。启用后只向 CMake 提交指定的分发目标及其依赖，采用已观察到的顺序。明确要求 --parallel 1，优先于 --jobs；保留 /p:CL_MPCount=2。此设置限制项目并行，不能保证单个链接器的内存占用。没有自动降级或重试，不恢复旧工作目录。
2. 保留原配置预设、LFS 与依赖校验、源码固定、Release、独立测试安装、隔离 CTest、全新候选安装、EXE 比对和脚本核对。定向模式额外检查主程序与 launcher、构建后缓存散列和候选安装清单。独立 package、verify 及九项窗口验收不跳过。
3. 测试列表来自唯一的 NATIVE_TESTS。每项 name 对应 name_test 构建目标和精确匹配的 CTest 名称，保留 --no-tests=error 及逐项 Passed 证据。不开放任意 CMake 目标或删减测试的入口。实际有 editor_isolate_axismeld_isolate 后才纳入同一列表。
4. preflight.json、暂停摘要和完成回执保存 buildPlan，含模式、请求与实际并行度、目标、套件和计划的两条 argv。步骤仍单独记录实际命令、日志和退出状态。打包时核对有计划的新回执与实际步骤，老版本没有计划的回执仍按原流程核验。计划不能替代执行结果。

## 2026-12-20 · 首次构建缺少的独立 DLL

首个无缓存构建已生成主程序和六个原生套件，第一次测试安装在找不到 `bf_intern_draco_bridge.dll` 时中断。核对 CMake 的 Windows 安装清单发现，glTF 的 Draco、meshoptimizer 两个桥接库和资源管理器缩略图组件都由安装脚本单独引用。它们不随 `blender` 目标生成，旧缓存可能掩盖缺项。

Windows 发行配置固定启用这三项。定向构建把 `bf_intern_draco_bridge`、`bf_intern_meshopt_bridge`、`BlendThumb` 列在启动器和翻译之后，保持六个原生套件和主程序顺序。测试安装前检查三个新产物，在干净候选里按各自安装路径与生成文件逐一比对散列。全量模式保持 ALL_BUILD。恢复时只复用匹配的编译目录并保留首次失败记录，重新生成独立构建回执。

三项 DLL 在下一次测试安装均成功写入。安装继续至 Cycles 后，首个未生成的 OSL 节点着色器阻止安装。按 CMake 的全部 `file(INSTALL)` 输入核对，余下缺少 105 个指定的 `.oso` 文件，都由独立的 `cycles_osl_shaders` 目标生成。定向构建包含该目标，Windows 配置明确保留 Cycles 与 OSL。实际发布以安装规则要求的着色器为准，避免按源码目录的所有 `.osl` 粗略计数。首版解压后逐个比对所需文件和编译产物。

## 验收

独立纯 Python 用例仅检查参数、串行顺序、默认兼容、未来套件、测试结果缺失和回执不一致。允许直接对照既有成功回执和日志，禁止启动构建或宿主。真实定向构建须在合入后从新的源码外目录开始，不重用中断目录。建议命令如下。

~~~powershell
python -B -X utf8 tools/axismeld/windows_delivery.py build --source $commit --work $newDir --delivery-targets
~~~

### 独立核验结果

从候选目录运行 `python -B -I -X utf8 tests/python/axismeld_delivery_targets_test.py --repo D:/source/AxisMeld-phase0`，5 项纯测通过。合入后可略去 --repo。另以 Selection 已有 targeted01 收据中的工具和构建目录为输入，新规划的 build 和 ctest 参数逐项与实际命令一致，原 ctest.log 的四项通过记录均被识别。未运行新构建或宿主，无新内存数据。

## 增量构建

`--reuse-build` 只接受同一份源码、同一个 CMake、生成器、平台、编译开关和安装前缀对应的已有构建目录，显式搭配 `--delivery-targets`。复用范围限于 CMake 工作目录。新工作目录须另建，重跑依赖内容核对、配置、目标构建、原生验收、全新安装、脚本和安装清单比对。回执记录配置前缓存的 SHA-256 与实际运行的命令。旧的发布候选、验收结果与构建断点不能用作本次通过证据。
