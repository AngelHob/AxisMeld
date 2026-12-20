# 贝塞尔切线等长锁的菜单入口

- 对应 Maya 2026 ModelingCurvesMenu.mel 405、409 行的 BezierSetAnchorEven 和 BezierSetAnchorUneven。Curves 的 Tangent Options 走同一套顶栏、热盒映射。Shift 右键手柄环保留北对齐、南自由，西锁定等长，东解除长度锁。锚点环下方列表沿用标题、分隔、对齐、自由、锁定、解除六行。
- 两个入口分别调用 curve.axismeld_lock_tangents 与 curve.axismeld_unlock_tangents，以原生 poll 为准。只面向 Maya 视区单个本地静态传统曲线的内部锚点或循环样条。两侧同为自由或同为对齐。单侧选择匹配另一侧，双侧或锚点选择取平均，后续变换保持等长；解除只清显式锁，不更改几何或手柄类型。
- 一次性匹配保留原 M3 命令 curve.even_anchor_tangents 和原生操作器。释放 Maya 身份后由 Curves 的 Bezier Handles 扩展收录。旧 bezier.even 属单次手势内部路由，不复用它触发持久锁。新路由为 bezier.lock 与 bezier.unlock。已有工具架若保存旧 Maya 行 ID，需由集成层为新入口分配独立键，并保留旧键指向一次性匹配和历史自由手柄。
- 覆盖清单重建时仅替换这两个动作的命令与菜单路径，清除旧的一次性匹配和误判为自由手柄的对应。保留原生操作清单及历史缺口记录。
