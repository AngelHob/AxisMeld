# M93 · 无实验环境变量的默认独显和原生布局回退

复用 axismeld_interface_startup.py 的真实界面切换和 M42 的三面、控制物体、属性及选择历史。全新隔离目录、私有桌面、离线禁自动执行。启动器只在子进程环境移除 AXISMELD_TEST_ISOLATE_COMPONENTS，宿主再次核对不存在。不设置工作区标签、不指定键位预设、不写配置或启动文件。

1. 默认 --case switch 正常启动，记录工作区名、会话编号、Maya 标签、视窗判定、界面首选项和活动键位，要求 Maya 与 AxisMeld_Maya_2026。单一编辑网格保留后面 0 选中，普通 Solid、不透显、无阴影。真实 Ctrl+1 后只显示 Panel，原生面列表为 [0]，再按退出显示 Panel 与 Control。
2. 离开编辑模式，在真实首选项区域调用 interface_mode(native=True) 并关闭首选项窗口。等布局稳定后重新取窗口区域，确认 Blender 键位、未标记的工作区和原生界面。重进原网格编辑，仍选面 0。分别用 localview() 默认选项和 frame_selected=False、allow_empty=True 验证仅完整物体局部视图，后者检验布局保护。原生 Ctrl+1 有其他用途，Blender 下不发。每次再次调用退回普通视图。
3. --case factory 可独立使用 --factory-startup 测上游启动路径，不切首选项。原生未标记工作区和 Blender 键位是判据，不要求界面偏好已设为原生。
4. 进入前、局部视图中和退出后核对原生范围、实际物体可见性、网格选择与历史、几何和用户属性、元素及物体隐藏位。跨模式不要求临时历史一致，另核对持久内容。保存截图和 states.jsonl，未测遮挡像素及拾取。默认路径若只有完整物体局部视图，记录缺失面过滤并继续回退对照。

```powershell
$t = 'D:/source/AxisMeld-phase0/tests/python'
$b = 'D:/source/AxisMeld-build/isolate-defaults-20261218'
$s = "$b/stage/tests/python/axismeld_isolate_defaults.py"
python -B -I -X utf8 $s --blender $exe --output "$b/switch01" --fixtures $t --helpers $t
python -B -I -X utf8 $s --blender $exe --output "$b/factory01" --fixtures $t --helpers $t --case factory
```

## 启用范围

未设置测试变量的第一轮，默认工作区 Maya、键位 AxisMeld_Maya_2026、视图实心且没有透视选取。Ctrl+1 进入局部视图但未返回面；首选项切换后的两个原生局部视图均为预期。将工作区、窗口与已有独显策略的判断放在原生侧，菜单通过只读 RNA 查询同一个判断。普通 Ctrl+1 只在已有的 AxisMeld 面板与受支持的编辑网格使用面范围。原生布局、工厂 Blender 键位、非受支持的网格及原生 Local View 参数保持整物体行为。保留隔离测试目录的显式 0/1 对照，正常运行无需环境变量。若后续工具实测仍有破坏数据风险，先不将该候选作为生产包发布。

## 默认路径和显式对照

首选项切换的 10 个状态与工厂启动的 5 个状态通过。随后用工厂键位做强制开启对照时出现独立问题。Windows 的 BLI_getenv 对多次读取复用同一块临时缓冲区，第二次取测试目录会覆盖先前的选项。先存布尔值再读目录。环切验收使用真实 Maya 键位及标记工作区，清空环境变量，另外用工厂布局和明确 0/1 验证实验对照。
