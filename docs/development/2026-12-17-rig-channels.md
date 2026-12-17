# 对象通道盒与绑定工程

沿用[通道盒行选择与批量编辑](2026-12-17-channel-actions.md)，保留 Blender 原生动画、撤销与属性编辑。只处理对象模式菜单的显式设帧及自动设帧的粘贴、重置。姿态模式仍用原生骨骼入口。自定义关键帧集启用并参与自动设帧时，在写值前拒绝无法映射的编辑。显式设帧只处理选中分量。

## 已复现的问题和处理

- Blender 的 default_channel_group_for_path() 为新建对象变换曲线选择 Object Transforms 组。组锁定时，如果某轴还没有曲线，旧逻辑会先改值，随后设帧失败，留下空曲线。设帧前核对目标组，同时保留其他组和未分组的可写曲线。按 Blender 内部组名匹配，不翻译用户数据。
- 采样曲线不接受普通关键帧。原先自动设帧会改值再失败。现在设帧前跳过，原样保留采样。上述两类通道按数量反馈。可能整组设帧的 NLA 四元数中，只要一个分量受阻就保护整组。
- 同一对象的活动动作与 NLA 条带复用同一动作槽时，槽的 users() 只返回一个对象。旧逻辑允许对底层条带写入。现在检查该对象的条带和嵌套条带，按动作和槽位共同判断。微调模式允许正在编辑的那一次引用。额外共用的引用仍需保护。另一槽位可独立设帧。静音或暂时关闭 NLA 不解除引用关系。
- 新增检查只用于设帧。普通数值粘贴、重置仍遵守原有通道锁、驱动与可编辑性检查。锁定和解锁仍只修改锁标记。原生“仅已有曲线”拒绝新曲线时保留已改的值，报告未插键，延续已有撤销规则。

## 微调模式的暂存动作

进入微调时，Blender 将主动作和槽位暂存到 action_tweak_storage 与 action_slot_handle_tweak_storage。退出时重新挂回。判断共用前同时比较暂存动作和槽位，二者均相同时禁止对条带设帧或自动设帧写值。同动作不同槽、不同动作相同槽号仍允许正常微调。微调中的四元数继续保守要求四个分量都选中且可编辑。

## 复测

使用包含上述脚本的 AxisMeld，在仓库根目录的独立 PowerShell 会话中运行。$exe 指向程序，$root 为不存在的本地输出目录。

~~~powershell
New-Item -ItemType Directory -Path $root -ErrorAction Stop
$env:BLENDER_USER_CONFIG = "$root/config"
$env:BLENDER_USER_SCRIPTS = "$root/scripts"
$env:BLENDER_USER_DATAFILES = "$root/datafiles"
$env:BLENDER_USER_EXTENSIONS = "$root/extensions"
python -I -B -X utf8 tests/python/axismeld_channel_actions_test.py
& $exe --background --factory-startup --disable-autoexec --python-exit-code 1 --python tests/python/axismeld_rig_channel_roundtrip.py -- "$root/roundtrip"
~~~

脚本新建双骨骼蒙皮、控制物体、驱动、曲线组、采样、自动关键帧集及 NLA 动作。先检查非目标数据，保存后重新按名读取，比较曲线、驱动、骨骼层次、三帧实际姿态和蒙皮顶点，并核验工程哈希。仅已有曲线用例故意触发一次原生设帧警告。以 RIG_CHANNEL_ROUNDTRIP_PASS 和 result.json 为准。

开发隔离验证通过 18 项 Python 单测、25 个真实后台场景和保存重开。已在后台复现单条微调误写同槽暂存主动作，修复后同槽拒写、异槽可写、独立动作可写，退出微调后主动作曲线保持原样。开发验证进程从独立目录载入候选通道模块，未改安装目录。嵌套条带与同一槽位多条微调引用仅有单测。窗口点击、中文反馈显示及撤销重做仍按[通道盒窗口测试](2026-12-17-channel-actions.md)独立验收。未使用个人绑定工程。
