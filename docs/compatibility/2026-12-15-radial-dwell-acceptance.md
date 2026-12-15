# Q 四向选择和径向停留预览验收

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-radial-dwell-preview) · [源码与校验值](2026-12-15-radial-dwell-preview-snapshot.json) · [测试页](https://angelhob.github.io/AxisMeld/)

基于 Blender 5.4 Alpha 增量编译，功能提交 `9ab25724cf7a6a1a76bded65137a9d12f22beb33`。Buildinfo 关闭，以交付清单和回执对应提交。后续测试和文档提交不改变发行包身份。

## 交互核对

1. 选择 AxisMeld Maya 2026 键位，在 3D 视窗按住 Q 和左键。右为套索、左为绘制选择、上为对称、下为选择。四个空斜角不执行命令。进入下方选择后左上框选、左下清空。两组约束目录保留未适配灰项。
2. 按住 W 和左键划过 Select 到下方选择约束。旧版会中途打开子环，本版快速穿过可直达列表。停留试用值为 140 毫秒，允许 3 逻辑像素微抖。这两个值未按 Maya 的内部参数标定。
3. 在 Select 中心偏左 31、向上 24 逻辑像素处展开子环。旧版原地松键会切为框选。现在需离开展开坐标才会接受子环命中。证据范围见[停留设计](../development/2026-12-15-radial-dwell.md)和[目录对照](../development/2026-12-15-root-catalog-check.md)。

## 自动验证与人工边界

- 原生 4 组 143 项、Python 19 组 151 项通过。候选程序 14 组 GUI 使用隔离工厂设置与模拟事件。补验 maya-companion、maya-content 和 maya-content-state，核对独立参数区、方向状态和 18 像素伴随行高，普通菜单仍为 24 像素。
- 匿名重新下载 ZIP 和校验文件。解压后核对 6533 个文件和 154 个指定资源。运行副本通过 radial-dwell、radial-dwell-release、maya-content-state。125% 缩放下用英文和简中默认主题检查 Q、Select 和 W 穿过场景。
- 测试页 14 项浏览器检查通过。线上 6 个文件与发布分支逐字节一致。发布时 415 项，其中 400 项当前、15 项历史。保留 47 项既有人工结果。新增 RD-01～07 和 Q-01～03 等待实机测试，模拟输入未计入人工验收。
- 此包仍保留无选择未命中的 Blender 原生右键。后续空白右键版本另行验收。物理鼠标手感、跨窗口和实际高 DPI 显示未据此判定。
