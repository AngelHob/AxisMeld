# Generate 菜单中的蜡笔绘制

Maya 2026 的 defaultRunTimeCommands.mel 19290–19338 将绘制、进入工具并打开设置、获取笔刷、模板设置与重置分开。此处只接 Blender 原生蜡笔，标签明确，不模拟 Paint Effects 的程序化笔触。

* paint_effects_tool 要求已选活动的可见本地蜡笔、独立可编辑数据和未锁定的可见活动图层。仅允许物体模式或蜡笔绘制模式。进入原生绘制时 Blender 初始化调色板与笔刷，并可能转换已有的组件选择域。沿用当前 Draw 笔刷，必要时切至 builtin.brush，仍非 Draw 时使用内置 Pencil。必须同时核对工具与笔刷类型。失败时尽量恢复原绘制工具并退出本次进入的绘制模式。保留原生模式选择器退出，工具键见[绘画会话交接](2026-12-19-pencil-return-keys.md)。
* paint_effects_tool.options 同时打开 Blender 工具头已有的高级绘制面板，包括间距、平滑、角度、硬度。get_brush 调用 VIEW3D_AST_brush_gpencil_paint 的原生资产弹层。template_brush_settings 复用 brush_basic_grease_pencil_paint_settings 调整当前实际笔刷及统一设置，保留工具自身的差异，不引入图层重命名或删除。后两项仅在蜡笔绘制模式开放。
* reset_template_brush 保留灰项。brush_asset_ops.cc 的 BRUSH_OT_asset_revert 没有撤销标记，原生读取失败时也会删除原笔刷并回退到默认。它还排除了当前文件里的笔刷。
* 模块不创建、清空或改名物体，不修改笔画、图层或材质。首次切换使用原生绘制模式的初始化规则。由菜单层完成释放及来源身份复核，入口只在原 3D WINDOW 执行。原生笔刷参数修改直接生效。
