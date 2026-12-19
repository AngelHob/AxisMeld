# R20 视图 → 摄像机设置的原生构图辅助线

## 对应范围

本机 Maya 2026 scripts/others/buildCameraToggleMenu.mel 第 143–210 行分别切换 displayFieldChart、displayFilmOrigin、displayFilmPivot 和四种 filmFit 模式。Blender 的 sensor_fit 会影响取景，没有与四种适配模式一一对应的无损视窗操作，亦没有独立胶片旋转枢轴。保留 Fill、Horizontal、Vertical、Overscan、Film Pivot 的原状态。

在 Field Chart 和 Film Origin 两个原有位置，仅提供明确改名的“三分构图线（相机共享）”与“画框中心十字线（相机共享）”。对应 Camera.show_composition_thirds、Camera.show_composition_center。view3d_draw.cc 的 drawviewborder 将相机画框交给 ed_draw.cc 的 ED_draw_composition_guides，分别画三分网格和画框中线。两者不提供场位刻度，不指示移轴后的光学原点，不改变镜头和画幅。

## 接入与保护

热盒只升级 Camera Settings 下原固定 ID、无子项的灰行，Python 与 C++ 约束行和直接父级，复用原勾选。Maya 紧凑视窗菜单沿用已有相机显示组。保留原生高级设置和相机属性入口。

沿用传感器轮廓与安全框的执行路径。仅允许物体模式下当前相机视图、已开启叠加与相机辅助线、本地可编辑且非覆盖的相机对象和数据、无相机数据动画、属性可写。按当前视窗相机切换单个显示位，可撤销，随工程保存并影响共用相机数据的视窗。原生辅助线颜色和透明度保持不变，透明度为零时线条可能不可见。不自动打开父开关，不改选区、渲染相机、相机默认值或高级构图选项。

## 待验

后续在偏移镜头的相机视图核对中英菜单与热盒的勾选、画框中心和三分线、同一数据的多视窗同步、独立相机与其它构图线不受影响、撤销、关闭辅助线及只读相机时禁用。
