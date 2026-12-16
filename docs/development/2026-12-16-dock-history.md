# 每个停靠页签保留自己的编辑器历史

## 可复现的问题

在 [Controls 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-controls-preview) 的 Maya 工作区，把第一个 3D 视图设成 35 mm，复制页签后把第二页设成 77 mm，再把第二页切到 UV。

1. 切到第一页又切回第二页，点返回 3D，落到 35 mm。第二页仍是 UV。
2. 第一页改用图像编辑器，第二页的 UV 被改成图像编辑器。第一页仍是 3D。
3. 只将第二页拖成浮窗，77 mm 的历史留在主窗，浮窗手动切回 3D 得到默认 50 mm。

## 归属规则

- 沿用 [停靠布局](2026-12-15-docking.md) 已保存的原生空间列表和页签顺序。一个显式页签连同它之后、下一个显式页签之前的普通编辑器历史一起移动。列表头始终为活动编辑器。视觉顺序仍由页签排名决定。单页保留 Blender 的原生编辑器历史。
- 选择编辑器只在当前页查找。切页、换序、浮动与回并保留各自的历史。复制时生成独立的历史副本，关闭时一并清理此页的历史。临时空间沿用原生路径。只读属性 `Area.axismeld_has_view3d_history` 供面板返回入口判断，不从同组其他页借用视图。
- 不增加文件格式字段。旧文件中已混排的无标记历史只能按保存顺序归入前一显式页，无法推断原始归属。测试保存重开时开启“加载用户界面”。

## 独立验证

从仓库根目录执行，将示例路径换成实际的 AxisMeld 安装件。开发构建可使用 `blender.exe`，输出目录须为新路径。

```powershell
$blender = 'D:\AxisMeld-Preview\AxisMeld.exe'
$output = Join-Path $env:TEMP ("axismeld-dock-history-" + [guid]::NewGuid())
python -B tests/python/axismeld_dock_history_events.py --blender $blender --output $output
```

脚本使用隔离偏好与工厂场景，每例都从保存的双页签场景重新开始。以 `run.log` 中的 `AXISMELD_DOCK_HISTORY_PASS` 和退出码 0 为准。输入来自模拟窗口事件，不能代替实体鼠标或跨物理显示器的验收。

| 场景 | 验收条件 |
| --- | --- |
| `restore` | 切到相邻页再切回来，分别恢复 35 mm 和 77 mm。 |
| `subtype` | 第一页切到图像编辑器后，第二页仍为原图的 UV 编辑器。原生编辑器选择器能返回第一页的视角。 |
| `reorder` | 两个 UV 页各固定一张图，拖动重排并保存重开，核对各自的图和焦距。 |
| `duplicate` | 复制带历史的 UV 页，修改复制页的焦距，关闭后原视角不变且无遗留编辑器。 |
| `no_borrow` | 合并进来的大纲视图没有自己的 3D 历史，返回命令应取消。 |
| `temporary_render` | 进入并关闭最大化的渲染结果窗口，核对两个页签和 UV 图像。 |
| `move_group` | 两页分别改用文本和 UV 编辑器，整组拖到大纲视图，核对两页各自的历史。 |
| `detach` | 第二页拖成独立系统窗口，返回 77 mm 再切回 UV，拖回主窗后仍能分别恢复。 |

## 2026-12-16 验证记录

同一脚本在 Controls 预览的 8 组场景均复现错误。Windows 开发构建（程序 SHA-256 前 12 位 `2B829982DAB7`）分别以 1920×1017、1280×820 的窗口参数运行，8 组各通过两次。原有 `axismeld_hotbox_ui_runner.py --suite docking` 在两个版本都通过。此次测试未拔插显示器，也未修改人工验收记录。
