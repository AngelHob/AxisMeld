# R670 粘贴关键帧的起始帧

Blender 的操作器 poll 收不到本次属性，原实现按当前帧预检会挡住改到空白时段的粘贴。保留 Graph 单条可见、可写、已选位置或缩放轴及独占动作、无 NLA、无归一化、整数场景帧、剪贴板来源与同轴限制。poll 及当前 Graph 空间上的 axismeld_paste_available() 只核对资格。传入 start_frame 后以该整数帧核算完整目标区间、舍入、精度和碰撞。普通菜单在原窗口覆盖内显式传入 scene.frame_current，选项可另选起始帧。axismeld_paste_token 仍返回版本及键数。

graph.axismeld_paste_keys 执行前重新匹配版本和通道并强制检查实际区间，未传 start_frame 时仍使用当前时间，0 与负整数可显式传入。目标起点及最后一键限制在 ±1048574 帧，保留 0.01 帧间隔保护。仅在原生 CFRA_START 时间偏移计算处接受本次粘贴上下文的可选帧，沿用原单曲线 MIX、原生选择处理、通知和撤销。保持场景时间、剪贴板及普通 Graph / 摄影表粘贴不变。
