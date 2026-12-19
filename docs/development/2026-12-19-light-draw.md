# R66 当前视区使用选定灯光

作用范围为 DRW_draw_view 中当前 Maya 窗口的 3D WINDOW，材质预览及 EEVEE 渲染预览。ED_view3d_axismeld_selected_lights 检查键位、该模式的视区开关和原生场景灯设置。最终显示仍受现有视区、场景和 EEVEE 可见性影响。无选中灯时没有直接场景灯贡献，环境、发光材质、探头和已烘焙间接光不变。蜡笔等独立引擎照明保持原样。

- draw_context.cc 只在 3D 绘制的现有对象同步循环中传入要跳过的具体 EEVEE 实例。仅直接、有 BASE_SELECTED 的灯具保留该引擎同步。实例化的灯会继承实例宿主的 base_flag，不能据此认为灯本身选中。其它引擎仍收到灯，物体可见性、拾取、手柄、缓存提取及相机过滤不改。每次绘制只求一次有效开关，不扫描列表。
- eevee_light.cc 中 LightModule::end_sync 原本就移除未同步的灯。选择变化沿用 ID_RECALC_SELECT / VIEW_LAYER_EVAL、ND_OB_SELECT 重绘及 Instance::init 的 depsgraph 更新计数重采样。只切视区选项可能只发生重绘，RenderEngineType.view_update 为空。因此在 EEVEE 的 DrawEngine::Pointer 包装上保存上次实际布尔值，在原生 begin_sync 后、end_sync 前发生切换时调用已有 sampling.reset()。不重建实例，不触发场景刷新，不改渲染或采样算法。
- 离屏模式为 VIEWPORT_RENDER 或 VIEWPORT_XR，使用独立或临时 GPUViewport。拍屏和 Python GPUOffScreen 各自持有 viewport，缩略图传空并新建。它们不进入同步开关，也不改变交互实例状态。最终渲染、光照烘焙、Cycles 渲染预览和非 3D 窗口走原路。

待验两视区分别切换、同一灯切换选择及撤销、零选、实例与普通灯、保留线框拾取、切回普通布局、已收敛画面上切换、场景灯开关、拍屏与最终渲染隔离。
