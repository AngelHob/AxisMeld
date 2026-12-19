# 2026-12-19 活动网格组件透显

本机 Maya 2026 的 scripts/others/createModelPanelMenu.mel 第 2473–2484、2567 行按编辑器读写 activeComponentsXray，与场景透显和关节透显分列。updateModelPanelBar.mel 第 678、699 行同步当前面板，startup/resetModelEditor.mel 第 25 行默认关闭。

AxisMeld 只适配 Maya 工作区和键位下实体视图的编辑网格。SpaceView3D.axismeld_xray_components 使用 runtime.flag 第 19 位，不存工程，不改选择、拾取、变换或物体透显。开启要求显示叠加、关闭原生透显与重拓扑，面域遵守显示面。切换到不适用条件时保留开关，暂停绘制，仍可关闭。仅支持单域。extract_mesh_vbo_edit_data.cc 在点模式会由两端推导选边，混合模式无法保证真实选边一致。

复用 overlay_mesh.hh 编辑批次、资源、主题色、裁剪、位置偏移和独显索引。参照 overlay_curve.hh 采用 DRW_STATE_DEPTH_GREATER，与原有 LESS_EQUAL 互补，使用 DRW 逻辑深度，不手动反转或采样屏幕深度。仅额外提交选中域的半透明颜色，不写深度。overlay_edit_mesh.bsl.hh 在光栅化前剔除缺少对应 SELECT 的图元，边按原生首顶点约定。普通通路显式关闭过滤。无新增网格遍历、几何副本、缓存或依赖。

仅普通实体编辑笼参与，跳过置前、独立修改器笼、线框物体、离屏输出和选择或深度请求。多层选中面可能叠色。开关关闭不发补绘。后续分项验证点边面遮挡、空选、双视窗与独显、Alt+Z、隐藏、拾取不变和不同图形后端。当前仅开发。
