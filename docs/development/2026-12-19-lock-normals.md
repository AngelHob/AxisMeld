# Mesh Display 的法线冻结与解冻 · 2026-12-19

保留 LockNormals / UnlockNormals 两个灰项。现有 Reset Normal Vectors、Set Vertex Normal、拆分和合并命令照旧。此项不改注册、用户数据、原生内核或配置。

## 命令边界

本机 Maya 2026 的 ModelingMeshDisplayMenu.mel 第 119、121 行绑定两个运行时命令。defaultRunTimeCommands.mel 第 11944–11953 行展开选择后调用 polyNormalPerVertex 的 -fn true 和 -ufn true。要支持这一对动作，选中角当前即便恰好沿自动方向，几何变化时仍须保持冻结。解冻只让目标恢复自动计算，不能改变相邻未选角的自定义值或拆边关系。

## 原生能力

- blenkernel/intern/mesh_normals.cc 第 763–770 行会把等同于当前自动方向的输入编码成 short2(0)。例如默认四边面的四角法线写回后，仍会随几何倾斜。第 1217–1224 行还会在同一平滑扇中平均编码。强行拆扇会影响原有边界。
- 同文件第 490–496 行直接读取整层角域 Float3 自由法线。没有逐角自动占位，给未选角写零不能保留它们随几何自动变化的行为。
- editors/mesh/editmesh_tools.cc 第 10044、10152 行的 RESET 先更新法线空间，bmesh/intern/bmesh_mesh_normals.cc 第 1879–1940 行可能先移除整层自由法线并转为扇区表示。modeling_mesh.py 中已通过 normals.reset_vectors 提供此操作，无需再绑定为解冻。
- editors/mesh/mesh_data.cc 第 685–741 行的 add 添加普通拆分法线层，clear 删除整层。即使只对原先没有自定义数据的物体创建自由法线，也无法仅凭当前属性证明用户后来没有修改或替换它。不能靠整层清除实现可逆的整物体解冻。

后续若存在可证明来源、允许局部自动与绝对方向共存的原生表示，再考虑接入。最低判据包括几何倾斜后目标保持、未选自动角可更新、未选自定义角和硬边原样保留、局部解冻及一次撤销可恢复。以上仅为源码分析，未运行宿主或测试。
