# R9 曲线长度兼容性与 Wire 目标选择

基线 8b259c421b2。Maya 2026 的 others/setCurveLengthLock.mel 对所选 NURBS 曲线设置 lockLength。Blender 传统 Curve 现有弧长测量、重采样与一次性缩放都不能持续约束编辑期间的曲线长度。

本轮在公开 GitHub 检索 lock curve length、preserve length、fixed length、Bezier / NURBS constraints，未下载或执行外部代码。

* [Bézier Utilities](https://github.com/Shriinivas/blenderbezierutils) 仓库声明 GPL-3.0。交互绘制与编辑以 Bézier 和蜡笔工具为主，没有找到可嵌入 Blender 传统 NURBS 控制点移动、取消及撤销流程的持续保长实现。
* [CAD Sketcher](https://github.com/hlorus/CAD_Sketcher) 仓库声明 GPL-3.0。其二维草图实体、约束求解依赖和编辑方式不能直接用于已有三维 NURBS。即使许可证相容，引入整套求解器也超出这里的范围。
* [Blender curve_simplify](https://github.com/blender/blender-addons/blob/main/curve_simplify.py) 处理简化和容差合并，改变控制点。没有采用，也未将仓库的许可推定为单文件再分发依据。

因此 Lock / Unlock Length 保持禁用。平滑代理的 performUnmirrorSmoothProxy.mel 包含正负方向的低模镜像重建，当前关闭预览不能表达此选择，保持现状。

## 三个 Wire 选项格

Maya 2026 startup/defaultRunTimeCommands.mel 14881、14911、14935 对应 others/performWireRemove.mel、performWireReset.mel、performWireParentBase.mel。三者约 162–175 行都允许指定 Wire 节点，约 295–310 行将选择传入 doWireEdit。沿用已有应用内的独立控制线和本次会话登记的 Curve 修改器，不推断外部节点、未登记修改器或相同名称。

* 顶栏与热盒复用现有行的 RemoveWireOptions、ResetWireOptions、ParentBaseWireOptions。正文仍用活动网格。选项只从选中的最多 32 个物体列出有效绑定，默认不选；确认一次只处理指定网格，无需切换活动对象。显示网格、修改器、曲线和操作后果。
* 来源令牌、活动对象、选择、会话身份、绑定和控制线形态在确认时重查。解除只清空指定目标；重置只为偏离基准的绑定创建新控制线并重定向；编组只处理已显示且独立的控制线和基准，保留变换和外部使用者检查。Blender 5.4 的 user_map 会把每个视层的物体 Base 弱引用也计作场景使用者。仅接受实际视层成员数和直接根集合成员数对应的场景引用，场景自定义属性等额外引用仍拒绝。无全景自动查找，不改来源选择，不影响其他绑定。
* 复用 popup_choices 与现有 wire_rest、wire_controls 原生操作和失败清理。单一 UNDO 操作器，取消不写。R3 场景使用两条已选和一条未选绑定、下拉空选保护、更改选择后的拒绝、非活动目标的编组、重置和解除。沿用 R3 已有按身份调用 execute 的方式，不用固定像素推断弹窗位置，不声称覆盖下拉菜单真实鼠标命中或撤销历史。
