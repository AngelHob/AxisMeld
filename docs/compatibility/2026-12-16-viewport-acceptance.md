# 视图栏变换控件 · 2026-12-16

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-viewport-preview) · [功能源码](https://github.com/AngelHob/AxisMeld/commit/3f3f00c270fa2ac31267391bf6f654fb1d271281) · [变换控件设计](../development/2026-12-16-viewport-transform.md) · [上一版启动与兼容界面](2026-12-16-retention-acceptance.md)

完整解压到新的可写目录，双击 `AxisMeld.exe`。程序仍然默认打开 Maya 布局。需要完整原生工作区时，从左上角菜单进入偏好设置 → 界面 → 显示，选择“Blender 兼容界面”。

## 对照结果

[第二行按钮](../../scripts/startup/bl_ui/space_axismeld_view.py)直接调用 [VIEW3D_HT_header.draw_xform_template](../../scripts/startup/bl_ui/space_view3d.py)。方向下拉保留“全局”或自定义名称，轴心保留图标，吸附显示当前目标图标或“混合”，衰减编辑按钮后恢复衰减曲线弹窗。控件宽度由原生模板计算，未对文字另作截断。

| 对照项目 | 结果 |
| --- | --- |
| 窗口与模式 | 1920 × 1000、1024 × 768，界面缩放 100%。对象和网格编辑模式各对照一次原生与 Maya 布局 |
| 空间不足 | 窄窗内按钮行宽 452 像素，滚动可达整组。宽窗内按钮行宽 1325 像素 |
| 中文显示 | 比较“全局”“自定义坐标系”“混合”的文字像素，匹配分数分别为 0.926、0.913、0.933。容许抗锯齿和绘制位置差异 |
| 几何 | 吸附与衰减开关中心距均为 72 像素。自定义方向及混合吸附状态下，悬停底色总跨度为原生 265、Maya 267 像素。边缘底色每侧相差 1 像素 |
| 操作 | 实际点击吸附与衰减开关，验证对象和组件的设置独立。检测方向、吸附、衰减弹窗绘制。Shift、Ctrl 组合选择、独立显示、浮窗返回和标题栏回调保持可用 |

旧版缺少衰减开关会触发回归失败。新安装及 ZIP 解压副本通过。下列测试从包含[测试脚本](../../tests/python/axismeld_viewport_transform_events.py)的开发分支运行。首次启动与上游工厂对照分开执行。

```powershell
$exe = (Resolve-Path '.\AxisMeld-Preview\AxisMeld.exe').Path
$root = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid())
python -B tests/python/axismeld_interface_startup.py --blender $exe --output "$root/startup" --click
foreach ($size in '1920x1000','1024x768') {
    $env:AXISMELD_TEST_WINDOW_SIZE = $size
    python -B tests/python/axismeld_viewport_transform_events.py --blender $exe --output "$root/transform-$size"
    python -B tests/python/axismeld_viewport_strip_events.py --blender $exe --output "$root/strip-$size"
}
```

## 包与源码

| 校验项 | 结果 |
| --- | --- |
| 功能提交 | `3f3f00c270fa2ac31267391bf6f654fb1d271281` |
| ZIP | `AxisMeld-2026.12.16-viewport-preview-windows-x64.zip`，280,216,403 字节 |
| ZIP SHA-256 | `57c31a2b244f795cdbf35b256eb43af23cfc41f69ec64c0fbb2663a0cf9c94fe` |
| 程序 SHA-256 | `ab1f1f759ad6d2d562c1457bc07653d441e27093dfbf9e36fa57958652fc207c` |
| 清单 SHA-256 | `1ebbf1412971d46f8c768997b0abaf4b11d05a95fef2a7d6bed8b2d33d07ef6c` |
| 包内容 | 6538 个文件、176 份选定资源、29 份许可文件 |

仅运行时 Python 视图栏脚本发生变化，程序二进制与上版相同。请完整解压更新。Windows Release 增量构建、两份独立安装、28 组 GUI 回放、解压副本和 GitHub 匿名下载副本各 9 组回放通过。从 GitHub 匿名下载后再次运行两种尺寸的控件对照与六进程启动回归，首次启动、保存偏好、重启和旧工程载入全部通过。

[公开测试页](https://angelhob.github.io/AxisMeld/)保留前 551 项，新增 RET-05，共 552 项。当前有效 535 项，490 项待人工确认。自动验证不改变人工标记。高 DPI、第三方插件、实体多屏及实际生产工程仍需验证。
