# 组件遮罩的物体模式返回键

原 selection.toggle_component 默认 F8，Object Mode 和 Mesh 的现有分发只区分 OBJECT 与 EDIT_MESH。继续保留原路由。新增条件式返回只在 Maya 预设、Maya 三维视图内容区处理。骨架编辑使用 Armature 键图，context.mode 为 EDIT_ARMATURE、物体模式为 EDIT。粒子编辑使用 Particle 键图，分别为 PARTICLE 和 PARTICLE_EDIT。姿态、其他模式与其他编辑器不接入。

沿用同一命令的配置，禁用不安装，改键跟随。不增加单独用户命令，不扩大原配置的冲突拒绝范围。仅在两个模式键图末尾补缺，不替换原生项。用户有效键图中主命令被禁用或键位不一致、其他处理器或扩展占用时让出。作用域内用户直接修改专用返回项仍按其有效键执行。实际调用仅为 object.mode_set(mode='OBJECT', toggle=False)，保留原生撤销路径。没有重选、切工具或隐式回到姿态的步骤。

待验为两种模式的退出、禁用及改键、同键原生与插件回退、姿态和非视区不受影响。本阶段不运行或构建。
