# Sets · 组件选择集验收

从“创建 → 集 → 快速选择集”保存，在“选择 → 快速选择集”回选，条目右侧齿轮管理。网格编辑时先选定一种类型。对象模式沿用原对象集，姿态模式沿用原生骨骼集。选择组件不改变集合链接、材质、权重和渲染可见性。详情见[公共层](../development/2026-12-17-set-management.md)、[编辑器](../development/2026-12-17-component-sets.md)、[拓扑证据](../development/2026-12-17-component-tracking.md)。

## 验证结果

- Windows x64 Release 增量编译，程序 SHA-256 为 `10184a1e479e15afe0e658074177d2cda1592b62fdf8f2682e7965ae941d41e5`。后台 16 组、隔离窗口 9 组通过。用实际位置检查立方体细分后原点不增选、原边拆成两条、原面拆成四个。另测 65,539 点、非均匀二次切分、偏移环切对应的 BMesh 操作和保存重开。偏移环切未验证鼠标拖动。百万孤立点单组追踪写入约 4.51 秒、解析约 0.78 秒，不含完整界面耗时。
- 实窗验证中英文菜单、键盘回选、创建、改名、更新、删除和解除的撤销重做。解除对话框通过操作器打开，取消保留原记录。同名集以对象名称区分。两对象的第二次写入分别注入失败，创建、改名、更新、删除均回滚。更多[用例说明](../development/2026-12-17-component-set-checks.md)。
- 独立验证 AxisMeld → 原生 Blender 5.3.0 另存 → AxisMeld，三种组件集和五个追踪属性均保留。降级打开有数据丢失警告，限该样本。自带 FBX、GLB、GLB 属性导出导回与对照相符。启用自定义属性后，GLB 的同名用户字段保留，内部目录和令牌不再导出。见[互通试验](../development/2026-12-17-component-interop.md)。
- 旧对象集、骨骼集、独立显示保存重开、Rigify 和 Pose Library 以及 Tide07 工程副本面板回归通过。Tide07 的 193 份来源文件未变。[组件工程回归](../development/2026-12-17-tide-component-sets.md)另经三个后台进程在两个对象新建六个集、重开回选、更新、删除再重开。170 个网格的几何、UV、顶点组、权重和材质核对一致。快捷键审计保留 183 个受保护映射，测试站仅扩展 MB-21 步骤和预期，不更改历史结果。

## 操作边界

每组每个原始顶点需 12 字节，边或面集另需每个对应元素 4 字节，撤销与副本还会额外占用内存。单网格上限 16,777,216 点。物体实例共享网格层，目录按对象归属。多对象集的所有对象须一起进入编辑模式。出现重复槽位时请单独编辑多出的副本，从齿轮确认解除它的记录。真正删除成员后可在剩余对象上解除失效记录。若原件与同标记副本发生唯一替换，最终状态无法证明编辑历史。

重复、挤出、应用镜像、减面或体素重网格可能让整张网格的旧身份失效。验证不通过时保留当前选择，手动选定正确成员后更新。部分隐藏时只回选可见部分并提示。交换文件不提供组件集往返保证。请保留原始 .blend 备份，先在副本验证制作流程。

## 复跑

每一项使用新目录。图形窗口串行执行，运行前后检查驱动事件，保留[此前中断记录](2026-12-16-endurance-risk.md)。不启用外部提交。

```powershell
python -B tools/axismeld/quickcheck.py
python -I -B -X utf8 tests/python/axismeld_tide_component_sets.py --blender $exe --project $tide --output "$out/tide-components"
python -B tests/python/axismeld_component_tracking_test.py --blender $exe --output "$out/tracking"
python -B tests/python/axismeld_component_sets.py --blender $exe --output "$out/background" --background
python -B tests/python/axismeld_component_sets.py --blender $exe --output "$out/window"
python -B tests/python/axismeld_component_interop.py --blender $exe --stock $stock53 --output "$out/interop"
python -B tests/python/axismeld_quick_sets.py --blender $exe --output "$out/objects"
python -B tests/python/axismeld_view_isolation.py --blender $exe --output "$out/isolation"
python -B tests/python/axismeld_panels_addons.py --blender $exe --output "$out/addons"
python -B tests/python/axismeld_tide_panels.py --blender $exe --project $tide --output "$out/tide"
```
