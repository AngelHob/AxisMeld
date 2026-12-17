# Maya 两面板隔离观察与复跑

接续 2026-12-15-isolate-bookmarks.md 与 2026-12-17-isolate-panel.md。目标是记录重复点击、切换、停用和重开的真实效果，不预设某一步是替换、叠加还是恢复。复跑需要 Windows、已可离线启动的 Maya 2026.2 英文界面、同仓库的 axismeld_monitor_runner.py 及其依赖。

在仓库根目录执行。controls 用于视窗操作观察，persist 用于从实际菜单创建、保存和重开，两个案例分别运行，互不依赖。

~~~powershell
$out = Join-Path $env:TEMP ("AxisMeld-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $out | Out-Null
$maya = "C:/Program Files/Autodesk/Maya2026/bin/maya.exe"
python -B tests/python/axismeld_maya_isolate_panel.py --maya $maya --case controls --output "$out/controls"
python -B tests/python/axismeld_maya_isolate_panel.py --maya $maya --case persist --output "$out/persist"
~~~

每次换未使用的输出目录。通过 run_private 在新桌面启动新进程，使用独立配置、临时目录和工程，屏蔽用户启动脚本与插件自动加载。校验实际线程桌面、版本、空场景和配置根后才允许布置场景。无远程连接，遇到登录、许可或未知模态对话框不交互。禁止在既有窗口粘贴运行内部入口。

1. 在四视图新场景创建 A、B、C 三个对象，用原生 bookmarkModelView 集准备两个非空书签。仅在可见菜单栏与弹出菜单用 Qt 发送输入，记录可见行的可用、可勾选、勾选状态及点击信号。禁止直接查询动态菜单控件、触发建菜单回调或执行提取的命令。
2. 两面板分别用 View Selected 隔离不同对象。主面板点击 SetA、SetB、SetB、SetA，每一步重开目录观察勾选并读取两个面板的过滤列表。关闭后点击 SetB，重选 C 再开启。关闭时的过滤列表仅是缓存。另一面板作为观察对照，不能用全局选择推断两个面板的结果。
3. 记录切换前后自动加载菜单状态。手动关闭自动加载选择，关闭和开启自动加载新物体各创建与复制一次，再开启自动加载选择，选 A、B、清空并关闭。对象操作用 Maya 命令生成真实场景事件，不声称覆盖所有交互工具。此阶段单列失败，未完成不能据以确定行为。没有测试手动 Load/Add/Remove、渲染结果、组件级绘制或重启跨文件恢复。

events.jsonl 逐事件即时写出。menu 记录可见行，signal 记录实际触发，state 分面板记录开关与原始成员。result.json 的 main 表示操作链路与信号齐全，auto 表示自动加载路径的完成情况，具体行为以状态和勾选为准。failure.json 保存窗口异常，launcher.json 记录进程状态或超时。即使中途崩溃也保留输出目录及最后一步。只有完整观察、正常退出且未占前台才返回零。

## panel01 失败及复测条件

第一次运行在主面板展开后发现预先选定的第二视图不再可见。初次布局检查与主菜单采样相隔约 9 秒，不能据此断言某一固定时刻发生布局变化。该次未完成双面板对照，退出也超时，保留原证据。

复测等 Maya 低优先级空闲任务与启动布局稳定后才切四视图。在场景布置后复核，按 getPanel 可见列表、M3dView 的 Qt 可见性和两个独立菜单栏的全局位置选当前两个面板，记录 layout 和 paired。每次展开前核对面板仍在，选定后不替换。退出时记录当前窗口类型与菜单，关闭本次残留的可见菜单并请求 Maya 空闲退出。未知模态框只记录类型，不确认也不点按钮。若正常退出请求未完成，记录后续状态并保留外部超时，不能以强制终止充当通过。

## controls 与 persist 实测

- 第二次双视图观察中，A、B 可同时勾选，取消 B 后 A 保留。第一次从 A 切换到 B 出现过空组，不能仅凭 Qt 触发信号判定显示已变化。启用自动加载选定对象后依次切换到 A、B 和空，另一个视窗不变。自动加载新对象默认开，单独关闭的面板未加入新建对象。
- 在 persist 中实际点选 Bookmark Current Objects，生成含 SampleC 的 Bookmark。依次新建空场景后，重新打开 .ma 和 .mb，三个组、标签、成员和原节点 UUID 相符。动作前后的独立显示开关分别核对，打开文件时未激活。
- 两次完成观察后退出都出现 Secure UserSetup Checksum verification 对话框。未点击确认，未关闭校验，私有进程退出超时。只能记为菜单行为已观察，进程验收仍待核验。生成文件须对照摘要，再单独执行后台往返。
