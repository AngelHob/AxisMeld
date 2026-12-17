# M38 · LoopTools 与组件复制的两级历史

基于 M21 菜单脚本和 Selection 验收建议 B。已有 mouse-zh 在原件展平后撤销一次，编辑复制窗口用例未穿过第三方菜单。新增独立 --only history-zh，默认 both、mouse、split 等运行范围不变。候选仅做静态检查，真实窗口结果以独立运行记录为准。

## 场景与判据

1. 使用原有立方体，顶角 Z 为 1 ± 0.125。以组件集 API 保存对角的顶点 (1,1,1.125) 和底点 (-1,-1,-1)，恢复顶面四角选择，沿用夹具唯一的起始 undo_push。后续只读采样，不通过回选组或调用历史操作器造状态。
2. 在 Maya 简中预设 VIEW_3D 的 WINDOW 内发 Ctrl+D。仍为同一编辑对象，网格由 8/12/6 变为 12/16/7。用边连接区分与底面相连的原件和独立四边面，检查只有独立面的四角被选。按实际索引验证点组有原两点和独立面对应角，逻辑令牌保持。每次重取 BMesh、目录、物理证据层及成员。
3. 复用截图定位和鼠标路径，点击「视图 → 网格上下文菜单 → LoopTools → 展平」。核对绘制来源、最后操作器 MESH_OT_looptools_flatten、仅独立面四角 Z 变为 1，原件、选区、拓扑、目录和层保持。坐标按原脚本取五位小数。
4. 鼠标回到视窗。Ctrl+Z 两次依次对照复制态和初态。Shift+Z 两次依次对照复制态和展平态。每一步重新读取并比较完整快照，任何一级不符即失败。

## 复跑

从仓库根目录运行，脚本可换为候选绝对路径。使用 M21 同一核验助手和离线 LoopTools 4.7.7 原包，SHA-256 为 ff1ca3b3fff73094379da8b1fa2c1acbc9d88d26b7dfc73bb9de5941a6b50108。指定新输出目录，私有桌面、独立配置、禁联网及自动执行，串行调度。

~~~powershell
python -B -X utf8 tests/python/axismeld_plugin_menu.py --blender $exe --fixtures tests/python --looptools $bundle --output "$out/history-zh" --only history-zh
~~~

保留 events.log、菜单截图、states.jsonl 与 result.json。除按键所在区域、六个完整状态和菜单来源外，检查进程退出、前台采样及二进制、插件包、测试脚本哈希。仅覆盖此插件版本在该预设下这一条编辑历史。

## 开发版实窗结果

独立简中场景 history01 通过。LoopTools 4.7.7 来源为离线归档，SHA-256 为 ff1ca3b3fff73094379da8b1fa2c1acbc9d88d26b7dfc73bb9de5941a6b50108。插件启用后经原生鼠标菜单修改副本，六个状态均核对通过。关闭插件后菜单回调恢复，私有进程退出码 0。安装包测试另记。
