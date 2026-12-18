# 热盒控制中的菜单行

Maya 2026 的 HotboxControlsMenu.mel 158–225 对五个专业菜单集提供 Show/Hide 和 Only。Only 另调用 setMenuMode。Show All 和 Hide All 调用 hotBox -a，公共行、面板行分别使用 -ct 和 -pt。HotboxMenus.mel 223–237 分支恢复全显或各行，未直接说明 Only、隐藏全部是否必须连同公共和面板行一起清空。AxisMeld 仅切换热盒内五个专业行，不切换顶部主菜单集，公共、面板保持独立。保留中央区域、Controls、Recent、鼠标映射与现有热盒样式。

## 数据与交互

沿用 schema_version 1 的 rows 数组。合法顺序固定为 common、pane、modeling、rigging、animation、fx、rendering。缺省仍为前三项，已有空列表和合法子集保留，不补齐新行。重复、乱序、未知行仍拒绝。Studio、User 和 Session 的覆盖、用户差量保存与损坏文件保护沿用原路径。一次组合动作只提交一个 rows 新值，不连续写五次。

- row.common、row.pane 只允许 toggle。
- row.modeling、row.rigging、row.animation、row.fx、row.rendering 允许 toggle 和 only。前者只切本行，后者用目标行替换五个专业行。
- row.sets 只允许 all 和 none。分别加入和移除五个专业行。
- 原菜单 ID 和顺序均保留。建模开关仍为 center.controls.rows.modeling，其余四个为 center.controls.<域>.toggle。Only 仍为 center.controls.<域>.only。全显隐为 center.controls.show_all 和 center.controls.hide_all。仅 toggle 显示勾选。
- 首选项保留三个原开关，增加四个专业行开关。公共与面板一行，专业开关分列，不增加第二组 Only 和全显隐按钮。设置在下次打开热盒时生效。

## 集成边界

本批只提供 Controls 节点、设置值域及提交和偏好界面。实际菜单树、原生设置白名单、勾选与行布局另行整合。集中阶段待验旧三行、已隐藏公共行时的 Only 和全显隐、四个新行的双向同步、空行时中央仍可访问、文件和会话分层。开发阶段不执行验证。
