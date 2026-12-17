# M40 · Maya 面板组件书签随原生副本保留

M36 发现导入时只支持整物体书签，M37 的 Maya 2026.2 面板在面、边、点三次操作后实际保存了三个 bookmarkModelView 节点，其成员均为 Patch 的面。此处只验证不编辑书签时的原生 PATCH。不能据此宣称 AxisMeld 已能本地编辑这些组件书签，也不验证新建导出或 Maya 菜单交互。

## 输入与隔离

仅接受可信的 axismeld_maya_isolate_panel.py --case components 同类测试目录。用 result.json 逐步还原每次面板新增的书签、选中种类和实际展开成员，再与 saved、reopened 及对应 patch.ma / patch.mb 的 SHA-256 核对。按本次证据获取 UUID 和名称，不固化机器或会话。当前 panel01 的 launcher.json 记录超时，已生成的文件与观察值可做回写测试输入，不能由此补记面板进程正常退出。脚本不会读取或执行启动器回执内的命令。

使用仓库 axismeld_exchange_roundtrip.environment 和 axismeld_monitor_runner.run_private。每个格式分别在全新目录内独占创建字节副本，宿主不打开原件。每个阶段独立配置、私有桌面、串行启动，禁场景自动执行，复查原件、证据文件、输入副本和输出摘要。不加载工作区脚本，不改授权和安全设置。Maya standalone 只检查副本，不保存。

## 证据链

1. AxisMeld 后台 native_scene.load 走 direct.read。期望 Patch 与 Control 均为网格，三组各有 OBJECT_ONLY 提示，没有转成可编辑物体书签或快速组。只将 Patch 沿 X 平移 0.125 米，native_scene.save 走 direct.write 的 PATCH，同扩展名另存为 changed。必须实际写入一个节点，排除无变化文件复制、创建新场景与集合操作。
2. 在 AxisMeld 及其原生工作进程结束后另起隔离 mayapy，分别清空场景并打开 source 与 changed，均设置 executeScriptNodes=False。按 objectSet 的真实 text、UUID、节点名、展开的完整 DAG 面路径核对三组。另核对两物体与 shape 的 UUID、面顶点环和局部坐标，检查 Patch 的 Maya X 增量为 12.5 厘米，其余矩阵分量和 Control 不变。
3. 各阶段的 checks.json 与 events.log、总 result.json 保留读回和哈希。只有独立审计和所有进程通过才标记 passed。可指定 --extension ma 或 mb，仅重跑所需格式。省略时顺序验证二者。--check-only 不启动任何宿主，不产生输出文件。

```powershell
$script = "$root/stage/tests/python/axismeld_maya_bookmark_roundtrip.py"
python -B -X utf8 $script --seed $panel --check-only
python -B -X utf8 $script --seed $panel --blender $exe --mayapy $mayapy --fixtures "$repo/tests/python" --output "$root/work/pair01"
```

$panel 为面板结果目录，$root 为这次独立验收根，$exe 为待测程序，$mayapy 为 Maya 2026.2 的 mayapy.exe。再次执行须换用未占用目录。

## 跨宿主结果

pair01 的两个 AxisMeld 进程与两个独立 Maya 2026.2 审计进程均返回 0。两个原件与各自输入副本的 SHA-256 都未变，每次只有 Patch 一个物体被回写，X 增加 12.5 厘米，Control 和全部局部几何数据符合基线。重开后实查 bookmarkModelView 角色、三个名称、节点 UUID 和 1、6、4 个面完全一致。此处有意保留 v1 的 OBJECT_ONLY 导入提示。该版本只保证从原生工程回写到副本时保护这些面书签。
