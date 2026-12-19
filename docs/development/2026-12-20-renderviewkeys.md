# Render Result 的上一个和下一个渲染槽

Maya 2026 hotkeySetup.mel 503–504 与 namedCommandSetup.mel 使用 Ctrl+左、Ctrl+右切换 Render View 前后图像。AxisMeld 对应当前图像编辑器中已显示的 Blender Render Result。使用 image.cycle_render_slot 和 reverse，保留原生切换行为。ED_image_slot_cycle 会查找有结果的槽和最后渲染槽，找不到其他结果时可能在前两个槽之间切换。切换的是共享结果的活动槽，会影响同一结果的其他查看器和下次渲染目标，不创建图像历史、不触发渲染。原生操作浏览已有结果时也可能返回 CANCELLED，按实际槽变化消费按键，绝不重试。

行业键图 Screen 切工作区用 Ctrl+Page Up/Down，Frames 范围端点为媒体键。_template_items_animation 的 Ctrl+方向键没有装在 Image。仅在生成的 Image / IMAGE_EDITOR / WINDOW 键图末尾追加，若图像查看或共用键图已有占用则对应模板默认关闭；触发时再按合并后的用户键图让位，保留用户改键、禁用和插件。键图构造模块不导入 bpy。

仅 AxisMeld Maya 键图和 Maya 工作区，含同工作区独立编辑器；临时渲染屏幕、普通 Blender、UV、绘制、遮罩、合成查看器、文件图像均保留原逻辑。视图菜单已有两个原生渲染槽按钮。只在匹配时于原位绘制同名快捷键入口，返回 False 时仍画原来的两个原生操作。菜单和按键均在当前图像区域重新检查图像来源，避免 edit_image 上下文把调用转到别的图像。
