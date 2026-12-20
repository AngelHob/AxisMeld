# 视区关系目标快照

## 依据和范围

现有 display_targets.target_objects 按当前依赖关系收集对象。IK_TARGET 是 IK 目标，BONE_CONTROL 是受支持约束的骨骼控制空物体，TEXTURE_CONTROL 是材质纹理坐标控制空物体。这些对象跨越 Blender 类型，不能靠原生类型遮罩精确识别。沿用 view3d_axismeld_views.cc 的 ViewCache、相机过滤的原始对象 session_uid 和 DRWContext 每次绘制接收过滤数据的方式，无需第三方或改造依赖图。

只对 Maya 布局和预设下的物体模式实体/线框生效。菜单明确为“按当前关系捕获”，后续关系变化由用户重新捕获。不会修改物体、已选项、模拟或工程，不能强制显示已被其它规则排除的对象。

## 捕获与生存期

- SpaceView3D.axismeld_set_targets(mask, ik, bones, textures, playblast=False) 按 1、2、4 三个位指定隐藏组。Python 在设置动作时收集并限制到当前视层。三串为规范正整数 UID 以半角逗号隔开，每串最多 1048576 字节，空串表示空组，未启用组必须空。传零与三个空串直接复位。一次遍历当前视层验证存在性和类型，全部通过后才替换整份名单。跨组重复只计一个物体。关系语义由现有 Python 解析。
- axismeld_target_state(playblast=False) 和 axismeld_target_revision(playblast=False) 仅查当前场景和视层匹配的快照。普通视图与单独拍屏各一份。版本从 1 到 INT_MAX，清空为 0。版本只用于确认期间的变更检测。
- 不可变名单仅持有数值和名称。当前视层地址仅作身份比较，另验视层名，重命名后需重新捕获。视图复制不继承，原视区四视重建保留，切场景和视层不套用。ND_UNDO、ND_FILEREAD 用代际使非活动空间的旧缓存也失效，活动视区仍按原缓存路径清理。失效值由替换或视区释放回收。

## 读取与分工

ED_axismeld_view_targets.hh 提供 ED_view3d_axismeld_targets(view, scene, layer, playblast)，主线程传原始场景与视层，调用方核对 Maya 窗口、显示和模式。绘制上下文或拍屏任务在入口持有 shared_ptr<const AxisMeldViewTargets>，并行同步仅查询只读 hidden 集合。离屏副本只借用任务持有的快照，禁止从后台读活动窗口或解引用复制的历史缓存。普通绘制不扫描关系或重建集合。

CPU 沿用相机过滤覆盖的拾取、手柄和右键目标检查，先查独立名单，再走既有相机规则。另提供 axismeld_target_hidden(object) 用于自由视图的上下文目标。仅针对直接原件和对应求值物体，保留现有实例与其它过滤逻辑。绘制、拍屏持有、菜单捕获和 Python 操作范围由对应模块接入。
