# View → Image Plane → Import Image / Import Movie

Maya 2026 的 scripts/others/buildImagePlaneMenu.mel 取当前面板相机。importImagePlane.mel 连接图像平面，importMovieImagePlane.mel 使用影片并随时间线推进。此处只适配相机视图背景参考。没有渲染平面、独立物体、立体相机对和图像序列。属性仍用原生 Camera Data → Background Images。其他查看同一相机的视窗也能看到变化。

Blender view3d_edit.cc 的 camera_background_image_add_exec 即使图像为空也允许创建槽。改用相同底层 RNA 集合 Camera.background_images.new，先用 images.load(check_existing=False) 独立载入并验证静态 FILE 或 MOVIE、尺寸与影片帧数。影片首帧对齐场景起始帧，按场景帧推进，不改帧率与范围。保留背景的原生透明度和填充规则。不重新打开已有但整体隐藏的背景，不重用或修改用户的 Image 数据。

仅限物体模式、当前窗口单个 3D 相机视图、正常可见且可编辑的本地相机与单用户相机数据。拒绝动画控制的相机数据和并行模态工具。主菜单保存来源及相机身份。热盒通过 Camera Attributes 的延迟释放再次查验原行、源区域、场景、工作区、相机与数据会话 ID，禁止通用命令调用及最近重放。文件选择器使用原生 fileselect_add，在确认时重查原窗口、视层、视区、相机、数据和导入类型。任何失效都在发布前取消；取消选择器不预建空槽。操作器自身持有 UNDO，失败只回收本次新增的背景和图像。

定向验收在相机 A 和 B 分别打开的两个窗口中进行。用菜单在 A 取消后检查无新增，再用热盒为 A 导入已有同路径图像，检查旧数据、B 不变，一次撤销恢复。影片验证帧数、起始帧与自动刷新。另验证文件选择期间切换相机或仅换相机数据时不写入，类型错配或不可读文件不新增槽。
