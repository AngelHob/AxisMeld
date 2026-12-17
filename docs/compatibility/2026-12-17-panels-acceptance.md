# Panels · Windows x64 面板交互验收

在 Workflow 版本基础上修改编辑器、输入分派和菜单，复用 Blender 的操作器、撤销、时间标记、视图层、曲线和动画系统。没有更改 blenkernel、几何、求值、渲染、工程格式或实际用户配置。此次测试使用独立工程和隔离配置，图形进程串行。人工测试仍沿用原编号和历史记录。

## 操作与证据

| 目录 | 复测内容 | 本地验证 |
|---|---|---|
| T-01、FM-09 | [骨骼切换](../development/2026-12-17-bone-tool-keys.md)和[升级对照](../development/2026-12-17-bone-tool-qa.md) | 旧版 39 项中有 19 项不符，候选 39 项通过。连续按键 32 项。跨区域 16 项中，首次点击在外部误开从 8 次降至 0 次，移回视窗的 8 项对照保持通过。 |
| AC-02 | [姿态通道盒](../development/2026-12-17-pose-channels.md) | 窗口 10 组，绑定通道后台工程 25 组。另查动作槽被约束复用、锁、连接骨骼、驱动和撤销。 |
| MB-13 | [大纲](../development/2026-12-17-outliner-flow.md)及[曲线筛选](../development/2026-12-17-graph-flow.md) | 大纲原生预设、活动项定位和中英文菜单通过。曲线窗口 10 组，含双编辑器、同名属性、手动改词和驱动模式。 |
| MB-21 | [快速选择集](../development/2026-12-17-quick-sets.md) | 窗口 4 组，后台 10 组。覆盖撤销重做、两个主窗口的不同视图层、复制场景首次调用前替换、链接对象、局部视图和重开。 |
| PR-05 | [热盒列表](../development/2026-12-17-hotbox-lists.md) | 窗口 12 项。空列表、第二项执行、对应普通菜单与中英文标签。中文未做全坐标回放。 |
| RET-16 | [时间书签](../development/2026-12-17-time-bookmarks.md) | 前缀版窗口 6 组，另有 5 组独立标记检查。旧属性方案的窗口记录不计入。 |

## 发现并修复

- 直接给预设键项添加隐藏参数会使旧用户差异失配。最终生成的 282 张键表、2858 项绑定与改动前逐项一致。使用旧版保存禁用 W 和 Q 改 F14 的首选项，再用候选启动，检查实际按键及配置哈希。插件插入同名 E 时原先会误开热盒，现按预设身份判定，插件和 Industry Compatible 走原生路径。
- 外层操作器返回子菜单的模态状态会在退出报告 418 个未释放块。现由子操作器独占处理器，工具测试同时查退出日志。热盒重复开环、历史、工具交接、工具链和多切割返回五组真实窗口回放均正常退出。
- Blender 的标记跨场景复制会让自定义属性共享。旧原型中副本改为 31 后原件也从 17 变为 31。现用原生标记名 `[AM+12f] 落地` 表示 12 帧，删前缀恢复普通标记。保存文件的标记属性指针核验为空，跨场景改副本不改原件。已验证清空、删除、转换为动作标记、复制动作和内存检查退出。这不修复其他插件在自定义标记属性上的原生问题。

## 工程副本

Tide07 后台验收先复制工程，写入三成员快速选择集和 43 至 102 帧的书签，另存重开。525 个对象、9 个动作槽、39 条曲线、283 个关键帧、三个原有标记、链接和纹理检查一致，另对照十帧求值。七根链接骨骼拒绝重置、锁定、打帧与粘贴。原工程 193 个文件的 SHA-256 前后一致。后台显式准备布局标记与选区，窗口操作另以表中脚本验证。

## 基础复跑

在仓库根目录设置 `$exe` 为当前程序，`$previous` 为 [Workflow](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.17-workflow-preview) 程序，`$root` 指向新建的独立输出根目录。不要共用已有输出路径。

```powershell
python -B tools/axismeld/quickcheck.py
python -B tools/utils/axismeld_input_audit.py --check
python -B tests/python/axismeld_bone_upgrade.py --previous $previous --blender $exe --output "$root/upgrade" --cross-editor
foreach ($test in 'bone_tools','queued_tools','pose_channels','graph_flow','outliner_flow','quick_sets','hotbox_lists','time_bookmarks','marker_ownership','playback_events','time_slider_events') {
    python -B "tests/python/axismeld_$test.py" --blender $exe --output "$root/$test"
    if ($LASTEXITCODE) { throw $test }
}
python -B tests/python/axismeld_quick_sets.py --blender $exe --output "$root/sets-bg" --background
python -B tests/python/axismeld_sidebar_focus.py --blender $exe --output "$root/sidebar" --modes
foreach ($test in 'history-hotbox','hotbox-repost','tool-handoff','tool-chain','knife-return') {
    python -B tests/python/axismeld_hotbox_ui_runner.py --blender $exe --suite $test --artifacts "$root/$test"
    if ($LASTEXITCODE) { throw $test }
}
```

普通 Python 26 组检查通过。测试目录 572 个唯一 ID，保留原有历史标记。窗口回放用事件模拟，不等于实际数位板、双屏手动操作或全部第三方插件已通过。跨区域测试按热盒快照和退出状态检查，未逐个核对所有外部控件。曲线按本地化文本匹配，姿态批处理遇到无法安全写入的通道会跳过。更多限制见[当前问题](../CURRENT_ISSUES.md)。请在工程副本验收。

## 出包与补充回归

[Panels 试用版](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.17-panels-preview)对应[功能提交 87749191424](https://github.com/AngelHob/AxisMeld/commit/87749191424a31c61e7804a2e98546c947ab9c06)。本节及补充脚本随开发分支提供。未替换已发布的安装器或运行时代码。

- Windows x64 包含 6,562 个文件。解压后身份、工厂启动及 9 组窗口检查通过。旧版公开 ZIP、原位升级、重复升级、卸载、注册表清理、损坏包和占用拒绝均用临时目录和隔离卸载键验证。升级再卸载后四份模拟用户文件哈希不变。构建时遇到一次重命名拒绝，改进[输出重试和目标保护](../development/2026-12-17-windows-upgrade.md)后重建的 EXE 哈希相同。不要直接使用跑过测试、已有字节码缓存的目录制作发行包。
- [骨骼连续交接](../development/2026-12-17-pose-endurance.md)首版脚本在一个进程中运行 343.348 秒，120 轮，240 次交接、480 次撤销与 240 次重做。私有提交量首尾 834.18 和 844.14 MiB，前后段中位数 843.88 和 844.00 MiB。未见退出时未释放内存报告。首版每键只用一个方向，随后用加强版脚本单独跑八轮，每种模式下四个键的正反方向及完整位移向量均通过。固定观察等待不代表切换延迟。
- 便携包副本在独立窗口进行建模回放。181.719 秒，145 轮，507 次交接、1,014 次撤销、507 次重做、145 次取消和 29 次按键交叠。三个保存副本均在独立后台进程重开。两类测试单独计时，不等于整班长测。
- [Tide07 工程验收](../development/2026-12-17-tide-panels.md)的十个取样帧均有 171 个实例，原始数量和名称唯一性分别检查。工程重开与原工程的 193 个源文件校验通过。另跑检查、实窗和重开三阶段共七项工作流。
- [Rigify 和 Pose Library](../development/2026-12-17-panels-addons.md)同场景生成和独立进程重开分别通过 5 组与 4 组。完整人形 706 根骨骼、114 个驱动。左手控制器按轴写入后左手变形，右手与脊柱未移动。姿态资产 48 条曲线逐条比较。自动执行关闭，未运行工程内嵌脚本。此结果不代表所有第三方插件已兼容。

```powershell
python -B tests/python/axismeld_pose_endurance.py --blender $exe --output "$root/pose-both" --rounds 8
python -B tests/python/axismeld_tool_endurance.py --blender $exe --output "$root/model" --seconds 180 --min-rounds 60
python -B tests/python/axismeld_panels_addons.py --blender $exe --output "$root/addons"
python -B tests/python/axismeld_tide_panels.py --blender $exe --project $project --output "$root/tide"
```

最后一条需要 Tide07 工程根目录作为 `$project`。工程不在安装包内。补充安装器测试后共 27 组普通 Python 检查通过。测试页复用七条现有记录，线上六个资源与 gh-pages 内容一致。
