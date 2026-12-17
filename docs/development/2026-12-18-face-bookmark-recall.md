# M60 · 面书签按原视窗保存与载入

使用 M42 的重叠面、双等宽正交视窗、非透显 Solid 投影和真实选择快照。只调用夹具函数，要求 M42 的延迟回调只在它作为主脚本时注册，避免两个测试操作同一窗口。独立进程使用隔离配置和私有桌面，禁自动脚本，离线。M42 的框选和像素覆盖、M48 的复制和撤销不在此重复。

1. recall 用 Maya 预设的 Ctrl+1 在左视窗隔离后面 0。再由右视窗点选侧面 2。左视窗 EXEC_DEFAULT 执行 isolation_bookmark，指定 kind='FACE_BOOKMARK'、action='CREATE'，核对真正保存的是 0。RENAME 保留令牌。左侧 Ctrl+1 关闭后再以 isolation_recall 从普通视窗进入，保留选择 2。真实左、右同像素点选依次得到后面 0 和前面 1。退出后无选区回选也须成功。
2. 另用左窗 Ctrl+1 隔离侧面 2，右窗选择前面 1。UPDATE 读取当前视窗，核对新令牌与面 2。退出后验证对象模式、共享 Mesh 别名、错误角色与过期令牌不能误操作。删除后拒绝失效令牌。不通过修改 local_view、隐藏位或选择来模拟回选。视窗回选期间任何选择、活动面、历史、属性、隐藏和网格内容变化均失败。
3. reopen 为独立双进程。首次仅做保存路径，关闭隔离并退出编辑、原始副本存入新的 .blend。另一进程禁止加载保存的 UI，重建相同布局并读取目录，要求原令牌、面和角色保持。真实空选区回选，复核左右命中和输入文件 SHA-256。
4. --baseline 仅用旧版检查两个操作器的 kind 是否缺失，不调用未知参数，不计为正式回选成功。新模式显式启用 AXISMELD_TEST_ISOLATE_COMPONENTS=1。正式回选调用真实操作器，省略 source 表示当前窗口脚本调用。诊断不覆盖菜单与弹窗来源。

每次 --output 使用全新目录。脚本 axismeld_face_bookmark_recall.py，--fixtures 为仓库 tests/python，--helpers 为 M42 tests/python；合并后均可省略。Windows 串行执行。

```powershell
$common = @('--blender',$exe,'--fixtures','D:/source/AxisMeld-phase0/tests/python','--helpers','D:/source/AxisMeld-build/panel-isolate-window-20261218/stage/tests/python')
python -B -X utf8 $test @common --case recall --output "$root/work/recall01"
python -B -X utf8 $test @common --case reopen --output "$root/work/reopen01"
python -B -X utf8 $test @common --baseline --output "$root/work/before01"
```
