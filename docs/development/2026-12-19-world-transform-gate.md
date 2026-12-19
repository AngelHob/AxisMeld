# 世界对称的变换入口

在 transformops_data 创建 TransInfo 时、初次 initTransform 前锁存 View3D.runtime.axismeld_world_mirror_axis()。范围是 Maya 键图与布局、3D 视窗 WINDOW、编辑网格、builtin.move / rotate / scale 对应的 translate / rotate 或 trackball / resize。工具原生键图、transform_gizmo_3d.cc 的手柄及已选轴的中键调用均显式传 release_confirm。仅接原生 WM 鼠标按压或拖动，排除脚本持有报告的调用、指定数值、光标/纹理等变换、宏、Shift 挤出、滑移和普通 EXEC。临时轴为 0 时原逻辑照旧。普通键盘 G/R/S 不在范围。

启动后由网格转换模块决定配对、比例编辑、自动合并、T_NO_MIRROR 和局部视图是否允许；无选择提前提示，配对失败依原 data_len_all 为 0 清理并取消，不再尝试局部镜像。仅已锁存的手势限制模式重用，模态键图和事件处理均排除滑移及旋转法线。平移、旋转、轨迹球、缩放之间切换继续使用同一组初始配对。Esc、工具交接与普通确认沿用原始变换生命周期。

确认时在最终操作器上写入隐藏 SKIP_SAVE 标记，只用于拒绝参数重放。四个操作器采用相同定义，模式变更替换操作器后仍可标记。新调用不会从上次设置继承，脚本指定该标记也不能启用世界轴。标记会隐藏调整面板字段并阻止 F9 或重复命令的参数执行，因为重放缺少当时的可信配对、矩阵与来源。ed_undo.cc 的参数调整若执行取消，会还原已撤销的步骤。正常撤销、重做沿用编辑网格几何快照。无网格或偏好写入。

TransInfo 由 MEM_new_zeroed 或聚合零初始化创建，轴字段不添加成员初始化器，以保持 Blender 要求的平凡构造。View3D_Runtime 通过 axismeld_world_mirror_axis() 访问原有运行时字节的两个空闲位。

待集中体验时关注偏离物体原点的单侧拖动、中键轴、双选与无配对、取消、模式切换、重复与几何重做，以及关闭覆盖后局部多轴和普通脚本行为。
