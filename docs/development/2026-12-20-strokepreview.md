# R775 蜡笔笔画分段预览

## 依据

Maya 2026 scripts/paintEffects/buildStrokeDisplayQualitySubmenu.mel 调用 setStrokeQuality.mel 或 strokeQualityWin.mel，写所选笔画的 displayPercent。[Autodesk 的显示质量说明](https://help.autodesk.com/cloudhelp/2024/ENU/Maya-CharEffEnvBuild/files/GUID-B846BF7C-B8F6-4BCB-9397-EEF71E080AE0.htm)允许只减少分段。startup/buildDisplayMenu.mel 的 paintEffectsDisplay -me 和 paintEffectsMeshQuality.mel 的管截面、叶片、花瓣参数属于程序化笔刷模型，蜡笔没有直接对应。GitHub [MustardSimplify](https://github.com/Mustard2/MustardSimplify/releases) 支持修改器简化设置，未找到可直接补齐这些 Paint Effects 网格参数的实现。两项保灰。

Blender 现有 ink_controls 是全局渲染简化，generate_strokes 的编辑命令更改原稿。MOD_grease_pencil_simplify.cc 的固定步数为二次幂，不能直接表示 75%。本仓 node_geo_curve_resample.cc 原生支持 Grease Pencil，node_geo_input_spline_length.cc 提供每笔点数。仅组合内置节点。

## 行为

- 单独选中一个本地蜡笔，原始场景、当前帧与笔画归属复核后确认。明确一个视窗修改器影响所有视窗、所有帧的开放笔画和后续视窗求值。禁用渲染，保留原始点、半径、材质、编辑内容。与 Maya 仅线框的做法不同。重采样可能钝化尖角、改变预览里的压力变化，重采样开销不保证带来提速。
- 0% 仅两端，1–99% 取原段数乘比例后四舍五入，至少一段。仅在分段实际减少且笔画未闭合时等弧长重采样。闭合笔画、单点、两点不改。100% 关闭本工具的视窗修改器，可随时从修改器栈移除。本命令不移除其它修改器。
- 采用独占、带版本的原生节点组，首次新增前无其他修改器，后续复用。对用户编辑、共享、驱动或不明确的绑定保守拒绝。修改器外不写自定义对象标签，无文件导出和全局首选项变更。失败回收新增项或恢复原比例和开关，保留一次撤销。
