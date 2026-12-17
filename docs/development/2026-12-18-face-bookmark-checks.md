# M48 · AMFB1 与 AMCS1 同名双目录验收

核对本地面书签与快速选择集的存储、网格编辑复制、物体复制继承和撤销。不验收 Maya 交换或视窗隔离。使用安装有对应原生代码和 Python 模块的完整程序。缺少 bpy.app.axismeld_face_bookmarks 或 face_bookmarks.available() 必须失败。

同一网格有三块分离的四边形。快速集收第一面，面书签收第二面，名称相同，第三面作为无关对照。检查两个独立目录的前缀、记录、可见行、互换令牌拒绝、显式成员与物理追踪层互斥。每次按艺术家面 ID、顶点 ID、坐标、有向面环和 UV 复核同位置副本，核对活动角属性、选择、历史及网格使用者。从场景重新取得当前物体和 BMesh，不跨撤销保留引用。

- data 默认后台。用原生网格操作复制第一和第二面，保留原件，分别只追加对应的新成员。退出编辑保存，独立后台进程禁脚本重开，核对目录、真实层和成员。删除书签保留快速集及其层，再删快速集验证清理。重开前后文件摘要一致。
- window 私有桌面 Maya 按键。从基线用实际 Ctrl+D 复制快速组所在面，再复制无关面。删除快速组后只有 AMFB1，真实 Ctrl+D 复制其成员。每个动作以 Ctrl+Z、Shift+Z 验证撤销和重做，比较目录字节、层、几何、选择与活动属性。删除面书签沿用临时 UNDO 测试操作器调用模块 edit，不冒充菜单验收。选择准备仅在动作前入栈，不在操作和撤销间插入步骤。
- --shared 在建立集合前新建空目录的关联使用者，不人为填充来源或 copy 字段。主物体作为编辑代表，别名无目录，检查两个对象始终共享同一 Mesh、空目录不被补写。
- copies 依据 Maya 2026.2 实测，独立复制和关联复制均继承面书签。在已有双目录的物体上仅为测试填入合法 origin，分别用原生复制生成副本。验证复用原令牌、逐副本 copy 不同、保留同一组的 origin、原件保持，分别进入每个物体的编辑模式核对物理成员、用户属性与网格共享关系。独立于 --shared 预存别名对照。

每条命令使用新的包外输出目录。仅在已有全套夹具的 Windows 环境串行运行，使用 isolated_environment 和 run_private。优先 data 与 window --shared，按需以单用户窗口或关联后台区分故障。

```powershell
python -B -X utf8 $test --blender $exe --fixtures "$repo/tests/python" --output "$out/data01"
python -B -X utf8 $test --blender $exe --fixtures "$repo/tests/python" --output "$out/copies01" --case copies
python -B -X utf8 $test --blender $exe --fixtures "$repo/tests/python" --output "$out/window01" --case window --shared
```

$test 为 tests/python/axismeld_face_bookmark_directories.py。每阶段输出 events.log、states.jsonl，总回执 result.json。窗口结果需进程正常退出、无抢占前台、完整通过标记及历史状态匹配。
