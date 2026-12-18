# M3 · 面独显期间切换实体 X-Ray

## 证据与未测项

基线 392a372 的 source/blender/editors/space_view3d/view3d_axismeld_components.cc:66–75 排除 V3D_SHADING_XRAY。supported:144–149 阻止进入，visible_mask:284–306 在任一重绘或选择查询时把 Session.valid 置为 false。drawing_mask:310–325 经相同路径。只关掉 X-Ray 不会让已失效的会话自行恢复。切换后不触发重绘或查询就切回属于不同情况。

在 392a372 的解包版上，单独用 Ctrl+1 保留面 0，再用当前预设的 Alt+X 开关透显。会话号一直为 2，面列表由 [0] 变为空，关掉透显也不恢复。旧的双视窗用例在切换透显并复制后同样失去面范围。该脚本 tests/python/axismeld_duplicate_scope_extra.py:202、244 主动把此时空掩码作为预期，不能证明单独切换、关闭后状态或范围外误选。新用例要求立即复制和等重绘后复制两条路径均保留独显，副本不可经原生局部成员位整件漏出。保留旧版复现开关。

风险集中于面范围消失后，原先排除、现已重新绘出的面进入可选集合。此处独显并未设置 BM_ELEM_HIDDEN，不能推断真正被 H 隐藏的面可选。scripts/modules/axismeld/face_isolation.py:55–72、132–139 以 supported 和 visible 为界，空掩码时 delete_impact 不再提示。这是丢失保护的调用路径，不代表已在现场发生误删。不同视区的选择仍共享。

## 最小方案

在现有 supported_view 只移除 V3D_SHADING_XRAY 排除，保留实体着色、阴影、所有 extra 检查、栈、共享、模式、隐藏和拓扑保护，使用已有每视区的掩码和会话。无需切换保存隐藏标志、覆盖键位或重建原选择。不应仅在 unsupported 时保留 valid 却让选取使用空掩码，也不应从旧索引盲目恢复。先在普通网格验证，再决定是否在 masked-rollout 支持副本。

- Workbench workbench_engine.cc:244–259 对同一 mesh batch 提交透明颜色与透明深度。overlay_mesh.hh:115、357–369 在 X-Ray 强制面点，draw_cache_impl_mesh.cc:859–894 和 :914–935 已分别用隔离批次过滤编辑三角、点边、面心及选择 ID。仍需实际透明混合和遮挡截图。
- X-Ray 点击走 editmesh_select.cc:447、678、892 后的 CPU 投影。框选、套索、刷选见 view3d_select.cc:860–913、4126–4179、4869–4921。view3d_iterators.cc:221–228、348、410、500、597、636 在对应遍历先获取 visible_mask 并按域过滤。mask 为空时按原生全量遍历。不可在此强制走 Z 缓冲，否则丢失原生穿透拾取语义。
- Maya 预设 runtime.py:44–56 基于 industry_compatible_data.py:798 的 Alt+X，Blender 默认 blender_default.py:1887 为 Alt+Z。keymap.py:141–202 会按用户映射过滤。另有 modeling_common_ops.py:517–522 的 display.xray 直接写 show_xray，故仅拦一个按键不能解决。

## 复现与验收

复用 axismeld_panel_isolate_window.py 的私有配置与等宽双视区。左窗 Ctrl+1 独显，右窗完整。默认必须找到实际有效的 X-Ray 键才发输入，缺失时留证失败，不偷换入口。另可指定 --route setting 走 Maya 显示设置。所有步骤记录选择、作用域、几何和隐藏状态，不执行复制或删除。

旧版 --baseline 只做局部视图中单面 0 的开关对照。等待真实 POST_PIXEL，在不复制、不发送任何选择操作的条件下验证 X-Ray 开启与关闭后均已丢失原面集且被排除的前面和侧面重新可见，选择和几何不变。正式验收使用无 --baseline 的新目录，增加完全藏在面 0 后方的小面 3，同时独显面 0 和 3。X-Ray 开启时点击范围外侧面 2 应为空，框住三层面心时应能穿透选取 0 和 3，最前方的范围外面 1 仍不能命中。用相同键关闭后再次框选只能选到 0。右窗单击侧面 2 为正对照，最后退出局部视图。脚本覆盖实体透明度 0.5。透明度极值、编辑边点、背面剔除、多对象、阴影、其他叠加、代理副本及热缓存首帧仍需分别验证。

离线用 runpy 加载默认 Industry Compatible 和 Blender fallback，按 AxisMeld generate_keymaps 合并后，在 Mesh 和 3D View 中只找到 Alt+X 的 view3d.toggle_xray。以下命令分别指向旧版和候选的独立新目录。

~~~powershell
$x = 'tests/python/axismeld_isolate_xray.py'
$fixtures = 'tests/python'
python -I -B -X utf8 $x --blender $old --fixtures $fixtures --baseline --output $baseline
python -I -B -X utf8 $x --blender $new --fixtures $fixtures --output $candidate
python -I -B -X utf8 $x --blender $new --fixtures $fixtures --route setting --output $setting
~~~

## 验收记录

开发程序 `f153a80f210dd593eff6fedb77a7ac042289ff1e36ce5c37eac743b79417c1e4` 通过两种入口。左侧 Alt+X 的实际模拟按键和 display.xray 命令均保持会话与面集，另一视区仍为完整网格。重叠面可穿透选择，范围外面不能选入。立即复制与重绘后复制均保持会话，透显下四边形绘制的分离面删除也通过。上述结果不包含带修改器、实体阴影或其他视图着色方式。
