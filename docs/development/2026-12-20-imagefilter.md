# 拍屏显示的图像空物体

Show → Viewport 的 Image Planes 已由 display.viewport_image_planes 读写 axismeld_show_image_empties，All、视区预设及原生拾取均已识别该位。保留这些入口及摄影机背景图开关。Show → Playblast Display 仍只会继承源视窗的图像隐藏状态，本次只补 maya.pane.show.playblast_display.image_planes，菜单和热盒共用 playblast.image_planes，放在空物体后。

复用 playblast_display 的会话来源、版本号和清理流程。图像开关单独随拍屏覆盖初次复制，关闭覆盖时仍跟随源视区，再开启恢复上次值。显示全部和隐藏全部同步调整该开关。父级空物体关闭时子项不可用，保留上次值。拍屏确认时复核源值和自定义值，区分由视区隐藏和拍屏主动隐藏。旧宿主没有新参数时沿用继承行为，原生 16 类与八项角色及现有预设格式不变。

仅在原生 OpenGL 拍屏已有类型覆盖时传 axismeld_playblast_image_empties，-1 继承、0 隐藏、1 允许。在逐帧调用的 View3D 临时副本只设 V3D_AXIS_HIDE_IMAGE_EMPTIES，复用 draw_context.cc 已有 OB_EMPTY + OB_EMPTY_IMAGE 的判断和 Maya 视图门控。其他空物体、摄影机背景、材质及源视区均不修改，不覆盖其他类型过滤或强制显示隐藏物体。
