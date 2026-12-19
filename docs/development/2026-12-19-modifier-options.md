# 网格修改器选项格

Mesh 菜单正文继续使用 modeling_mesh_ops._MeshModifier 的固定预设。物体模式下的三个选项格复用 Shift 右键已注册的 axismeld.object_modeling_action。使用 INVOKE_DEFAULT，固定 command 和空 target_uid，不借用鼠标下的对象，不提供可重放的后台执行。接入公共 DIALOGS 列表。右键已有的身份重查、非空有限网格求值、失败回退及单步撤销保持不变。仅给活动网格添加可编辑修改器，不应用到原始几何。

| 菜单选项 ID | RTC | 命令 |
| --- | --- | --- |
| maya.modeling.mesh.smooth.options | SmoothPolygonOptions | mesh.subdivision_modifier.options |
| maya.common.modify.convert.polygons_to_subdiv.options | CreateSubdivSurfacePolyOptions | mesh.subdivision_modifier.options |
| maya.modeling.mesh.reduce.options | ReducePolygonOptions | mesh.reduce_modifier.options |
| maya.modeling.mesh.mirror_29515ee364_1.options | MirrorPolygonGeometryOptions | mesh.mirror_geometry.options |

本机 Maya defaultRunTimeCommands.mel 为每项单独打开选项。这里沿用 Blender 原生参数。细分级别同时设置视口和渲染，不生成旧式细分曲面类型。减面比例为保留率，按 MOD_decimate.cc 的折叠要求排除基础面数不足四的网格。已有修改器仍可能改变后续输入，菜单不提前求值，不保证精确输出面数。镜像按本地轴操作，支持剖切与合并，合并联动裁剪。

不改编辑态的局部减面、细分或镜像面。独立平滑代理创建与身份判断都使用固定二级，不复用这里的级别参数。右键体素重构修改器也不同于菜单已有的重构线框副本。
