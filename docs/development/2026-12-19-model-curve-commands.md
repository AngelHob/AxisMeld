# R8 建模菜单的保形强度选项

以 9801847e6be 和 r6-grey01/pending.tsv 为准。Curves 余下 Lock/Unlock Length。Maya 2026 others/setCurveLengthLock.mel 17 起设置所选 NURBS 的持续 lockLength，传统 Blender 曲线编辑没有该约束。Surfaces 的 Sculpt Geometry Tool 对应 startup/defaultRunTimeCommands.mel 8825–8839 的 artPuttyToolScript；Blender mesh/sculpt_ops.cc 208 拒绝非网格。两者保留原状态，不改对象类型。

改接顶栏和热盒现有 Deform > Solidify 的同一选项格 maya.modeling.deform.solidify.options。Maya 2026 startup/defaultRunTimeCommands.mel 14663–14675 将 Solidify 和 SolidifyOptions 分别交给 solidify.cmd_create 0/1。[Autodesk Solidify options](https://help.autodesk.com/cloudhelp/2022/ENU/Maya-Modeling/files/GUID-B03E5C48-70B3-4DB1-8D89-8F4E2CEF0DF5.htm) 说明可以通过 Deformer Attributes 的 Envelope 调整作用量。该处使用整体强度，区别于 [Solidify 节点](https://help.autodesk.com/cloudhelp/ENU/MayaCRE-Tech-Docs/Nodes/solidify.html) 的 scaleEnvelope。限定现有单组全员平均平移模型，未模拟旋转、多岛、边界衰减或缩放。

正文继续以 100% 原生节点生成只跟随平均平移的独立副本，保留世界 X 放置偏移和禁渲染。选项格显示 0 至 1 的保形强度，0 保留 Simple Deform 的变形，1 完全保形。中间值用原生向量减法及缩放计算组内修正偏移，即强度乘以平均位移与逐点位移之差。组外保持原样。复用原有来源令牌、二值组和几何快照，确认后验证求值结果，不符合预期就回滚。未改源对象、活动组、场景和渲染设置。保留原生 Geometry Nodes，可继续调节副本。

独立窗口用例用非均匀变形的局部组，检查两套入口、取消、半强度逐点结果和原件保护。集中集成时更新模型命令许可并接 R3 用例；本目录不生成许可和覆盖表。
