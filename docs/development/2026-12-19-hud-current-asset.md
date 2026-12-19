# 2026-12-19 当前资产（活动物体）

Maya 2026 的 startup/initHUD.mel 第 381–392 行使用 HUDCurrentContainer，根据 currentContainerChange 显示当前容器。AxisMeld 只复用 Current Asset 的菜单位置，按 selection.assets 在 modeling_common_ops.py 中的规则显示活动物体自身的 Blender 资产标记，不实现 Maya 容器管理。

在 draw_axismeld_readouts 原有读数末尾增加一行“物体资产”。读取当前上下文原始活动物体的 ID.asset_data，存在时仅绘制物体名称，省略内部 ID 前缀。没有活动物体或物体未标记时显示破折号。数据块、材质或实例集合单独标记不算物体资产。不展开实例，不查询库、文件路径、目录或资产元数据内容，不遍历选区。

沿用 2026-12-19-hud-controls.md 的每视区运行期 int、父开关、四视图分派与可见矩形裁切。使用第 8 位（256），默认关闭，RNA 上限从 255 扩到 511，旧宿主没有完整位空间时禁用该行。仅在 HUD 正常重绘时读取，不增加定时器或消息订阅。

后置验收关注无活动、仅数据标记、物体标记与清除、改名、长中文名截断、双窗与四视图、总叠加和文字开关、旧版 RNA 范围。
