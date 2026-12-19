# 物体模式复用四边形绘制与多切割快捷键

Maya 2026 startup/hotkeySetup.mel 第 353–354 行将 Ctrl 加大写 Q、X 分别绑定 QuadDrawTool、MultiCutTool。现有 modeling_mesh 的 tool.mesh_poly_build 与 tool.mesh_knife 已在 Mesh 有相同默认键，底层 Industry Compatible 的物体模式无对应固定组合。Blender 其他模式存在 Ctrl+Shift+X，保留其原行为。

仅扩展 keymap.command_targets 和 command_operator。用现有原命令的有效配置向 Object Mode 末尾追加条件键，保留原注册表和 Mesh 调用，不把附加域加入 local_owned。禁用或鼠标绑定不派生物体快捷键。用户在配置中改键后由同一生成流程重建两域。运行时要求 Mesh 原命令和 Object Mode 派生项同时具备相同的精确按下事件，原生编辑单独改动造成不一致时不再执行旧键。遇有效冲突键、插件、模态或非 Maya 编辑环境让行。

只在真实三维窗口调用 adapter.run。已有完整可编辑网格选择交给 tool.object_mesh_poly_build 或 tool.object_mesh_knife；仅绘制在空选尝试 tool.empty_poly_build，由它复核整个视图层，隐藏选中、混合选择和无效目标都不能触发创建。保留原操作的撤销和回滚。快捷键反查显示原命令，沿用 mask_return.classes 注册，不新增命令、按钮、热盒或工具架路径。
