# 编辑控制点的全选和扩缩

Maya 2026 startup/hotkeySetup.mel 第 63、300–303 行和 startup/buildSelectMenu.mel 第 40、285–311 行给出全选和扩缩。others/MTprocs.mel 第 380、403 行包含 CV 与晶格点，others/PolySelectTraverse.mel 第 58–72 行对 CV 调用 nurbsSelect。Ctrl+Shift+A 适用于曲线、曲面、晶格。Shift+句号和 Shift+逗号仅扩展到传统曲线、曲面。遍历遵从 Blender 控制点拓扑。保持反选、晶格扩缩、方向键和 Ctrl+A 原行为。

继承 R72 _ConditionalKey 的主视区、Maya 布局和键图、当前编辑物体、空闲窗口及按下事件约束。新增一个允许固定三条命令的补充操作器。沿用主配置的键和禁用状态，热键查看器按真实属性反查。独立补充键不扩大主配置的冲突范围。插件和合并键图中的其他占用优先。全选和扩缩均交给 adapter 原生操作，原生选择拥有撤销，菜单共用同一范围。

Industry Compatible 的 Curve 和 Lattice 键图在 industry_compatible_data.py 第 2671、3258 行把 Ctrl+Shift+A 用于取消选择。只有全选遇到该唯一原样 DESELECT 才可插在它前面，保留后备项。触发时仅豁免原样未定制的该项，禁用、编辑或另有冲突时放行。Maya 主配置改键后旧键回原生。清空选择仍有 Alt+D、右键和菜单。
