# Mesh Tools · 绘制数据传递权重（颜色属性）

Maya 2026 的 defaultRunTimeCommands.mel、PolygonsBuildToolsMenu.mel 与 artAttrCallback.mel 指向 transferAttributes.weights。主行 PaintTransferAttributes 激活权重绘制，选项格为带工具属性的 MEL 调用，原始目录没有独立选项 RTC。此处只画传递效果的影响范围。保留 Mesh 菜单原有的一次性颜色传递。

Blender 5.4 的 MOD_datatransfer.cc 将目标顶点组、反相标志和混合系数传入 BKE_object_data_transfer_ex。data_transfer.cc 将组权重投到点或面角，customdata.cc 在 Replace 颜色混合中使用有效权重乘以混合系数。修改器不创建缺失的目标层。只接受一个启用的 Data Transfer，单独传递点或面角颜色、源域一个颜色层、全部源层按名称匹配已有同域同类型目标层。支持原生最近匹配和逐索引拓扑匹配，后者复用 transfer_attributes 的完整拓扑签名。排除射线、距离筛选、混合数据和顶点组传递。未启用颜色传递时明确提示。

物体模式只选目标。源和目标为本地静态网格，不接受源堆栈、目标共享数据、隐藏组件、镜像、选择遮罩、组锁或多组联动。打开和确认时核对视图、源、目标、修改器、颜色层及组身份。列表不遍历拓扑。确认框列出实际绘制的组及权重方向，提示其他使用同一组的功能也会受后续笔触影响。

复用 paint_reduce_weights 的原生切换、工具页、恢复与 paint_return 会话。没有自动笔触，不新建或应用修改器、颜色层或组，不改绘制配置。两个入口共用[单组保护条件](2026-12-19-paint-reduce-weights.md)，对没有骨架的目标保留默认的自动归一化和多组绘制开关。确认后由用户在原生权重绘制模式落笔，返回物体模式查看颜色传递效果。选项格额外显示原生工具设置。
