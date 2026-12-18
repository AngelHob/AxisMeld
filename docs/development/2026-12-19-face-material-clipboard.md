# Mesh → Clipboard Actions 的面材质子集

本机 Maya 2026 scripts/startup/defaultRunTimeCommands.mel 的 PolygonCopy、PolygonPaste、PolygonClearClipboard 调用 performPolyCopyPaste 0 1/2/3。performPolyCopyPaste.mel 调用 polyClipboard，属性包括 shader、颜色与贴图坐标。只接 shader 对应的面材质。顶栏、热盒和操作器中英文字样均明确标示面材质。选项框暂留灰，其他属性渠道保持原状。

Blender 的 view3d.copybuffer 和 pastebuffer 操作物体，mesh.normals_tools 另有法线剪贴板。这里不调用这些入口，也不写系统剪贴板、文件或场景私有属性。复制一个可见选中面，内存仅记非空 Material 的 session_uid。重命名仍可识别，重开文件或注销清空。复制失败保留原内容。清除只释放这一个编号。物体复制和 Ctrl+D 的键图不变。

粘贴到一个或多个可见选中面。须在目标网格已有且只有一个槽引用同一实际材质，不创建新槽，不按名称匹配。使用 render_shading.cc 的 object.material_slot_assign，临时切换活动槽，结束后恢复。该原生操作遍历编辑对象的全部选中面，因此限定单个本地可编辑、单用户网格、纯面选择、无局部视图，拒绝隐藏残选。粘贴单次撤销，复制和清除不进工程撤销栈。无目标、全部已匹配、数据失效时不执行，不触发自动重放。

待验。未保存场景的复制与清除不改工程，粘贴撤销重做只影响选中面的材质索引。验证跨物体同材质、重命名、重复槽、空槽、仅同名重建、多物体、隐藏残选、独显、切文件和原活动槽。验证中英文顶栏、热盒、独立系统和物体剪贴板、Ctrl+D。公共许可表及覆盖率交集成阶段，验收全部后置。
