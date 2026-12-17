# M68 · 双视窗点、边独显与实际拾取

M42 已覆盖面域开关、重叠深度和面框选，M60、M66 已覆盖书签与生命周期。本次只补 Maya 2026.2 菜单所得点、边范围及其真实拾取，不创建书签，不更改键表。复用 axismeld_panel_isolate_window 的私有桌面环境、等宽视窗、Solid 非透显、投影和 BMesh 状态快照。

## 对照与手势

- 复建正面 10×6 的 5×3 网格，24 点、38 边和 15 个四边面，另有独立 Control。按行从零编号，使用端点而非生成的 Blender 边序号。Maya 点 14 须显示面 6、7、11、12，边 15 对应端点 8、9，须显示面 1、2、3、6、7、8。以这些面显式求点边闭包，不能由待测掩码生成期望。
- 真实左键选种子，经左窗 Ctrl+1 进入。开关不改变域、选择、活动面、历史、隐藏、属性、对象或几何。左侧读精确面序号，右侧仍是普通视窗。逐面采样截图中心，避开网格线和点。全选只作观测，仍须保留当前显示与网格。
- 点击范围内边界点 13 或边 10–16。再在左、右、左同像素点击范围外点 11 或边 11–17，期望为空、精确命中和为空。各窗以真实鼠标框住全网格，右侧应选全域，左侧只能选到精确闭包。核对开启和退出前后快照及右侧的完整可见性。
- Maya 预设 commands.py 中 Ctrl+A 为切换通道盒与属性编辑器，故此处记录真正绑定的 Ctrl+Shift+A 以及 Blender mesh.select_all(action='SELECT')。分别由单个已选元素开始，保留选中编号、相对可见闭包的遗漏和额外成员，不能把全选观测当作 Maya 已证实行为。
- 每个 case 在同一进程内运行，--case point、edge 或默认 both。默认收齐各手势证据后判定。--observe 会记录相同差异，不将测到的范围错误写成通过。启动或隔离失败仍返回错误。每次使用全新输出目录。仅验证普通 Solid、原始单编辑网格和无遮挡平面。

```powershell
$tests = 'D:/source/AxisMeld-phase0/tests/python'
$b = 'D:/source/AxisMeld-build/panel-component-picking-20261218'
python -I -B -X utf8 "$b/stage/tests/python/axismeld_panel_component_picking.py" --blender $exe --output "$b/run01" --fixtures $tests --helpers $tests
```

## 静态核对

在普通 Python 中按四边面环独立枚举相邻面，得到点 14 的闭包为 9 点、12 边、4 面，边 8–9 的闭包为 12 点、17 边、6 面。两组的可选与不可选坐标均落在预期位置。已核对 M42 的九个夹具入口。尚未启动宿主，真实显示与选择结果须读取 states.jsonl、pixels.json、select-all.json 和 result.json。
