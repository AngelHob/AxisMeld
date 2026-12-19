# R22 当前视窗的三组物体类型过滤

紧接 R12 的曲线、曲面和网格组。Maya 参考目录在 Show → Viewport 给出 FX、Rigging && Animation、Lighting, Shading && Rendering 三个无 RTC 的复选行。按现有 ADAPTED_VIEWPORT_FILTERS 的原路径及固定 ID 对应原位热盒命令，紧凑显示菜单沿用相同操作器和状态。

| 实际标签 | SpaceView3D.show_object_viewport_ 后缀 | 不包含 |
| --- | --- | --- |
| 毛发曲线、点云和体积 | curves、pointcloud、volume | 传统曲线、粒子系统总开关、仿真 |
| 骨架、晶格和空物体 | armature、lattice、empty | 运动路径、骨骼叠加层开关和动画求值 |
| 摄影机、灯光和光照探头 | camera、light、light_probe | 材质、场景照明设置和渲染开关 |

空物体包括图像与实例来源。按 Blender 原生类型过滤规则，隐藏实例来源可能一起隐藏该实例。组内全部开启才打勾，点击后全关。部分开启或全部关闭时点击全开，仅写有变化的位。骨骼叠加层的 Joints 按钮继续独立控制 show_bones，不代替骨架类型。保留所有原单项及对象类型弹窗。

不存额外状态。viewport_presets.snapshot 已按 RNA 收集这些原生位，既有预设及回退机制照旧。选择与类型可选位、集合、局部视图和渲染配置不改。拍屏独立掩码保持独立，继承视窗时按原有语义生效。

整合时正常派生 M3 许可 display.viewport_fx、display.viewport_rigging、display.viewport_lighting。待验三组混合与单项切换、另一视图不变、热盒与紧凑菜单勾选一致、预设复原、拍屏自定义不变。
