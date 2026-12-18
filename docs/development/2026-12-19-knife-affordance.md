# 多切割工具的边吸附步长

本机 Maya 2026 的 scripts/others/modelingToolkitPluginInitStrings.mel 提供 Multi-Cut 中点、沿边拖动与 Snap Step %。AxisMeld 已有近边捕捉、边外预览和百分比标注。Blender Knife 的 SNAP_MIDPOINTS 仍只取中点，透视下穿越边的二维中点也可能与三维中点投影不同。

在 Maya 键位和界面下，内置 Knife 工具的展开设置增加边吸附步长。初始 50%，可选 25%、20%、10%、5%。AxisMeld runtime.py 从 industry_compatible_data.py 继承 Knife Tool Modal Map，默认 Ctrl 对应 SNAP_MIDPOINTS，Shift 对应 IGNORE_SNAP。工具设置按当前用户键图显示首个启用的按下动作，状态行继续走原生模态提示。其他键位和兼容界面、脚本投影、刀具交接与复制均保留。该子集不包含 Maya 拖回修改既有切点。

原有首击前 KnifePreview 排除修饰键，普通左键在 invoke 中合成 ADD_CUT。单独增加“首点按步长吸附”，默认关闭。用户开启时，原有无修饰悬停和活动 Knife 工具无修饰左键调用均从工具属性读相同步长，在 knife_start_cut 执行期间临时使用等分，随后恢复原模态状态。保留 Shift/Ctrl 加鼠标原有选择、非左键触发与等待输入的普通 Knife 调用。沿用已有预览几何缓存，不加监听、工具切换或轮询。后续穿越点仅随中点模态动作等分，切换忽略吸附动作即时更新落点。

以当前 KnifeEdge 的三维笼坐标计算最近内部等分点，分割后的边以各自端点为准。同距取靠近第二端的一点。边仍按原鼠标距离排序，细分步长时按鼠标距离判断端点，避免短边的内部点自动变成端点。原 50% 保留中点的端点判定。当前边与穿越边均重新投影实际落点，沿用原可见性、穿透与裁剪规则，阻挡时跳过该候选。忽略吸附期间不做步进。仍沿用中点模式对约束的优先级，不承诺同时精确满足角度和步长。

待验项目包括透视长边与短边、局部遮挡和穿透、多个穿越边、Shift 与 Ctrl 交替、撤销、独显、原生界面及非交互 Knife Project。本轮仅开发。
