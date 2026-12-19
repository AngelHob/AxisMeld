# 绘制会话返回选择和变换工具

只有由 AxisMeld 物体命令进入、仍属于原窗口和对象的空闲会话才可返回。操作器 axismeld.return_tool 的 poll 和 invoke 负责会话及忙碌状态。invoke 在任何改动前调用 paint_return_keys.accepts(context, event, self.command)，不接受时返回 PASS_THROUGH，让本次事件继续匹配，不重放按键。工具栏调用可独立检查会话，不伪造键盘事件。

键图只在生成 Maya 预设时为现有 Sculpt、Vertex Paint、Weight Paint 三张普通窗口键图加入候选。命令为 tool.select、transform.move、transform.rotate、transform.scale。跟随已解析的配置层键盘 PRESS，禁用、鼠标、Space 不派生。候选插在确切的原生工具之前，没有重合则追加。保留雕刻 Q 框遮罩、顶点绘制 Q 框选以及雕刻和权重绘制的变换入口。权重绘制先于 Pose，单独检查 Pose 冲突，不往 Pose 添加条目。

调用时只读取当前合并键图和预设。要求原物体命令及本模式候选仍精确匹配，预设原生后备也未删除、禁用或改动。新增用户或插件的同键、其他绘制动作、通配和前缀冲突均退让。仅改 Blender 键图不会自动创建另一张键图中的对应键，旧绑定失效后由原生处理。直接进入 Blender 模式、鼠标笔画、其他绘制类型、非 Maya 布局和按键重复不接管。无后台监听、用户键图写入、附加配置或跨会话 RNA 引用。

集中验收覆盖三模式会话与直接进入对照、权重绘制叠加姿态、配置换键、单独禁用原生或物体命令、插件冲突、笔画中按键与退出后再进入。
