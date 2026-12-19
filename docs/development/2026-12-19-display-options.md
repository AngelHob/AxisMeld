# Display · Grid 与 Heads Up Display > Poly Count 选项

Maya 2026 startup/buildDisplayMenu.mel 中 GridOptions 调用 performGridOptions，Poly Count 的方块直接执行 performPolyCountOptions 1，没有独立 RTC。others/performPolyCountOptions.mel 以 smpPolyCount 区分控制笼与平滑预览。AxisMeld 正文 display.grid 和 display.hud_poly_count 继续分别切换 show_floor 和 show_stats。

Show → Viewport → Grid 的选项格按独立行 ID、空正文 RTC 和 GridOptions 绑定到相同设置。这里沿用单独的视口开关命令。

两个选项共用 axismeld.display_options 的临时原生 RNA 弹层。依据 menubar_runtime 的窗口、屏幕、场景、视层、区域令牌及源 SpaceView3D 身份访问原视区，失效不另找视区。打开时不更改显示状态，控件点击后即时生效，关闭不撤销已完成的显示调整。四分视图按空间共享。总叠加关闭时提示，绝不暗中打开。

- display.grid.options 对应 GridOptions。参照 space_view3d.py 叠加层的地面、正交网格、间距比例、细分和三轴。启用场景单位时细分由单位控制。没有独立 Maya 网格尺寸、颜色或标签位置。
- display.hud_poly_count.options 绑定 maya.common.display.heads_up_display.poly_count.options。Blender 视区统计的来源固定，弹层只直接开关该视图统计，并在打开时一次性比较活动可见 Mesh 自身和 evaluated object.data 的点、边、面与三角数。三角数由总面角数减两倍面数取得，不生成三角缓存。包括隐藏元素，不展开实例，求值结果可能包含任意修改器。编辑模式仅列当前 BMesh 点边面总数，其他模式或无可用求值数据时明确降级。快照只存文字和数字，不持有网格或求值对象。无需创建覆盖绘制、修改预览等级或改变原生 HUD 统计来源。

待验分区与四视图、切换工作区、正交与场景单位、关闭叠加、非网格、编辑中、细分和纯实例输出。开发阶段不运行验证。
