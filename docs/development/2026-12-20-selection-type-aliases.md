# R691 按类型选择的名称合并

Blender 的粒子发射物体、刚体约束物体各有一个选择命令。Maya 的 Particles 与 nParticles、Rigid Constraints 与 Dynamic Constraints 在这两个 Blender 范围内分别共用一个命令。保留原始目录、Maya 运行时命令和既有工具架标识。

- 在顶栏和热盒共同的目录投影中，仅当两行的父级、标识和命令完全匹配且没有参数格或子项时，保留已接入的那一行。附加 nParticles 和 Dynamic Constraints 的中英文搜索词。缺一行或将来出现专用不同实现时不折叠。
- 选择仍然只选当前可见、可选物体。隐藏与恢复使用 [R682](2026-12-20-roleobjects.md) 的视图层操作。拍屏与视区中的粒子标记过滤继续独立。
- 后续统计把合并的两个旧灰项单列为归并，不计作新功能。
