# R825 所选两刚体之间的弹簧约束

本机 Maya 2026 的 startup/defaultRunTimeCommands.mel 经 others/performRemoveDynamicConstraint.mel 调用 removeDynamicConstraint.mel，all 查询 dynamicConstraint 节点并移除。Blender 没有 Nucleus，此处明确限定为原生 Bullet 弹簧关系。既有 rigid_cleanup 的视图层刚体约束移除和 rigid_view 的已选控制物体开关保持原状。新增 edit.clear_pair_springs 以所选的两个刚体查询连接，使用者不必先在多个重叠的空物体间寻找控制器。

仅 Maya 物体模式恰好选中两个可见可选、属本场景刚体世界的刚体。查询这两个端点间任意方向、当前可见可选、已启用且至少有一轴启用弹簧的 GENERIC_SPRING，显示各平移或旋转轴、是否还具限位。未启用、不可见、非本对端点、其它类型不列入。逐行默认不选，确认后仅移除已勾选的整个组件，包含限位与碰撞设置，保留控制物体、两端刚体、场景链接和当前选择。上限 32 条，与现有刚体开关一致，不静默截断。

沿用 rigid_cleanup 的独立物理集合、无烘焙内存缓存、可撤销及来源限制。菜单只看前提和端点，热盒释放核对控制物体、连接方向、两端及其设置。打开清单及确认各经 rigid_view._guard 和 rigid_cleanup._protect 排除共享、驱动、动画和其它模拟等依赖，要求缓存起始帧或更早。拒绝隐藏残留选择、过期清单或不支持的场景，全部预检完成才动手。

blenkernel/intern/rigidbody.cc 同时配置弹簧及限位。editors/physics/rigidbody_constraint.cc 以当前活动物体为唯一移除目标，在已有专用 override 中逐项执行，不改真实选择，不直接写点缓存或物理数据。内层不推撤销，外层一次原生撤销，若原生中途失败则用已有部分失败提示保留撤销。刚体世界需要重新模拟，可能影响其它物体和视图层。
