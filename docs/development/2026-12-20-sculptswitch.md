# R308 雕刻笔刷与视图定位快捷键

Maya 2026 scripts/startup/hotkeySetup.mel 639–655 在网格雕刻上下文分配 Ctrl+0…9、F 和笔刷调节键。仅在 Maya 布局及相应键图的 3D 主区域，已处于可见可编辑网格雕刻且空闲时接收。不进入模式、不产生笔划、不改用户键图。sculpt_keys.claim 负责合并键位冲突和个人配置。已有冲突的动作只留停用模板，物体模式、其它绘画模式、模态工具和普通 Blender 不接管。

- Ctrl+0…7 依次复用 Mesh Tools 中的 Freeze、Sculpt、Smooth、Relax、Grab、Pinch、Flatten、Foamy。原生 Essentials 对应 Mask、Draw、Smooth、Relax Slide、Grab、Pinch/Magnify、Flatten/Contrast、Clay。Mask 为渐变保护；Relax Slide 默认滑动、Shift 拖动松弛；Clay 造型与 Maya Foamy 的笔尖和材质不同。继续用 modeling_adapter 的现成检查、资产路径和激活后身份判断，不按工具名猜测，重复选择同一笔刷不切回。
- Ctrl+8/9 对应现有 Draw 喷洒和重复笔触的确认框。仅允许当前 Essentials Draw，可取消、可沿原入口恢复。它们调整各视图共用的 Draw 资产参数，保留当前笔尖与纹理，不隐式切换笔刷或写入资产文件。
- defaultRunTimeCommands.mel 10827 的 SculptMeshFrame 使用雕刻区域。industry_compatible_data.py 700 已有 F 调用 view3d.view_selected，AxisMeld 的 view.focus_selected 通用可用性在雕刻模式可能不放行。仅在原命令未能处理且通过冲突检查时复用该原生调用，依据 view3d_navigate_view_all.cc 388 取笔划平均位置，不改变缩放，不承诺与 Maya 相同的取景范围。只操作当前视区，拒绝锁定的相机视图。不另改视图历史。
