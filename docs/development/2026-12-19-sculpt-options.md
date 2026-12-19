# Mesh Tools 雕刻笔刷选项格

Maya 2026 的 defaultRunTimeCommands.mel 10471–10809 分别执行 SetMesh…Tool 和 toolPropertyWindow。沿用原生雕刻笔刷与 sculpt-followup 的资产映射。顶栏和热盒按同一行 ID、主命令、选项 ID 与 ShowMesh…ToolOptions 四项配对，仅给 BRUSHES 的 14 项增加 .options。主行仍只选笔刷，选项格独立分派，不扩展全局建模模式。

1. 沿用 modeling_adapter 对主行的检查，限原来源视区中已经处于雕刻模式的可见可编辑活动网格。通过 property_navigation.menu_panel 预检 Tool 页。未启用 Maya 布局、工具页已拆出、锁定时不能展开等情况在激活前拒绝。
2. 已持有正确笔刷时不重复加载。其余复用主行的 brush.asset_activate 和完整 Essentials 引用比对，区分同属 PLANE 的三支笔刷。失败不打开其他笔刷的设置。
3. 参照 modeling_tool_settings 只显示右侧 Tool 页。Blender 5.4 的 VIEW3D_PT_tools_brush_settings 读取当前工具的原生笔刷，保留用户折叠状态、统一参数和原侧栏返回页。若页签在激活后已不可打开，明确提示笔刷已激活，不再次切换。

无模式切换、自动落笔、参数写入、场景撤销步或重复执行。菜单保留原生适配名称。实际显示项由 Blender 笔刷能力决定，未映射的 Spray、Repeat、Imprint 和 Amplify 不开放选项。
