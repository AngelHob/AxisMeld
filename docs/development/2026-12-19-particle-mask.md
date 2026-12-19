# Shift+Q 选择传统毛发点

点环西向显示“编辑传统毛发点”。仅进入 Blender 的 Particle Edit 点选择，不能用于 Maya 粒子模拟、现代曲线毛发或缓存编辑。退出使用视区交互模式菜单的“物体模式”，保留既有 F8 返回的改键和冲突规则。

- 仅 Maya 物体模式，活动且唯一可见选中的本地可编辑网格。限定一个启用的传统毛发系统，粒子编辑类型已为 PARTICLES。排除布料、软体、多系统、动力学及烘焙或外部缓存。原生 PE_update_object 会执行镜像，X 镜像开启时拒绝。不得为切换类型写 ParticleEdit.type，其 RNA 更新会释放路径缓存。
- ParticleSystem.is_editable 实际读取 psys_check_edited，不能表示初次进入的资格。执行时检查已有求值毛发键，使用 object.mode_set 切入后再查 ParticleEdit.object、is_hair 和 particle.select_all.poll()。原生 PE_poll 要求有效发射网格，单独的缓存编辑分支缺此条件，故不开放。仅调用选择操作的 poll，不执行选中或清空。
- 设置原生 select_mode 为 POINT，并激活 builtin.select_box，保留毛发点现有选择。按原生方式建立临时编辑数据与计算显示路径，不创建系统、不烘焙、不清缓存、不调用梳理笔刷。失败时恢复选择模式、先前工具与物体模式，若不能完全恢复则提示撤销并保留撤销步。
