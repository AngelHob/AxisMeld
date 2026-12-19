# 2026-12-19 当前实体视区按网格绘制三角面着色

本机 Maya 2026 scripts/others/createModelPanelMenu.mel 第 2443–2452 行用当前 modelEditor 的 flatShaded 和 activeOnly false 指定整视区，区别于仅选中项。沿用 2026-12-18-panel-shading.md 的范围划分，平面照明不等于逐面法线。Blender 的 Shade Flat 修改网格，Workbench 没有只改显示的等义开关。

参考 [Three.js 的平面着色](https://github.com/mrdoob/three.js/blob/dev/src/renderers/shaders/ShaderChunk/normal_fragment_begin.glsl.js) 与本地 eevee_surf_common.bsl.hh 中几何法线的计算方法，直接复用 Blender 的 gpu_dfdx 和 gpu_dfdy，无外部代码依赖。Workbench 仅为 Maya 键位和布局的交互实体视区、摄影棚或 MatCap 光照启用。保留光源、材质、背面剔除、透明度、选择和几何。离屏、渲染、材质预览及其他工作区不启用。

SpaceView3D.axismeld_flat_triangles 是运行位 20。仅作用于 Workbench 网格批次，包含网格雕刻批次，不接入曲线、头发、点云或体积的独立管线。显示按实际光栅化三角形，非共面多边形可有三角分界。切换时重置该视区 TAA。利用 WorldData 的一个填充字表示关闭、透视和正交，保持原始缓冲大小。启用时网格顶点沿用法线插值槽传观察空间位置，内部正编号取负作为网格标识，写入附件前恢复原编号。片元在统一的视区分支内、非一致分支及纹理丢弃前求导。按观察方向定向，退化导数回退正 Z。关闭时保持原生法线计算，不增管线变体、纹理、缓冲或插值槽。

命令 view.flat_shade_all 为单选动作。Smooth Shade All 和 5 可调用 reset(context) 清除开关，回到原网格法线，不强制平滑数据。现有 Apply Current to All 不复制这个局部选项。切换到不适用模式时仅暂停。未改菜单、快捷键或共用显示模块。

后置验收覆盖多视区、负缩放与背面、非共面面片、裁剪、实体透显、MatCap、纹理透明、雕刻、曲线与点云对照、渲染隔离、TAA 及各图形后端。
