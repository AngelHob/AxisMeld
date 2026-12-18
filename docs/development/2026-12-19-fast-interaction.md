# 快速交互（导航时精简叠加层）

本机 Maya 2026 的 defaultRunTimeCommands.mel 中 ToggleFastInteraction 调用 doFastInteractionItem，buildDisplayMenu.mel 用 displayLevelOfDetail -lod 并同步全局选项。Autodesk 的 [Display 菜单说明](https://help.autodesk.com/cloudhelp/2025/ENU/Maya-Basics/files/GUID-0657DA41-332E-4F3C-BDAE-4A9AD8CA2553.htm) 描述的是移动相机时减少几何显示。AxisMeld 只提供导航期叠加层减绘，菜单明示范围，不承诺几何 LOD 或帧率。

原生 Workbench 在导航时已将抗锯齿样本限制到至多一个。draw_sculpt.cc 的 PAINT_FAST_NAVIGATE 只适用于多级细分雕刻。场景 Simplify、物体 Bounds 及更改修改器级别都会影响其他工作流。[Mouselook Navigation](https://github.com/dairin0d/blender-2.8-scripts/blob/master/docs/mouselook_navigation/mouselook_navigation.md) 的 Adjust Multires 同样修改雕刻级别，且涉及替换导航。其[源码](https://github.com/dairin0d/blender-2.8-scripts/blob/master/scripts/addons/mouselook_navigation/__init__.py)为 GPL-2.0-or-later，本次不引入。

Display → Object Display 保留 ToggleFastInteraction 参考身份。菜单和热盒经现有 m3_setting 读写当前 SpaceView3D.runtime.flag 的独立位，默认关，工作区存盘时 runtime 原有清零规则保持。四分视图共用开关，只有正在导航的 Region 生效。无快捷键、场景写入、定时器或临时替换的用户属性。

仅在普通交互视窗中、实体显示且处于物体或网格、曲线、曲面、晶格编辑模式，识别 RV3D_NAVIGATING 后让当帧 overlay 实例沿用其原生隐藏分支。排除重拓扑、拾取、深度、离屏及 XR。其他引擎、标注、工具自身绘制和用户插件不保证一并隐藏。导航退出由 view3d_navigate.cc 原生重绘恢复，期间用户切换自己的叠加层设置也不覆盖。开启需实体显示且启用叠加层，原来已开则允许在其他着色方式中关掉。

待验仅需在双视区打开线框叠加，分别观察导航与退出、右窗静止、拾取、切换着色模式后取消和重开默认关闭。本阶段未执行。
