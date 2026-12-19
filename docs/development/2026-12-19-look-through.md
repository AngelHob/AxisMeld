# 面板 → 从选定对象观察

本机 Maya 2026 的 lookThroughSelected.mel 使用 lookThroughModelPanelClipped，后者调用 lookThru -nc/-fc。[Autodesk lookThru](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/CommandsPython/lookThru.html) 将新观察的裁剪参数与已有摄影机属性分开。Blender view3d.object_as_camera 允许在当前视口把活动物体作为观察来源。BKE_camera_params_from_view3d 使用视口裁剪，已有摄影机会在 BKE_camera_params_from_object 改用自己的范围。复用这条行为，不改 Blender 投影或渲染逻辑。

- 单选已有摄影机继续按原实现切换本地视图，不改变渲染摄影机或摄影机数据。新增物体、灯光与空物体，使用其局部负 Z 方向，不改变对象变换、不新增摄影机。必须是可见、非奇异变换、单个未锁定视图下的活动项。局部视图、四分视图和 XR 不扩展。正文不改裁剪。
- 仅非摄影机支持近远选项格。不新建隐形摄影机。参数沿用当前 Blender 视口的裁剪范围，先显示当前值，直接说明变动也保留到此视口后续的自由透视；既有摄影机与其他视口不变。原有自由透视裁剪菜单保留。用户取消不写值。仅在选中项、输入视口、显示范围与来源窗口一致时确认。切换失败恢复视口参数。
- 视口菜单与空格热盒使用同一挑选逻辑。热盒参数仅允许固定的 Look Through Selected 子行。正常松键后执行，保持默认渲染摄影机不变。早期只允许摄影机的限制仅在这一行扩展。

后置检查单视图、摄影机与灯光、普通物体与空物体、反向/非数裁剪、换目标、关闭弹层、锁定视图、本地摄影机及跨窗渲染摄影机一致性。
