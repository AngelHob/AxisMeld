# R303 Shift+S 现有变换关键帧

Maya 2026 scripts/others/buildKeyframeTangentMM.mel 221–248、379–434、523–573 将图表选键和时间轴当前键分别交给 keyTangent、timeSliderSetTangent，另有关键帧与中间帧转换。本模块只处理现有物体变换键，菜单、热键、执行前来源保护和单次撤销由调用方负责。

- 3D 物体模式只取当前视区可选且已选本地物体、整帧精确命中的位置/实际旋转表示/缩放。图表编辑器仅取当前可编辑且选中的可见曲线和已选键中心，通过单槽的唯一物体用户与活动动作双向确认，不借用活动物体，不扩展手柄选择。两处共用 channel_mute._active_action、channel_actions，排除共享、多层、多槽、驱动、锁定、隐藏、禁用、重映射、NLA、采样、修改器、循环、资产及播放渲染。无合格键不生成动作或键。
- 原生类型 KEYFRAME/BREAKDOWN 仅改变标识。恒定与线性仅改本键出段，不更改前一键。SPLINE、CLAMPED 对应 Blender 贝塞尔自动与自动钳制，FLAT 使用同高水平手柄，FIXED 将本键手柄以原坐标转为自由。没有独立的下一键保持与 Maya Plateau 出切线，保留禁用并说明。
- availability 单次汇总菜单状态，无持久缓存。执行重新读取，先用 keyframe_records 捕获完整受影响曲线。仅自动类型需原生 handles_recalc；它会重算全行，因此只采纳指定键的新手柄，其余坐标、插值、选择与风格逐项复原。禁用 FCurve.update 的排序合并。提交后逐行回读，失败逆序恢复；若恢复不完整，要求外层保留 Undo 并报告。后来用户自行编辑曲线仍遵循原生自动手柄联动。
