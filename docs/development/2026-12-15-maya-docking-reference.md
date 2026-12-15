# 停靠参考和 Blender 编辑器生命周期

对应 [M2 设计](2026-12-15-docking.md) 和 [Maya 2026.2 实测](../compatibility/2026-12-15-docking-maya.md)。后者区分鼠标事件、命令结果和参考文档。

- 单击活动页保留整个组的入口，收起后仍可选中另一页。页签方向随组保存。绘制、预留区域和命中必须共用矩形，避免在窄时间轴上遮住标题栏或把悬空区域认作标签。
- Maya 的复制菜单会产生两个同名大纲视图。Blender 的 `ScrArea.spacedata` 支持同类型的多个 `SpaceLink`，但原生按编辑器类型切换会复用历史项，同类型时还可能直接返回。切页必须指定实例，禁止以类型或者本地化标签作唯一标识。
- [区域归属和复制释放](../../source/blender/blenkernel/intern/screen.cc) 遵循同一个规则。活动项的区域由 `ScrArea.regionbase` 管理，其余实例用各自的 `SpaceLink.regionbase`。切换应复用 [编辑器退出和初始化](../../source/blender/editors/screen/area.cc)。滚动位置、视角和面板数据跟着原实例，复制才使用编辑器的复制回调。迁移完毕后关闭空区域，避免在区域合并后继续访问旧指针。
- 保持活动实例在链头，另记可见顺序。常规历史和临时编辑器不进入组。选择、重排、关闭、合并后均要校验实例和次序，不能用 `len(area.spaces)` 代替页签数。无页签的旧文件仍应以单页工作。
- 右侧分类在独立区域中可只显示一个面板。该区域没有分类按钮时，RNA 的 `active_panel_category` 可能返回 `UNSUPPORTED`。[持续验收](../../tests/python/axismeld_docking_events.py) 观察实际面板绘制回调，并检查文件重开后的指定面板和区域归属。
