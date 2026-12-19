# Mesh Tools · 绘制减面权重

Maya 2026 的 startup/PolygonsBuildToolsMenu.mel 与 defaultRunTimeCommands.mel 通过 others/polyLaunchPaintReduceTool.mel 以已有 polyReduce.vertexWeights 为绘制目标，选项另开工具属性。AxisMeld 对应 PaintReduceWeightsTool 和 PaintReduceWeightsToolOptions，共用一次确认。多个候选不按列表顺序猜测。

## 原生范围

- 仅物体模式当前视区唯一选中、可编辑、非共享的本地静态网格。仅一个启用的 Decimate，模式 Collapse，面数大于 3、比例小于 1、顶点组系数大于 0，必须已有精确同名可写组。拒绝其他堆栈、锁定、隐藏组件、绘制遮罩、镜像与多组联动。不改原工具配置。
- MOD_decimate.cc 和 bmesh_decimate_collapse.cc 使用有效权重影响边折叠代价，零值保护相邻边。反相时有效权重为 1 − w。确认框列出物体、修改器、目标组、权重方向，提示同组的其他引用也会受到手动笔触影响。
- mesh_data_update.cc 对权重绘制要求原始映射，Decimate 不提供。进入 Weight Paint 画原网格，返回物体模式查看减面效果。不开启实时拓扑预览，不创建、应用或改写修改器、顶点组、笔刷或笔触。
- 保留来源视区和目标身份，提交重新读取。仅激活目标组并调用 paint.weight_paint_toggle，选项最后显示现有 Tool Settings。若未取得有效笔刷或面板，退出本次进入的模式并恢复活动组，异常回滚未完成则保留撤销。取消确认无写入。原生后续笔触自行撤销。

### 默认归一化与组保护

实窗默认打开了自动归一化。Blender 的 `object_deform.cc` 只向有效映射写入骨架中的变形骨，`paint_weight.cc` 对普通笔触还要求当前组在这张映射里。这里和[绘制数据传递权重](2026-12-19-transfer-weight-paint.md)都只接受无父级、单个非骨架修改器的静态物体，排除了真实和虚拟的骨架变形组。默认同时开启的多组绘制仅在 `BKE_object_defgroup_selected_get` 查到多个选中姿势骨时联动。这两个开关在此类无骨架物体上均不触发联动。保留其值，继续拒绝实际多组联动、相对锁定、组限制和目标组锁。若未来允许骨架或父级，必须重新核对有效组。

待验正反相及组切换、原生首次笔刷加载、工具面板锁定、过期来源和隐藏组保护、进入失败回滚及退出后权重效果。
