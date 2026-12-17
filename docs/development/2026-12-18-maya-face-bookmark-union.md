# M72 · 具有交集的面书签如何切换

在 M69 的 --case selection 结束后追加同一进程、同一平面上的观察。原有选择试验及字段保留。前段没有书签，完成后写入进度再创建测试用的 objectSet，不保存工程，不改变面板安全保护。启动器继续接收其他旧参数，无新增宿主或单独启动要求。

1. 原生 sets 创建 bookmarkModelView 角色的 SetA（面 6、7）和 SetB（面 7、8）。校验真实名称、角色、UUID 及面成员。只用 SetA、SetB 作为已有入口的固定测试项。创建步骤不作为面板建书签的证据。
2. 选中单独面 0，经主视窗实际 Show → Isolate Select → View Selected 启用。通过同一菜单的 Bookmarks 子菜单逐次点击 SetA、SetB、SetA、SetB。每步都重新打开可见菜单，采集两面板的 isCheckable、isChecked 与 isEnabled。禁止探查动态回调、修改 action 状态或直接重写面板成员。
3. faceUnion.steps 顺序记录五次操作。state 内保留两面板 on、node、members、filtered 以及全局 selection 和模式，checks 以面板名和书签名区分。拓扑成员、过滤结果及复选标记各自独立，禁止以某个勾选猜测活动面；无预置并集、替换、异或或退出规则。
4. M69 完成后及每次切换、每个面板观察后写 progress.json。保留 M69 的 cases，即使后段失败也能确认前段观察。events.jsonl 保留触发信号、菜单和中间状态；result.json 的 selection、faceUnion.status 和 failure 与 launcher.json 分别检查。测试后不另做清理或关闭独显，沿用原私有桌面和退出保护，出现安全提示不自动确认。

在本阶段 stage 下只需启动一次。原仓 tests/python 提供监控器和 M37 依赖。新目录不得预先存在。

~~~powershell
python -B -I -X utf8 tests/python/axismeld_maya_isolate_panel.py --case selection --maya $maya --fixtures D:/source/AxisMeld-phase0/tests/python --output $newDir
~~~
