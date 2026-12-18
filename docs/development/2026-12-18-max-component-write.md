# Max 同名组件集原位更新的独立验收

仅用受信 axismeld_max_subobject_probe.py 生成的可见双 Twin 小样。原生两次采样必须一致，原始两个 handle 依创建顺序取自回执。每个物体三个域均有 ProbeSet，场景同名物体组只含第二物体。全程只打开合成副本。

1. 私有桌面启动两次独立离线 AxisMeld 后台。第一次复用 bridge 的导入、六组逐项召回与 local.blend 保存。第二次按 SHA-256 和原始目录核验保存文件，按成员对象绑定与域定位 token，调用 axismeld.component_set 的 UPDATE。一次操作后重新取目录。第一物体点改为原生 2、6，第二物体边改为原生 6、8，第一物体面改为原生 1。边按原生无向端点对应，不假定两宿主边号相同。重查六组实际召回和物体组，比较坐标、面环、边、矩阵及对象名。要求 PATCH 另存 changed.max，物体更新 0，组件集 3，警告中无 MAX_COMPONENT_UNSUPPORTED。
2. 新私有 Max 进程只打开源与回写文件的隔离副本。先记录场景预选、点边面预选、隐藏、两类矩阵、单位和物体组，再以原生 SDK、无关诱饵和 ActivateSubSelSet 实测六组。预期由原探针的固定几何与独立目标编号生成，不能采用回写者报告的成员。逐项比对其余三组和两物体几何，确认文件摘要均未变。辅助探针仅允许复核过的 LF 或 CRLF 版本。
3. 仅成功时写 result.json。重跑需新输出目录。--fixtures 指向可信 tests/python，--bridge-helper 和 --hidden-helper 可指定未整合的脚本，--exchange 只用于定位和隔离 Max。四个目录默认按同仓库布局定位。不要从样本目录载入脚本。

在仓库根目录以已独立记录的样本摘要运行。第一条命令需要原始 raw 目录，第二条命令可追加 --check-only 先离线核验回执。

```powershell
$t = 'tests/python'
python -I -B "$t/axismeld_max_component_write.py" --blender $exe --seed $raw --source-sha256 $src --output "$w/write"
$dst = (Get-FileHash "$w/write/patch/changed.max" -Algorithm SHA256).Hash
python -I -B "$t/axismeld_max_component_reopen.py" --seed $raw --source-sha256 $src --changed-sha256 $dst --patch "$w/write" --helper "$t/axismeld_max_subobject_probe.py" --output "$w/audit"
```
