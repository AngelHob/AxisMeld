# R26 视区中的图像空物体

Maya 原行 maya.pane.show.viewport.image_planes 对应 ToggleImagePlaneOptionCmd。使用原 Show → Viewport 与热盒的 display.viewport_image_planes，标注为“图像空物体”。只过滤 OB_EMPTY + OB_EMPTY_IMAGE，包含以此类型显示的实例，不把参考平面网格、普通空物体、摄影机背景或材质贴图归入此类。保留场景、物体数据、选择及渲染。

使用主线分配的 View3D_Runtime.axismeld_view_options 位 V3D_AXIS_HIDE_IMAGE_EMPTIES。默认显示，与 R25 的拾取开关相互独立。空物体总开关、绑定组及旧视口类型预设仍控制父级，关父级时子项保留设置并置灰。None 关闭所有物体类型，All 同时恢复图像子项。恢复显示不解除拾取限制。新字段不加入 show_object_viewport_* 序列，保留现有预设文件结构。

仅在 Maya 主窗口布局与键位下生效。视区绘制上下文按窗口确定开关，跳过图像空物体的绘制、深度与拾取提交。R25 的中心、重叠列表、圈选、套索、框选、提根及选择手柄同步排除，原生图像框操纵器也停用。仍允许大纲、显式数据操作与原有变换。保留原生预设和其它窗口。独立于 R26 的选择手柄显示位。

拍屏仍有 16 类，跟随视区和自定义 Empty 均受当前图像子过滤约束。拍屏借用的 View3D 副本通过原窗口区域识别，确认时锁定设置并说明排除。F12、后台渲染和其它无来源窗口不读取该过滤。待验双窗、相机、手柄、空物体与图像开关交错、遮罩、All/None、拍屏确认与预设。
