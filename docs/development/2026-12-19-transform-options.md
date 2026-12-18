# Modify 冻结与重置选项

Maya 2026 startup/performFreezeTransformations.mel 与 performResetTransformations.mel 都以平移、旋转、缩放三项全选为初始值。仅实现这三组。没有关节方向、Maya 法线策略或持久偏好。原有 transform.apply_all 和 transform.reset_all 继续使用自己的默认行为。

在 maya_options 的 common.modify 解析器核对正文、选项行及两个 RTC 后，将 transform.apply_all.options 与 transform.reset_all.options 登记为独立、不可重放的确认框。现有 W/E/R 设置继续由 transform_option 解析。弹窗不实时修改，取消或全部不选不写入。

对象模式下支持当前视区可见、独立且本地可编辑的静态网格，可多选。保守排除层级、实例、外部引用、其他场景、共享、变形栈、动画、驱动、约束、锁定、物理、增量变换和非正缩放。要求有全局撤销，未开启自动插帧、仅原点或动画播放。不在菜单绘制时遍历整个文件。只在打开与确认时复核用户关系和完整选区、视区、活动项、对象与数据身份、名称、变换和操作类型。任何一项不满足则拒绝整批。

冻结调用一次 Blender object.transform_apply，拒绝自定义法线，禁用数据拆分。提醒局部坐标、原点和依赖 Generated/Object 的材质可能变化。重置按 m3_match 的本地通道规则只写选中的通道组，按对象旋转表达恢复单位旋转，异常时按原字段值逆序恢复。外层统一提供一次撤销。

待验冻结各组组合与非均匀缩放、重置不同旋转表达、选择变化和跨窗口确认、取消、混合不合格目标、正文与 W/E/R 选项保持、撤销。未做运行验证。
