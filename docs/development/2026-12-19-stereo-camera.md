# 2026-12-19 创建 Blender 立体摄影机

Maya 2026 的 startup/ModCreateMenu.mel 调用 stereoCameraMenus.buildCreateMenu。maya/app/stereo/stereoCameraMenus.py 的 gatherCreateMenuUILabels 把普通立体机架与多机架模板分开。Create > Cameras > Stereo Camera 和 Panels > Stereo > Create Stereo Camera 共用 create.stereo_camera。本次仅创建一个 Blender 原生透视摄影机，双眼来自 Camera.stereo，不创建左右对象、机架或多机架模板，不自动切换观察或输出。

依照 properties_data_camera.py 的立体面板条件，仅在项目已启用多视图并使用 STEREO_3D 时可用。不改变输出设置、左右眼启用状态、活动槽、场景或视区摄影机。根据 DNA_camera_types.h、rna_camera.cc 与 blenkernel/intern/camera.cc 设置焦距、双眼间距、中心或左右眼枢轴和离轴、平行或内倾会聚；平行时不写会聚距离。保留普通透视，不启用球面立体。

复用 create_camera 的物体模式、可见可写本地活动集合及相机过滤条件和来源令牌，排除局部视图和局部集合。仅在确认后按原视区方向在 3D 游标处创建。确认时重新解析原区域，比较场景、工作区、视图层、活动集合、游标、朝向、原摄影机、活动物体和选择集合。使用数据 API 创建并链接，避免 camera_add 改变选择。失败只清理本次创建的对象及无用户数据。对话框取消或失效不写入，成功一次撤销。

后置验收覆盖两个入口、三种会聚、未启用及其他多视图格式、选择变化和分区关闭、受限集合、无原摄影机和已有渲染摄影机、单步撤销与重做。
