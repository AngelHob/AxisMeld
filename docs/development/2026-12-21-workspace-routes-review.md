# 工作区建模菜单去向复核

2026-12-21。原始捕获保留 43 个根。现行菜单去除 Flow，保留 42 个根，Generate 仅在目录中留档。全树 17 个原始正文 ID 不再直接出现，分为退役服务 6 个、重复立体菜单 6 个、已合并别名 3 个、使用独立 ID 的切线锁定与解锁 2 个。校验每个例外及替代目标，保留原始捕获和人工结果。

建模七根仍有 231 个正文和 161 个独立选项。切线两行通过原始路径、Maya 命令与当前命令一起核对，禁止借用旧工具架的单次匹配。Edit Mesh 的扩展从 37 项增至 45 项，包含转入 Mesh Tools → Curve Projection 的 Knife Project。原生放置引用沿用 162 项。

清单区分兼容视窗的静态目录与 Maya 面板的条件入口。菜单绘制仅允许 OPTION_COMMANDS 中的独立选项。兼容目录有 150 个已绑定选项，保留 18 个 UV 正文和 11 个 UV 选项占位。Maya 键位、Maya 主布局、非兼容界面、已注册 UV 字段及有效来源视窗下，viewport.draw_item 接管这些位置。按工具区分预览、表面笔刷、一般命令和仅设置参数，不能从热盒直接推断。顶部主菜单隐藏、菜单集改变和原生 Window 入口分开说明。仅更新当前 JSON，不改历史验收记录。

与原清单对比，392 项的来源 ID、路径、Maya 命令和类型逐项相同。原有绑定中 11 行更改命令，旧命令 ID 在当前菜单树仍可找到。其中 tool.mesh_poly_build 已指向 Quad Draw，原生 Poly Build 仍从附加多边形设置进入。162 条原生放置引用的来源声明、属性、模式和调用条件未变，原生边折痕操作从两条 Maya 工具行改为匹配独立的 menubar.command.mesh.interactive_crease_edges。

`python -B tools/axismeld/quickcheck.py --only axismeld_workspace_menu_catalog_test` 通过 14 项。`python -B tools/utils/axismeld_workspace_menu_routes.py --check` 核验当前清单。未运行真实窗口或人工菜单操作。
