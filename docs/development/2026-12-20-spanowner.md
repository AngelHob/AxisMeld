# R506 · 独显、浮窗和多网格中的 Shift 双击

[原定向选择](2026-12-19-directed-double-click.md)复用 `mesh.loop_select` 和编辑网格历史。放开单网格与主窗口的限制，保留原手势、选择约束优先级和原生循环选择。

- 首击记录交互视窗中原活动编辑物体及数据的会话编号。多网格只使用首击前后仍是同一活动物体、同一数据且拾取基对象相符的历史尾两项。点到另一个物体时不借用该物体上次留下的起点。编号不存入工程，不持有编辑元素的指针。
- 普通与透显拾取都由 Blender 给出基对象索引。只扩展命中的网格，不清除其他物体上的选择。局部视图只看可见的编辑物体，弹出和最大化的 Maya 视窗沿用同一入口。
- 组件独显继续按单物体设计工作。先取得当前有效掩码并更新局部索引，用[方向规划](2026-12-20-spanmask.md)判定可达范围。只沿当前可见的路径更新，再用同一个过滤器同步域。找不到路径时保留 Blender 已有的受限循环选择和取消规则。
- 不改变普通双击、Ctrl 减选、Alt 并排边、其它编辑器与独立 Blender 布局。Maya 的[点](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-C8C48B82-85C3-427E-8CE5-E99942FACE0D)、[边](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-EB713BC6-3402-4BE6-8475-BB9FF53439AA)、[面](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-5F653F7D-DF69-4277-A423-2BE46DC1A5E8)提供方向与区间手势参考。多编辑网格和掩码归属沿用 Blender 数据模型。
