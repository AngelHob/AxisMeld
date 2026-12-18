# 视区物体与材质拾取验证

以 01-object-pick.patch 的两种 DRW 选择模式为边界。复用主树 tests/python/axismeld_panel_isolate_window.py 的私有桌面、实心正交双视区、重叠三面和 Artist 属性。原件处于编辑模式，选中面 0 位于前景面 1 之后，面 2 在侧面。真实 Ctrl+1 只在左边独显面 0，右边投影相同并显示完整原件。副本、编辑元素 ID、刀具与撤销不在本次范围。

- material 通过 ui.eyedropper_color 的 prop_data_path 直接指向 CompositorNodeCryptomatteV2.add。只启用 CryptoMaterial 层。eyedropper_color.cc:190–221、419–427 会按当前鼠标下三维视图调用 ED_view3d_give_material_slot_under_cursor。检查实际 entries 的编码和材质名称，避免把屏幕取色冒充槽位拾取。无需渲染。object.drop_named_material 在 object_relations.cc:3102 受物体模式限制，不适用于该场景。
- object 在私有窗口标题栏放置临时 Object 指针搜索框，通过悬停和 ui.eyedropper_id.poll() 定位入口，按原生模态流程取样。eyedropper_datablock.cc:160 走 ED_view3d_give_base_under_cursor，和 Cryptomatte 的 CryptoObject 通道不同。
- 两组都先在完整右窗验证重叠区、前景单独露出区、侧面和空白，再检查左窗独显。左窗重叠处只可取到后面，前景单独露出区和侧面应取空。再回右窗并退出左窗独显，验证两窗恢复。每个样本重新启动模态吸管，用事件队列移动和确认。检查视区范围、活动面、材料索引、原选区与几何持续不变。
- --baseline 仍启用真正面独显，仅当左窗错误拾取完整原件时才记录 reproduced，passed 始终为假。默认要求正确结果。上下文、模态入口、层不可用、控件找不到或完整视区对照失败均保留 diagnostics.jsonl、截图和失败回执，不作通过处理。

运行时指定 --blender、--fixtures 主树 tests/python、--output 每次新目录及 --case material 或 object。优先 material，独立运行 object 便于区分 UI 定位和材质层问题。


## 旧版验证与接入点

pick-material01、pick-object01 在开发版 32 分别通过完整视区对照，并确实在左窗独显时错误命中被排除的面，记录为 reproduced=true、passed=false。只为明确有编辑物体、有效面独显的 SELECT_OBJECT 和 SELECT_OBJECT_MATERIAL 启用既有过滤批次。沿用编辑网格和笼形验证。完整视区、非编辑网格及渲染继续走原生路径。
