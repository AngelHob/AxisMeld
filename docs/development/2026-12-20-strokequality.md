# Display / Rendering / Stroke Display Quality 的接入边界

## 决定

保留 0%、25%、50%、75%、100% 与 Custom 六项的原始目录身份和禁用状态。本轮不注册命令，也不引入 Python 模块。目前读到的原生设置没有同时满足所选笔画目标、逐视区百分比显示、保留渲染及不写用户数据的能力。

## 源功能

Maya 2026 的 scripts/paintEffects/buildStrokeDisplayQualitySubmenu.mel 调用 setStrokeQuality，Custom 通过 strokeQualityWin.mel 读取并设置相同的值。setStrokeQuality.mel 处理选中的 Paint Effects stroke 及由选中 NURBS 曲线直接或经 curveFromSurfaceCoS 连接的 stroke，写入其 displayPercent。曲线只用来找对应笔画。百分比不表示曲线的细分次数、笔画透明度或场景中显示多少个物体。这里还需要满足 AxisMeld 的非破坏、独立视区约束。

## Blender 原生范围

- source/blender/makesrna/intern/rna_space.cc 与 makesdna/DNA_view3d_types.h 的 3D 视区设置未提供按所选笔画限定的显示抽样。网格分格、笼透明度和对象类型显隐都不满足该语义。
- makesrna/intern/rna_scene.cc 的 simplify_gpencil 系列和 draw/engines/gpencil/gpencil_engine_private.hh 读取场景简化选项，分别处理播放、填充、抗锯齿、修改器与特效等。编辑简化和增加简化修改器会写入几何或物体。
- draw/intern/draw_hair.cc 从 scene->r.hair_subdiv 获取细分。新曲线 draw/intern/draw_curves.cc 使用几何的分辨率缓冲。makesrna/intern/rna_particle.cc 的 display_percentage 虽然取值为 0 到 100，写入粒子设置会触发 rna_Particle_reset，作用对象是整个粒子系统。
- makesrna/intern/rna_curve.cc 的 resolution_u 会改动曲线数据，render_resolution_u 为零时还决定渲染分辨率。
- Display / Animation 下晶格点、形状和影响高亮已有 modeling_common.py 入口。Maya 的关节标签与尺寸没有可直接借给笔画的功能。Blender Armature.show_names 属于骨架数据，也不能作为独立视区开关。

## 现成项目与后续范围

[Mustard Simplify](https://github.com/Mustard2/MustardSimplify/releases) 支持管理修改器与物体可见性，包括蜡笔修改器。[GP Refine Strokes](https://github.com/Pullusb/GP_refine_strokes) 提供绘制后的笔画编辑。均不满足独立视区只读抽样要求，不引入这些依赖。

若后续允许原生绘制层开发，需先指定一个真实对象类型与百分比含义，再由视区绘制分发直接选择低细节批次，保留完整选择、编辑和最终渲染。Python 叠画不能抑制原有完整批次，故不以叠画替代简化。

## R729 线框分段与逐笔抽样的区别

继续保留六个灰项。Maya 的 [Creation brush settings / Simplify Method](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-3CBD197F-5F1E-40B7-98B2-D827E47B8BFD) 与 [Modify stroke display quality](https://help.autodesk.com/cloudhelp/2024/ENU/Maya-CharEffEnvBuild/files/GUID-B846BF7C-B8F6-4BCB-9397-EEF71E080AE0.htm) 明确说明，百分比调节单条 Paint Effects 笔画的线框细节。按笔刷设置，可减少沿路径每步生成的管数、降低每条管的分段数，或同时调节两者。即使只有一条生成树林的笔画，也能减少树木数量或每棵树的细节。按固定索引只保留若干条蜡笔笔画会移除整条路径，无法表示这些层次。也没有依据把 0% 等同隐藏所有笔画。

### 原生绘制约束

- draw/intern/draw_cache_impl_grease_pencil.cc 的 grease_pencil_wire_batch_ensure 将全部可见笔画的求值点串成带重启索引的 LINE_STRIP，另处理闭环与洋葱皮。lines_batch 保存在蜡笔数据的绘制缓存内，未按视区或质量区分。减少原有绘制数量只会截断末尾。间隔跳过点并重连需要独立索引和失效管理。
- draw/engines/overlay/overlay_wireframe.hh 的 OB_GREASE_PENCIL 分支使用上述批次并传入选择 ID。单独简化可见线条会让原始拾取形状与低细节线段偏离。把简化写回共享批次还会影响其它视区。
- draw/engines/gpencil/gpencil_engine_c.cc 与 draw/engines/overlay/overlay_grease_pencil.hh 分别在绘制和带选择 ID 的通路中按共享几何偏移提交填充与笔画。多个轮廓的填充由首条曲线负责，跳过整笔既可能漏填，也可能留下无对应描边的填充。仅缩减普通绘制会保留完整可拾取区域。不能从这些原生调用中取得安全的每视图笔画细分百分比。

即使仅在物体模式排除填充、遮罩等特殊图层，普通蜡笔也没有 Paint Effects 管束的生成关系。实现非破坏的逐曲线线框降采样至少还需要独立的视区级几何索引与一致的拾取策略，超出复用现有轻量入口的范围。暂不提供补丁。
