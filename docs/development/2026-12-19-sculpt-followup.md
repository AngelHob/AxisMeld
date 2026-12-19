# Mesh Tools 雕刻笔刷增补

延续 2026-12-18-native-sculpt-brushes.md。Maya 2026 的 defaultRunTimeCommands.mel 10501–10729 分开设置笔刷和打开属性。此批仅接主行，选项格不借主行代执行。按 [Maya Sculpting Tools](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-820F611F-3380-4D33-AC69-EEC62A59109B.htm) 和 [Blender Essentials](https://docs.blender.org/manual/en/4.5/sculpt_paint/sculpting/brushes/brushes.html) 限定功能，菜单应显示 Blender 笔刷名。

| Maya | Essentials 资产与 RNA 类型 | 操作区别 |
|---|---|---|
| Relax | Relax Slide · TOPOLOGY | 普通拖动滑移。默认 Shift 拖动才执行拓扑松弛，遵循用户平滑改键。 |
| Foamy | Clay · CLAY | 柔和塑造体块，同时有局部压平。不模拟 Maya 力度。 |
| Wax | Clay Strips · CLAY_STRIPS | 以条带堆塑或削减，方形衰减。 |
| Knife | Draw Sharp · DRAW_SHARP | 尖锐衰减刻痕，无 Maya 印章，不切开拓扑。 |
| Smear | Nudge · NUDGE | 在笔刷区域切平面沿笔划推移顶点，不保证逐点贴合。 |

依据：versioning_userdef.cc 709–738、rna_brush.cc 147–192 提供资产名和 RNA 标识。mesh/sculpt.cc 3657–3664、4971 及 industry_compatible_data.py 2966–2971 对应松弛手势。mesh/brushes/draw.cc 的 do_nudge_brush 将笔划位移投影到区域切平面，不使用颜色涂抹或多级细分位移。Amplify 要放大顶点偏离公共平面的程度；现有 Flatten/Contrast 已被占用，反向 Smooth 的 [Enhance Details](https://github.com/blender/blender/blob/main/source/blender/editors/sculpt_paint/mesh/brushes/enhance_details.cc) 是邻域增强，不另设同名入口或修改用户笔刷方向。

BRUSHES 第一列仍为 SetMesh…Tool 的命令词干。BRUSH_LABELS、BRUSH_HINTS 供菜单层显示实际资产与限制。复用原有可见可编辑活动网格、雕刻模式与来源视区条件、原生资产激活和完整引用比对。无新增笔刷文件、快捷键、自动切模式、自动落笔或形态键操作。
