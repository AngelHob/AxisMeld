# 主界面与建模补验 · 2026-12-20

本次从 [R917 开发预览](2026-12-20-interaction-preview.md) 的缺口接续。使用独立的 Windows 桌面、隔离配置和自建资产，图形任务串行。候选整包另按 [L01～L07](2026-12-18-deferred-package.md) 计数。这里的补验使用预览的运行副本，EXE 的 SHA-256 为 `fd7bc85a4bb7f8b90fd517c3783eba71e3961c6a22486d7d7e23012ada74851d`。

## 窗口回放

| 范围 | 结果 |
| --- | --- |
| 已有完整会话 | 147 个不同场景，沿用各自当时的通过记录，未重新启动 |
| 原 170 项中缺少证据的 17 项 | 全部获得独立的开始、通过、正常退出和零前台占用记录 |
| 另加的 3 项 | 两个第三方面板重排、深层共享集合、双窗相机 |
| 此时累计 | 167 项有完整会话，另 6 项有单项成功但会话后续失败记录。以后新增的整包边界用例单列 |

6 项分别为 `entry_roster`、`isolate`、`faces`、`channel_floating`、`channel_pinned`、`layer_order`。原始记录保留。它们之后的 `entry_menus`、`soft-feedback`、`channel_inputs` 和 `layer_input` 已在对应修复后独立通过。本轮仅核查原始先后顺序、独立成功标记与结束状态。

17 项包括 `sample-range`、`paint-group`、`panel_uv`、`families`、`gp_ik`、`bones`、`lights`、`light_links`、`energy`、`color`、`animation-layers`、`animation-clips`、`animation_tracks`、`graph_keys`、`graph_snap_keys`、`graph_snap_options`、`graph_paste_single`。只检查对应的窗口命令、状态或操作，不据此声称某个专业模块已可用于生产。

- 首次 `graph_keys` 在尚未复制且首帧有键时期待整张命令表可用。旧前提与防覆盖规则冲突。改为核对复制、剪切、删除、范围设置与两种粘贴入口的实际条件，复跑只执行此项。剪切后一步撤销恢复第 1、8、16 帧。
- `channel_pin_reorder` 用真实 Shift 点击固定两个附加面板。拖动后两行中心 375、312 交换，分别点击只改变对应按钮。松开稳定后确认分隔条与下方内容，不代表任意实例面板提供重排回调。
- `layer_shared_depth` 以 72 个滚动项、两条 12 层路径、共用叶、其他集合归属、另一视层和场景测眼睛按钮和撤销。单归属物体按预期隐藏，另一条可见集合中的物体仍能看到。
- `multiview_camera_isolation` 经过八次状态比对，两独立窗口共享相机数据。门遮罩按窗口独立，安全框按相机数据联动，局部相机切换保留场景渲染相机。该项通过命令分派观察数据。
- `axismeld_sidebar_return.py --across-displays` 通过两个真实 1920 × 1080 屏幕，Vulkan，双方 96 DPI。通道盒 281 → 233、属性编辑器 481 → 433 像素。主屏缩窄，分离至副屏，取消一次再放回，宽度、布局、面板绘制与页签恢复。混合 DPI 和物理拔插未覆盖。

## 建模和输入

- `full-menu-entry` 通过 2 倍缩放下的 56 项菜单，静止松手保持实体显示，再点击切换线框。独立的 `modeling` 经过 11 组，包括 12 个空格入口、撤销、保留变形器、Ctrl+B 取消与确认、曲线曲面上下文。
- `selection` 在前 8 组通过后，因旧标题高度点空而停止。按当前菜单目录与布局定位，真实点击全选、按住右键扩缩、取消、撤销、近期命令、W/E/R 和独立 F13 重载均通过。续跑环境为 `AXISMELD_SELECTION_FROM=menu`，标记 `AXISMELD_SELECTION_MENU_PASS`。
- `object-modeling` 先通过 5 组和中心取消。北向已有目标焊接，改从实际菜单查找两个独立网格下明确不可用的挤出项。续跑 `AXISMELD_OBJECT_MODELING_FROM=disabled`，标记 `AXISMELD_OBJECT_MODELING_FROM_DISABLED_PASS`。完成禁用、取消、目标变动、预选、改键、四视图像素间隔及多切割、环切、Poly Build 笔划撤销。以上两项均保留原失败记录和独立分段标志。
- `axismeld_curve_persistence.py` 独立写入后在另一进程打开。2049 点 Poly 和加权 NURBS、127 锚点贝塞尔、8 × 8 双周期曲面检查权重、手柄、平滑与拉直、换缝及不完整选择保护。
- `axismeld_mesh_persistence.py` 的 `point`、`corner`、`normals` 分开运行，分别核对写入与重开，每份记录为子集结果。66,049 个点和 262,144 个面角保留目标的其他颜色、活动与渲染层、UV 和源数据。全透明字节样本、隐藏元素、共享目标或确认时换目标受保护。自由法线先存储，修改首项后拒绝过期的清除请求，重新确认清除后撤销并重开。首次驱动跨计时回调沿用了旧区域和旧元素引用，分别导致上下文失效和字节颜色还原不一致。改为每次回调重新取得视窗并在操作后重新定位数据，再完成三份独立工程。
- 复跑各窗口使用 `python -B tests/python/axismeld_r3_window.py --blender $exe --output $fresh --only $case`。曲线、网格和跨屏使用各自入口及同样的 `--blender`、`--output`。不要把开发记录覆盖为正式包结果。

实际工程必须先备份。Maya 布局保存会清除带 UV 的本地可写网格接缝标记，包括隐藏物体及共享网格。独立测试使用模拟输入，无法替代实体笔、输入法候选、混合 DPI 或用户插件组合。
