# Mesh Tools 的原生雕刻笔刷

仅将 menubar_reference.py 中 maya.modeling.mesh_tools.sculpting_tools 下七个精确叶项接到原生笔刷。保留原有键位、选项框和菜单结构。不要扩大 modeling_adapter.MODES，单独在来源视窗的 VIEW_3D / WINDOW、SCULPT、活动可编辑可见网格分派。未进入雕刻时提示先切换到雕刻模式。sculpt_ops.cc:347–405 显示进入模式可能初始化面组并恢复动态拓扑，选择笔刷不应隐式触发这些操作。

| 菜单键尾 | Essentials 资产名 | RNA 类型 |
|---|---|---|
| sculpt_tool | Draw | DRAW |
| smooth_tool | Smooth | SMOOTH |
| grab_tool | Grab | GRAB |
| pinch_tool | Pinch/Magnify | PINCH |
| flatten_tool | Flatten/Contrast | PLANE |
| scrape_tool | Scrape/Fill | PLANE |
| fill_tool | Fill/Deepen | PLANE |

本机 bin/Release/5.3 与 groups-20261217/native03/5.4 下 datafiles/assets/brushes/essentials_brushes-mesh_sculpt.blend 均为 SHA256 f8b15126658f5a4ac455b0826a7eeae026576ed7c2ac45562d8880383fbf03bf。静态读取资产名及 sculpt_brush_type，结合 blender_default.py:5481–5509 和 paint.cc:799–815 采用 ESSENTIALS 相对路径，保留名称内的斜线。三个 PLANE 必须分别验证完整资产引用。Smear 属颜色绘制（mesh/sculpt.cc:3688），Smear Multires Displacement 限多级细分，Nudge 不保证同义。Relax Slide、Inflate/Deflate、Mask 等近似工具及其余未确认项均保持原状。

调用者通过 modeling_adapter.run 在原生来源视窗执行已注册命令。brush.asset_activate 禁用来回切换，由 wm_toolsystem.cc:301–340 处理原生工具和画刷绑定，不改用户刷子参数或直接写网格。brush_asset_ops.cc:57–143 在模式不符时仍可能返回 FINISHED，故返回前核对当前工具、画刷类型和资产引用。若资源库尚未就绪，保留原生错误或取消，交互层可提示稍后重试。没有自行加载外部库、延时重试或回滚原生资产缓存。

实窗切换七支内置笔刷，活动工具、资源身份与按钮状态一致。检查热盒快照及填充笔刷的主菜单状态，网格坐标未变。未测自定义缺失资产。
