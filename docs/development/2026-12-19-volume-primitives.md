# 创建体积图元

Maya 2026 的 defaultRunTimeCommands.mel 将 CreateVolumeSphere、CreateVolumeCube、CreateVolumeCone 交给 createImplicitVolume.mel。它创建 renderSphere、renderBox、renderCone，在着色组的 volumeShader 接入 volumeFog，按形状选择 dropoffShape，不分配表面着色器。这里保留三个原菜单位置，普通多边形图元和交互放置设置保持独立。

Blender 的 Volume 数据块用于体素网格。对于均匀雾，直接采用原生闭合 Mesh 边界和独立的新节点材质。BMesh 创建半径 1 的球、边长 2 的立方体或高 2、底半径 1 的封底圆锥，放在 3D 游标处。仅把 ShaderNodeVolumeScatter 接入 ShaderNodeOutputMaterial 的 Volume，颜色和密度可在着色器编辑器中调整。依据 node_shader_volume_scatter.cc 与 eevee_material.cc，材质无需表面连接或外部密度场。球和圆锥为多边形边界，不复现 Maya 的解析隐式面、形状衰减、共用着色组或创建手势。

仅供物体模式的 EEVEE 和 Cycles 使用。实体视图仍显示网格外壳，雾的外观取决于照明、渲染采样与视层设置。禁止切换引擎、修改世界、创建灯光或复用同名材质。拒绝局部视图、活动集合不可编辑、不可选、不可渲染、跨场景共享等情况。提交前先在新数据上准备几何和材质，成功后选中新物体，原生一次撤销。失败仅清理本次创建的数据，恢复旧选择与活动项。

待集中验收时核对各形状的闭合性、材质两插槽、灯光下的渲染、同名资源保护、拒绝路径和撤销。
