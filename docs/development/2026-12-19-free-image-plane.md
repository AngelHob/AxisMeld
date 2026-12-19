# Create · 自由图像平面选项

Maya 2026 的 CreateImagePlaneOptions 调用 performCreateImagePlane 1，可选宽高与保持比例。AxisMeld 保留现有正文 object.empty_image_add。选项格 object.create_reference_image.options 打开文件选择器，按图像比例指定显示尺寸（默认 5，沿用 Blender），另提供视图、世界或游标对齐，透明度及默认、前景、背景深度。只创建独立 IMAGE 空物体，不绑定相机、不渲染、不修改旧选择。

原生 object_image_add_invoke 在鼠标下已有 Empty 时可能直接替换，并可复用已有图片。这里复用原生文件选择、游标位置、视图旋转及 Empty RNA，先独立加载静态文件，完成设置后才链接。仅在支持本地盘判断的 Windows 上接受本地绝对路径的单张常用图片，排除网络盘、重解析点、设备、目录、序列和影片。选择器本身仍由 Blender 管理，不限制用户浏览路径。

只允许普通 3D 视窗物体模式及当前可写可见的独立集合。弹出前记录来源、视图、集合及游标，文件选择返回后和加载后再次核对。取消不生成数据，失败仅清理新物体和本次无用户图片。一次撤销，不写最近命令重放。
