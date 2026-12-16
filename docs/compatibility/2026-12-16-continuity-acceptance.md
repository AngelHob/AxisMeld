# 视口显示、停靠与工具架 · 2026-12-16

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-continuity-preview) · [对应源码](https://github.com/AngelHob/AxisMeld/commit/38778c0c8f4b0e2def5dca52dc0c58005c7edc2d) · [使用说明](../development/2026-12-15-windows-pilot.md) · [上版验收](2026-12-16-viewport-acceptance.md)

## 直接试用

完整解压到新的可写目录，运行 `AxisMeld.exe`。默认进入 Maya 风格工作区。原生界面保留在左上角菜单 → 偏好设置 → 界面 → 显示 → Blender 兼容界面。请先用工程副本确认个人插件与数据兼容性。

| 对照 | 复现与结果 |
| --- | --- |
| RET-06 [工具架](../development/2026-12-16-shelf-continuity.md) | Maya 2026.2 的图形界面从第 2 页开始，插入、左移、右移、删除依次停在第 3、2、3、2 页。旧版删除后强制跳回多边形建模。新版按相邻顺序显示，原来的末尾追加入口仍在。1024 × 768 编辑器中第 6 项实际点击、移除及恢复通过，另测 160 项末项。两种窗口各验证 6 个进程，包括隐藏选项卡、独立进程重读、损坏配置恢复和外部改序冲突 |
| RET-07 [停靠](../development/2026-12-16-dock-continuity.md) | 旧包 6 个案例全部复现问题。新版 1920 × 1017、1280 × 820、1024 × 768 各通过 6 项。收拢大纲后主视图保持 770 像素高，关闭时间轴再展开，左右两组和主视图恢复 307 / 963 / 640 像素。窗口从 980 × 670、150% 切到 1920 × 1017、100% 后，收拢条原本露出的 44 像素工具栏消失。同一位置点击保留框选。页签历史、布局锁、工作区副本、原先仅剩一个无法展开的区域均已验证 |
| RET-08 [视口与热盒](../development/2026-12-16-view-continuity.md) | 旧版热盒移除最后一项会退出隔离并取消选择。新版保留空隔离及选择。按住空格回放“无、多边形、全部、查看、移除、添加、加载”七条实际菜单路径，均只执行一次。原生“从局部视图中移除”仍保留原先行为。两个视图独立检查 16 项物体类型、可选性、栅格、操纵器、选择亮显、相机和大纲选中对象。Maya 2026.2 的“全部／无”依据本机批处理和安装脚本核对，不含个人命名预设 |

## 入口与兼容性

从两版程序加载命令、菜单和工具架目录，逐项比较稳定键。检查了所有旧命令和可添加项，另外核对菜单行到实际动作的对应关系。表中“缺失”只指已比较的键。未声称所有第三方插件和项目都已通过。

| 类别 | 上一版 | 本版 | 缺失 |
| --- | ---: | ---: | ---: |
| 命令 | 644 | 655 | 0 |
| 菜单动作 | 25 | 25 | 0 |
| 视图与编辑器 | 24 | 24 | 0 |
| 直接工具与创建入口 | 46 | 46 | 0 |
| 工具架允许键，含分隔符 | 696 | 707 | 0 |
| 热盒可分发命令 | 635 | 646 | 0 |
| 菜单行 ID | 3086 | 3098 | 0 |
| 菜单入口与实际动作组合 | 703 | 714 | 0 |
| 命令注册表内的默认按键及修饰键组合 | 67 | 67 | 0 |

在两份隔离配置中分别启动上一版和候选程序，逐项比较旧命令、键位、菜单动作、可添加按钮和编辑器分组。在报告中记录缺少与增加的键。发现缺失会返回非零状态，名称相同而动作改变也算差异。此项不替代实际点击及窗口回放。见[入口对照脚本](../../tools/axismeld/check_interface_inventory.py)。

## 复现

在开发分支运行下列脚本。使用包含本页的最新测试版本。程序对应上方功能提交。后续测试修正把宽度记录位置移到当前窗口实际收拢前，用相邻边界计算尺寸，避免跨比例时把原生边框差异记为丢失宽度。另修复测试观察器未传递文件松键参数的问题。

```powershell
$exe = (Resolve-Path '.\AxisMeld-Preview\AxisMeld.exe').Path
$root = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid())
python -B tools/axismeld/quickcheck.py
python -B tools/axismeld/check_interface_inventory.py --previous .\Previous\AxisMeld.exe --blender $exe --output "$root/inventory"
python -B tests/python/axismeld_interface_startup.py --blender $exe --output "$root/startup" --click
python -B tests/python/axismeld_dock_continuity_events.py --blender $exe --output "$root/dock"
foreach ($size in '1920x1000','1024x768') {
    $env:AXISMELD_TEST_WINDOW_SIZE = $size
    foreach ($suite in 'viewport_show','viewport_transform','viewport_strip','shelf') {
        python -B "tests/python/axismeld_${suite}_events.py" --blender $exe --output "$root/$suite-$size"
    }
}
$env:AXISMELD_TEST_VIEWPORT_SHOW = '1'
New-Item -ItemType Directory -Path "$root/hotbox"
python -B tests/python/axismeld_hotbox_ui_runner.py --suite menus --blender $exe --artifacts "$root/hotbox"
Remove-Item Env:AXISMELD_TEST_VIEWPORT_SHOW
```

## 工程、插件与 OBJ

按[项目复验流程](2026-12-15-project-roundtrip.md)在隔离用户目录、离线和禁自动运行条件下，使用本版独立安装执行 16 个进程。15 份上游源文件的散列前后不变，5 份上游工程和 1,048,576 面压力样例的保存重开摘要与前轮一致。检查了 12 份动画求值和 3 个链接库的整套迁移。老代理和重名库等首次载入的 12 行警告与前轮一致，重开无缺失。比较的是选取的场景字段，压缩文件字节有差异。

- F2 1.8.5 通过模拟 F 操作从 4 点、3 边、0 面生成 4 点、4 边、1 面。停用 Node Wrangler 4.1.0 后 81 个键位全部注销。Maya Workflow Kit 0.22.0 的版本上限仍不包含 5.4，只检查清单。
- OBJ / MTL 检查 18 个面角，坐标和法线分量最大误差分别约为 9.54 × 10⁻⁷ 和 6.26 × 10⁻⁷，UV 与 RGB 误差为 0。回读时 PrismUV 改名为 UVMap，显式锐边从 0 条变为 9 条。旧代理工程仍须整套迁移。本轮没有更改交换器。
- 本次 16 进程结果摘要 SHA-256 为 `bdb6d8e2e32bb6e953b7671a6656c8c21615dd8d5c53bd1fd723bff52b69d731`。未使用客户文件，未验证脚本驱动或最终渲染。

## Maya 原生接收端

现有 [Maya 交换回归](../../tests/python/axismeld_maya_exchange_blender.py)用本版程序验证整层动画 .ma 和选中静态 .mb、再次导入、24 fps 重定时及 5 种拒绝路径。随后用 Maya 2026.2 后台与 fbxmaya 2020.3.9 打开同一批文件的逐字节副本。.ma 保留 3 个变换、2 个网格、父子关系、UVMap 和 BlueTest 材质，动画首末世界 X 为 300 与 500 厘米。.mb 只有选中的静态网格，边长 300 厘米。只检查这组样件。

对每种格式检查 8 组路径。普通英文、中文、空格、括号以及仅文件名含英文分号时可从 Maya 直接打开。含英文分号的父文件夹在本机 Maya 后台直接打开时报告找不到文件。AxisMeld 借助中转路径可读回原文件。建议交接目录避开英文分号。未改动用户路径和原文件。

## 版本与证据

- Windows Release 增量构建记录包括屏幕布局的三个编译单元和热盒模型。两次独立安装核对实际脚本和二进制。4 组原生 CTest、45 组 488 项独立 Python 用例和 28 组原生窗口回放通过。另以独立进程验证原生顶栏 6 项和打包审计 20 项，以及菜单、原生样式和映射回放。GUI 回放使用模拟输入。
- 1920 × 1000 及 1024 × 768 回归原生变换名称、间距、弹窗、点边面组合选择、浮窗返回、原生标题栏扩展和工具架编辑。解压副本复测常规启动、兼容界面、重启、迁移和打开旧文件。
- 本地解压副本和匿名下载副本各运行 9 组 GUI 测试，核对程序身份与工厂启动。独立回读的 ZIP 与本机包 SHA-256 一致。测试网页的 6 份公开文件与发布提交逐字节相同，旧用户的测试状态、备注与既有版本字段保持可用。
- [公开清单](https://angelhob.github.io/AxisMeld/)保留旧 552 项的内容及顺序，新增 3 项。共 555 项，当前 538、历史 17，历史人工记录 47 条，仍有 493 项当前内容待人工确认。自动测试不改用户状态。

| 项目 | 校验结果 |
| --- | --- |
| 功能提交 | `38778c0c8f4b0e2def5dca52dc0c58005c7edc2d` |
| Windows ZIP | `AxisMeld-2026.12.16-continuity-preview-windows-x64.zip`，280,218,194 字节 |
| ZIP SHA-256 | `aeb2403b37194ddd13fc53109e622ea18c992c7dfd7144160ea10cb6cfd41f97` |
| 程序 SHA-256 | `d101ac0fc76ebeb4c540de61efb982bcc5b6fae912a66bce38c661ea1f1ae1af` |
| 构建清单 SHA-256 | `b1410eec196a9d54471f91364e449bc4bc539b697e457b92b9ceb9eadab857c1` |
| 内容清点 | 6538 个文件、176 项选定资源、29 份许可文件 |

共享边界无法独立移动时仍可能带动相邻编辑器。编辑模式按对象隔离。自定义显示预设、自动加载选择、隔离书签和组件级隔离未接入。实体多屏热插拔、手写笔、生产插件、实际工程及另一台电脑的独立构建仍需实测。
