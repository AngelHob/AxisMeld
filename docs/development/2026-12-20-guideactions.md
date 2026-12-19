# 相机视区的分格图与光轴参考点

按 [Maya 2026 Camera Settings](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Basics/files/GUID-C092B9DA-C523-4566-9209-ACCBFAEE8285.htm) 的 Field Chart 语义，在输出画框内按比例标示十二档，12 号与分辨率门重合。Film Origin 对应考虑镜头移轴的光轴参考点。两者独立开关，仅修改当前 SpaceView3D 的 axismeld_field_chart 与 axismeld_film_origin，不写摄影机、输出和场景数据。

原热盒 field_chart / film_origin 行分别绑定 view.field_chart 和 view.film_origin。三分线及画框中心十字保留原共享相机命令，迁至 axismeld.pane.view.camera_settings.thirds / frame_center。四项共同进入 COMPOSITION_GUIDES，沿用 insert_lists 的复选行、视窗菜单与热盒状态解析。仅两项新开关进入 panel_repeat 的相机动作范围。

沿用 Film Fit 预览的来源与布局门槛。开启需 Maya 主窗口当前 3D 视区、透视或正交相机视图、非多视图输出、叠加及相机辅助线均开启。若之后绘制暂停，仍允许在原 Maya 视区取消勾选。旧宿主缺少布尔属性时不提供写入。原 Film Fit 保持只支持透视相机，原共享相机开关的写入和撤销路径不变。
