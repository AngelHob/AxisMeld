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

## 出包与补充回归

[Sets 发布页](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.17-sets-preview) · [运行时提交](https://github.com/AngelHob/AxisMeld/commit/3ad9c5e4ebd3c44ec44f10e364c3dc6baaf3dbc6)

| Windows x64 | SHA-256 |
| --- | --- |
| 安装器 | `8fe8a843677372cf2246b0f0e140b1e651e4848811617b27e2525f0447ed2ab0` |
| 便携 ZIP | `2e4a60d09d4e79bbf48bfc9ff38e72acb998c97f4ffe922adf85947e14791bdd` |
| 清单 | `69654c39062240a1687912c9ec33d8da92f159a2ea96e2d573e05d799853964a` |

- 便携包 6,565 文件逐项校验。Windows 身份、工厂配置及九项真实窗口检查通过，涵盖多切割、35 个连续切换用例、手势交接、工具入口和输入界面。独立测试注册表核对安装、重复升级、旧版升级、拒绝损坏或占用的文件、卸载及注册项移除。从 Panels 正式归档的 6,562 文件升级，个人工具架、工作区、插件及工程四个独立样本在升级和卸载后均未改变。
- 从 ZIP 解压的独立副本复跑 16 组后台与 9 组隔离窗口组件测试、Tide07、5.3 互通及拓扑追踪。另以[UV 与材质](../development/2026-12-17-component-uv.md)验证回选边环标缝、指定面材质、展开和缩小 UV 岛。原生细分、重开后回选八条接缝及四个顶面，全部 96 个面角 UV 符合预期。删集后再次重开，独立快照一致。
- [重复操作](../development/2026-12-17-component-cycles.md)在同一个窗口轮换点、边、面。每轮创建、回选、改名、更新、再回选、删除，逐项实际撤销并重做。先完成 120 轮，再独立完成 1,200 轮。后一次耗时 315.51 秒，共 7,200 次操作、7,200 次撤销、7,200 次重做。第 20 至 1,184 轮间的 62 次采样中，工作集为 525.4 至 533.4 MiB，进程私有内存为 814.7 至 823.6 MiB，句柄数为 1,303 至 1,325。采样期间未记录新增的显卡驱动异常。这是单立方体重复编辑，不能推断数小时的真实工作负载或所有插件的稳定性。

### 与 Maya 实测的交集

发布包验证后，用独立 Maya 2026.2 进程新建场景，再另起进程重开 23 个集合。整体细分单点、单边、单面分别得到 1、2、4 个成员。另测细分单边的端点和全体顶点集，仍为原来的 2 个、8 个顶点。AxisMeld 复测了相同的成员数量及位置。Maya 还可在一个集合内混合不同对象的点、边、面，以及按实例创建顺序继承部分成员。本版每组采用一个域，多个物体实例遵循 Blender 实际进入编辑模式的对象，保留各自目录。对照限于上述指定操作，不覆盖任意历史节点。

六孔法兰额外样例使用闭合四边网格。原件内孔口沿、外肩接缝、铜色倒角各 72 个成员，原生细分一次后为 72 点、144 边、288 面。两个文件已分别在独立窗口通过菜单回选 72 个顶点。样例保留在本地。

```powershell
python -I -B -X utf8 tests/python/axismeld_component_uv.py --blender $exe --output "$out/uv-material"
python -B tests/python/axismeld_component_cycles.py --blender $exe --output "$out/cycles" --rounds 1200
```
